"""Shared fixtures. The API tests run against a real MongoDB and Redis, never mocks."""

import os
from collections.abc import AsyncIterator

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient

from app.config import Settings
from app.main import create_app

TEST_DB = "hyperlink_test"


@pytest.fixture
def settings() -> Settings:
    return Settings(
        _env_file=None,
        secret_key="test-secret-key-not-for-production",
        base_url="https://hyper.link",
        mongo_url=os.getenv("TEST_MONGO_URL", "mongodb://localhost:27017"),
        mongo_db=TEST_DB,
        redis_url=os.getenv("TEST_REDIS_URL", "redis://localhost:6379/15"),
        blocked_domains="evil.example, phish.example",
    )


@pytest.fixture
async def app(settings: Settings) -> AsyncIterator[FastAPI]:
    app = create_app(settings)
    async with app.router.lifespan_context(app):
        await app.state.db.links.delete_many({})
        await app.state.db.clicks.delete_many({})
        await app.state.redis.flushdb()
        yield app


@pytest.fixture
async def client(app: FastAPI) -> AsyncIterator[AsyncClient]:
    async with AsyncClient(transport=ASGITransport(app), base_url="https://hyper.link") as client:
        yield client
