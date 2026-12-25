import asyncio

import pytest
from fastapi import FastAPI, Request
from httpx import ASGITransport, AsyncClient

from app.rate_limit import RateLimiter, client_key


@pytest.fixture
def limiter(app: FastAPI) -> RateLimiter:
    return RateLimiter(app.state.redis)


async def test_blocks_requests_over_the_limit(limiter: RateLimiter) -> None:
    waits = [await limiter.hit("client", limit=3) for _ in range(4)]

    assert waits[:3] == [0, 0, 0]
    assert 0 < waits[3] <= 60


async def test_limit_holds_under_concurrency(limiter: RateLimiter) -> None:
    waits = await asyncio.gather(*(limiter.hit("client", limit=5) for _ in range(20)))

    assert waits.count(0) == 5


async def test_window_slides(limiter: RateLimiter) -> None:
    assert await limiter.hit("client", limit=1, window_seconds=0.2) == 0
    assert await limiter.hit("client", limit=1, window_seconds=0.2) > 0

    await asyncio.sleep(0.25)

    assert await limiter.hit("client", limit=1, window_seconds=0.2) == 0


async def test_clients_are_limited_separately(limiter: RateLimiter) -> None:
    assert await limiter.hit("a", limit=1) == 0
    assert await limiter.hit("b", limit=1) == 0


async def test_creating_links_is_limited(client: AsyncClient, app: FastAPI) -> None:
    app.state.settings.create_limit = 2
    body = {"url": "https://example.com"}

    responses = [await client.post("/api/v1/links", json=body) for _ in range(3)]

    assert [response.status_code for response in responses] == [201, 201, 429]
    assert 1 <= int(responses[2].headers["retry-after"]) <= 60


async def test_redirects_are_limited(client: AsyncClient, app: FastAPI) -> None:
    app.state.settings.redirect_limit = 1

    assert (await client.get("/unknown")).status_code == 404
    assert (await client.get("/unknown")).status_code == 429


async def test_token_guesses_are_limited(client: AsyncClient, app: FastAPI) -> None:
    app.state.settings.manage_limit = 1
    headers = {"X-Manage-Token": "guess"}

    assert (await client.get("/api/v1/links/abcd", headers=headers)).status_code == 404
    assert (await client.get("/api/v1/links/abcd", headers=headers)).status_code == 429


async def test_forged_forwarding_headers_do_not_reset_the_limit(app: FastAPI) -> None:
    app.state.settings.redirect_limit = 1
    transport = ASGITransport(app, client=("203.0.113.9", 1234))
    async with AsyncClient(transport=transport, base_url="https://hyper.link") as client:
        await client.get("/unknown", headers={"X-Forwarded-For": "1.1.1.1"})
        response = await client.get("/unknown", headers={"X-Forwarded-For": "2.2.2.2"})

    assert response.status_code == 429


@pytest.mark.parametrize(
    ("host", "expected"),
    [
        ("203.0.113.9", "203.0.113.9"),
        ("2001:db8:1:2:aaaa::1", "2001:0db8:0001:0002"),
        ("2001:db8:1:2:bbbb::2", "2001:0db8:0001:0002"),
        ("::ffff:203.0.113.9", "::ffff:203.0.113.9"),
        ("testclient", "testclient"),
    ],
)
def test_client_key(host: str, expected: str) -> None:
    assert client_key(Request({"type": "http", "client": (host, 1234)})) == expected
