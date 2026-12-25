from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.analytics import AnalyticsService
from app.cache import LinkCache, create_redis_client
from app.config import Settings
from app.database import create_mongo_client, ensure_indexes
from app.links import LinkService
from app.rate_limit import RateLimiter
from app.routers import health, links, redirect


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    settings: Settings = app.state.settings
    async with (
        create_mongo_client(settings.mongo_url) as mongo,
        create_redis_client(settings.redis_url) as redis,
    ):
        db = mongo[settings.mongo_db]
        await ensure_indexes(db)
        app.state.db = db
        app.state.redis = redis
        app.state.rate_limiter = RateLimiter(redis)
        app.state.links = LinkService(db, LinkCache(redis))
        app.state.analytics = AnalyticsService(db, settings.secret_key.get_secret_value())
        yield


def create_app(settings: Settings | None = None) -> FastAPI:
    app = FastAPI(
        title="HyperLink",
        description="URL shortener with click analytics.",
        version="1.0.0",
        lifespan=lifespan,
    )
    app.state.settings = settings or Settings()

    app.include_router(health.router)
    app.include_router(links.router)
    # Last, because /{code} matches any single-segment path.
    app.include_router(redirect.router)
    return app
