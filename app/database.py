from typing import Any

from pymongo import ASCENDING, DESCENDING, AsyncMongoClient
from pymongo.asynchronous.database import AsyncDatabase

Database = AsyncDatabase[dict[str, Any]]

CLICK_RETENTION_DAYS = 90


def create_mongo_client(url: str) -> AsyncMongoClient[dict[str, Any]]:
    return AsyncMongoClient(url, tz_aware=True, serverSelectionTimeoutMS=3000)


async def ensure_indexes(db: Database) -> None:
    """Create the indexes the app relies on. Safe to run on every startup."""
    # Serves every redirect lookup, and is what guarantees that codes never collide.
    await db.links.create_index("code", unique=True)
    # Lets analytics read only the clicks of one link in one time range.
    await db.clicks.create_index([("code", ASCENDING), ("clicked_at", DESCENDING)])
    # Makes MongoDB delete old clicks by itself.
    await db.clicks.create_index(
        "clicked_at", expireAfterSeconds=CLICK_RETENTION_DAYS * 24 * 60 * 60
    )
