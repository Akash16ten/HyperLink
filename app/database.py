from typing import Any

from pymongo import AsyncMongoClient
from pymongo.asynchronous.database import AsyncDatabase

Database = AsyncDatabase[dict[str, Any]]


def create_mongo_client(url: str) -> AsyncMongoClient[dict[str, Any]]:
    return AsyncMongoClient(url, tz_aware=True, serverSelectionTimeoutMS=3000)


async def ensure_indexes(db: Database) -> None:
    """Create the indexes the app relies on. Safe to run on every startup."""
    # Serves every redirect lookup, and is what guarantees that codes never collide.
    await db.links.create_index("code", unique=True)
