from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.config import Settings
from app.database import create_mongo_client, ensure_indexes
from app.routers import health


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    settings: Settings = app.state.settings
    async with create_mongo_client(settings.mongo_url) as mongo:
        db = mongo[settings.mongo_db]
        await ensure_indexes(db)
        app.state.db = db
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
    return app
