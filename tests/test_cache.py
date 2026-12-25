import time

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient

from app.cache import FOUND_TTL, MISSING_TTL, LinkCache
from app.config import Settings
from app.main import create_app
from app.target import MISSING, Target

TARGET = Target(url="https://example.com/", expires_at=time.time() + 60)


@pytest.fixture
def cache(app: FastAPI) -> LinkCache:
    return LinkCache(app.state.redis)


async def test_round_trip(cache: LinkCache) -> None:
    assert await cache.get("code") is None

    await cache.put("code", TARGET)

    assert await cache.get("code") == TARGET


async def test_fill_does_not_overwrite_a_newer_value(cache: LinkCache) -> None:
    deleted = Target(url="https://example.com/", deleted=True)
    await cache.put("code", deleted)

    await cache.fill("code", TARGET)

    assert await cache.get("code") == deleted


async def test_entries_expire(app: FastAPI, cache: LinkCache) -> None:
    await cache.put("found", TARGET)
    await cache.fill("missing", MISSING)

    assert 0 < await app.state.redis.ttl("link:found") <= FOUND_TTL
    assert 0 < await app.state.redis.ttl("link:missing") <= MISSING_TTL


async def test_repeat_redirects_skip_the_database(client: AsyncClient, app: FastAPI) -> None:
    await client.post("/api/v1/links", json={"url": "https://example.com", "alias": "cached"})
    await app.state.redis.flushdb()
    assert (await client.get("/cached")).status_code == 302

    # With the record gone from MongoDB, only the cache can answer.
    await app.state.db.links.delete_many({})

    assert (await client.get("/cached")).status_code == 302


async def test_creating_a_link_replaces_a_cached_miss(client: AsyncClient) -> None:
    assert (await client.get("/launch")).status_code == 404

    await client.post("/api/v1/links", json={"url": "https://example.com", "alias": "launch"})

    assert (await client.get("/launch")).status_code == 302


async def test_expiry_applies_to_cached_links(app: FastAPI, client: AsyncClient) -> None:
    expired = Target(url="https://example.com/", expires_at=time.time() - 1)
    await LinkCache(app.state.redis).put("expired", expired)

    assert (await client.get("/expired")).status_code == 410


async def test_links_work_while_redis_is_down(settings: Settings) -> None:
    broken = settings.model_copy(update={"redis_url": "redis://localhost:1"})
    app = create_app(broken)
    async with (
        app.router.lifespan_context(app),
        AsyncClient(transport=ASGITransport(app), base_url="https://hyper.link") as client,
    ):
        created = await client.post("/api/v1/links", json={"url": "https://example.com"})

        assert created.status_code == 201
        assert (await client.get(f"/{created.json()['code']}")).status_code == 302
