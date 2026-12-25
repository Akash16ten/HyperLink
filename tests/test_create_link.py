import asyncio
from datetime import UTC, datetime, timedelta

import pytest
from fastapi import FastAPI
from httpx import AsyncClient

from app import links


async def test_create_with_generated_code(client: AsyncClient, app: FastAPI) -> None:
    response = await client.post("/api/v1/links", json={"url": "https://example.com/page"})

    assert response.status_code == 201
    body = response.json()
    assert body["url"] == "https://example.com/page"
    assert body["short_url"] == f"https://hyper.link/{body['code']}"
    assert body["expires_at"] is None

    stored = await app.state.db.links.find_one({"code": body["code"]})
    assert body["manage_token"] not in str(stored)


async def test_create_with_alias(client: AsyncClient) -> None:
    response = await client.post(
        "/api/v1/links", json={"url": "https://example.com", "alias": "my-link"}
    )

    assert response.status_code == 201
    assert response.json()["short_url"] == "https://hyper.link/my-link"


async def test_only_one_concurrent_request_wins_an_alias(client: AsyncClient) -> None:
    body = {"url": "https://example.com", "alias": "popular"}

    responses = await asyncio.gather(*(client.post("/api/v1/links", json=body) for _ in range(8)))

    assert sorted(response.status_code for response in responses) == [201] + [409] * 7


async def test_retries_when_a_generated_code_collides(
    client: AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    codes = iter(["first01", "first01", "second2"])
    monkeypatch.setattr(links, "generate_code", lambda: next(codes))

    first = await client.post("/api/v1/links", json={"url": "https://example.com/1"})
    second = await client.post("/api/v1/links", json={"url": "https://example.com/2"})

    assert first.json()["code"] == "first01"
    assert second.json()["code"] == "second2"


@pytest.mark.parametrize(
    "body",
    [
        {},
        {"url": "not-a-url"},
        {"url": "javascript:alert(1)"},
        {"url": "ftp://example.com/file"},
        {"url": "https://example.com/" + "a" * 2048},
        {"url": "http://127.0.0.1/"},
        {"url": "https://phish.example/login"},
        {"url": "https://hyper.link/loop"},
        {"url": "https://example.com", "alias": "abc"},
        {"url": "https://example.com", "alias": "no spaces"},
        {"url": "https://example.com", "alias": "docs"},
        {"url": "https://example.com", "expires_at": "2020-01-01T00:00:00Z"},
        {"url": "https://example.com", "expires_at": "2099-01-01T00:00:00"},  # no UTC offset
        {"url": "https://example.com", "expires_at": "9999-12-31T23:59:59-10:00"},
        {"url": "https://example.com", "unknown": True},
    ],
)
async def test_invalid_input_is_rejected(client: AsyncClient, body: dict) -> None:
    response = await client.post("/api/v1/links", json=body)

    assert response.status_code == 422


async def test_expiry_is_returned_in_utc(client: AsyncClient) -> None:
    expires_at = (datetime.now(UTC) + timedelta(days=1)).replace(microsecond=0)

    response = await client.post(
        "/api/v1/links", json={"url": "https://example.com", "expires_at": expires_at.isoformat()}
    )

    assert datetime.fromisoformat(response.json()["expires_at"]) == expires_at
