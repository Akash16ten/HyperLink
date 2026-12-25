from datetime import UTC, datetime, timedelta

import pytest
from fastapi import FastAPI
from httpx import AsyncClient


async def shorten(client: AsyncClient, url: str, alias: str) -> dict:
    response = await client.post("/api/v1/links", json={"url": url, "alias": alias})
    assert response.status_code == 201
    return response.json()


@pytest.mark.parametrize("method", ["GET", "HEAD"])
async def test_redirects_to_the_original_url(client: AsyncClient, method: str) -> None:
    url = "https://example.com/path?q=a%20b&lang=hi#part"
    await shorten(client, url, "my-link")

    response = await client.request(method, "/my-link")

    assert response.status_code == 302
    assert response.headers["location"] == url
    assert response.headers["cache-control"] == "no-store"


async def test_codes_are_case_sensitive(client: AsyncClient) -> None:
    await shorten(client, "https://example.com", "MyLink")

    assert (await client.get("/MyLink")).status_code == 302
    assert (await client.get("/mylink")).status_code == 404


@pytest.mark.parametrize("path", ["/unknown", "/favicon.ico", "/ab"])
async def test_unknown_codes_return_404(client: AsyncClient, path: str) -> None:
    assert (await client.get(path)).status_code == 404


async def test_expired_links_return_410(client: AsyncClient, app: FastAPI) -> None:
    await shorten(client, "https://example.com", "expired")
    await app.state.db.links.update_one(
        {"code": "expired"}, {"$set": {"expires_at": datetime.now(UTC) - timedelta(seconds=1)}}
    )

    assert (await client.get("/expired")).status_code == 410


async def test_lookups_use_the_code_index(app: FastAPI) -> None:
    plan = await app.state.db.links.find({"code": "my-link"}).explain()

    assert "COLLSCAN" not in str(plan["queryPlanner"]["winningPlan"])
    assert "code_1" in str(plan["queryPlanner"]["winningPlan"])
