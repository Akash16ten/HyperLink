import hashlib
import hmac
import logging
from datetime import UTC, datetime, timedelta
from typing import Any
from urllib.parse import urlsplit

from pymongo.errors import PyMongoError

from app.database import Database
from app.user_agent import classify

logger = logging.getLogger(__name__)

TOP_REFERRERS = 10


class AnalyticsService:
    def __init__(self, db: Database, secret_key: str) -> None:
        self._links = db.links
        self._clicks = db.clicks
        self._secret_key = secret_key.encode()

    async def record_click(
        self, code: str, *, client: str, user_agent: str, referrer: str | None
    ) -> None:
        """Store one click. Runs after the redirect is sent, so errors are only logged."""
        device, browser = classify(user_agent)
        click = {
            "code": code,
            "clicked_at": datetime.now(UTC),
            "visitor": self._visitor_id(code, client, user_agent),
            "referrer": _referrer_host(referrer),
            "device": device,
            "browser": browser,
        }
        try:
            await self._clicks.insert_one(click)
            await self._links.update_one({"code": code}, {"$inc": {"click_count": 1}})
        except PyMongoError as error:
            logger.warning("Could not record click on %s: %s", code, error)

    async def summarize(self, code: str, days: int) -> dict[str, Any]:
        """Aggregate the clicks of the last `days` days (UTC)."""
        since = datetime.now(UTC) - timedelta(days=days)
        by_day = {"$dateToString": {"format": "%Y-%m-%d", "date": "$clicked_at"}}
        pipeline = [
            {"$match": {"code": code, "clicked_at": {"$gte": since}}},
            {
                "$facet": {
                    "clicks": [{"$count": "count"}],
                    "visitors": [{"$group": {"_id": "$visitor"}}, {"$count": "count"}],
                    "by_day": [
                        {"$group": {"_id": by_day, "count": {"$sum": 1}}},
                        {"$sort": {"_id": 1}},
                    ],
                    "referrers": [*_count_by("$referrer"), {"$limit": TOP_REFERRERS}],
                    "devices": _count_by("$device"),
                    "browsers": _count_by("$browser"),
                }
            },
        ]
        cursor = await self._clicks.aggregate(pipeline)
        [result] = await cursor.to_list()
        return {
            "clicks": _single_count(result["clicks"]),
            "unique_visitors": _single_count(result["visitors"]),
            "clicks_by_day": _counts(result["by_day"]),
            "referrers": _counts(result["referrers"]),
            "devices": _counts(result["devices"]),
            "browsers": _counts(result["browsers"]),
        }

    def _visitor_id(self, code: str, client: str, user_agent: str) -> str:
        # Raw IPs are never stored. The keyed hash cannot be reversed by trying every IP, and
        # including the code stops a visitor from being followed from one link to another.
        message = "\0".join((code, client, user_agent)).encode()
        return hmac.new(self._secret_key, message, hashlib.sha256).hexdigest()[:32]


def _referrer_host(referrer: str | None) -> str:
    """Keep only the host, because full referrer URLs can contain private data."""
    try:
        host = urlsplit(referrer or "").hostname
    except ValueError:
        host = None
    return host[:253] if host else "direct"


def _count_by(field: str) -> list[dict[str, Any]]:
    # Sorting by name as well keeps the order of ties stable.
    return [
        {"$group": {"_id": field, "count": {"$sum": 1}}},
        {"$sort": {"count": -1, "_id": 1}},
    ]


def _counts(rows: list[dict[str, Any]]) -> dict[str, int]:
    return {row["_id"]: row["count"] for row in rows}


def _single_count(rows: list[dict[str, Any]]) -> int:
    return rows[0]["count"] if rows else 0
