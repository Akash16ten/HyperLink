import hashlib
import secrets
from datetime import UTC, datetime
from typing import Any

from pydantic import HttpUrl
from pymongo.errors import DuplicateKeyError

from app.cache import LinkCache
from app.codes import generate_code
from app.database import Database
from app.target import MISSING, Target

MAX_CODE_ATTEMPTS = 5


class AliasTakenError(Exception):
    pass


class LinkService:
    def __init__(self, db: Database, cache: LinkCache) -> None:
        self._links = db.links
        self._cache = cache

    async def create(
        self, url: HttpUrl, *, alias: str | None = None, expires_at: datetime | None = None
    ) -> tuple[dict[str, Any], str]:
        """Store a link and return it with its manage token, which is only kept as a hash."""
        token = secrets.token_urlsafe(32)
        link = {
            "url": str(url),
            "token_hash": _hash_token(token),
            "created_at": datetime.now(UTC),
            "expires_at": expires_at,
            "deleted_at": None,
            "click_count": 0,
        }

        # Insert and let the unique index decide. Checking first would leave a gap in which
        # another request could claim the same code.
        for _ in range(MAX_CODE_ATTEMPTS):
            candidate = {**link, "code": alias or generate_code()}
            try:
                await self._links.insert_one(candidate)
            except DuplicateKeyError:
                if alias:
                    raise AliasTakenError from None
                continue
            await self._cache.put(candidate["code"], _to_target(candidate))
            return candidate, token
        raise RuntimeError("could not generate a unique code")

    async def find(self, code: str) -> dict[str, Any] | None:
        return await self._links.find_one({"code": code, "deleted_at": None})

    def verify_token(self, link: dict[str, Any], token: str) -> bool:
        return secrets.compare_digest(link["token_hash"], _hash_token(token))

    async def delete(self, link: dict[str, Any]) -> None:
        """Mark a link as deleted.

        The record stays, so nobody can claim the code and hijack links already shared.
        """
        deleted = {"deleted_at": datetime.now(UTC)}
        await self._links.update_one({"code": link["code"]}, {"$set": deleted})
        await self._cache.put(link["code"], _to_target({**link, **deleted}))

    async def resolve(self, code: str) -> Target:
        """Look up where a code leads, from the cache if possible."""
        cached = await self._cache.get(code)
        if cached is not None:
            return cached

        link = await self._links.find_one(
            {"code": code}, {"url": 1, "expires_at": 1, "deleted_at": 1}
        )
        target = _to_target(link) if link else MISSING
        await self._cache.fill(code, target)
        return target


def _to_target(link: dict[str, Any]) -> Target:
    expires_at = link["expires_at"]
    return Target(
        url=link["url"],
        expires_at=expires_at.timestamp() if expires_at else None,
        deleted=link["deleted_at"] is not None,
    )


def _hash_token(token: str) -> str:
    # Tokens carry 256 bits of randomness, so a fast hash is enough.
    return hashlib.sha256(token.encode()).hexdigest()
