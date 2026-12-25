from datetime import UTC, datetime, timedelta

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from pymongo.errors import PyMongoError

CHROME = "Mozilla/5.0 (Windows NT 10.0) AppleWebKit/537.36 Chrome/140.0.0.0 Safari/537.36"
IPHONE = "Mozilla/5.0 (iPhone) AppleWebKit/605.1.15 Version/18.0 Mobile/15E148 Safari/604.1"


@pytest.fixture
async def auth(client: AsyncClient) -> dict[str, str]:
    response = await client.post(
        "/api/v1/links", json={"url": "https://example.com", "alias": "tracked"}
    )
    return {"X-Manage-Token": response.json()["manage_token"]}


async def click(app: FastAPI, ip: str, user_agent: str, referrer: str | None = None) -> None:
    headers = {"User-Agent": user_agent} | ({"Referer": referrer} if referrer else {})
    transport = ASGITransport(app, client=(ip, 1234))
    async with AsyncClient(transport=transport, base_url="https://hyper.link") as visitor:
        assert (await visitor.get("/tracked", headers=headers)).status_code == 302


async def test_summary(client: AsyncClient, app: FastAPI, auth: dict[str, str]) -> None:
    await click(app, "203.0.113.1", CHROME, "https://News.example/story?id=private")
    await click(app, "203.0.113.1", CHROME, "https://news.example/other")
    await click(app, "203.0.113.2", IPHONE)

    response = await client.get("/api/v1/links/tracked/analytics", headers=auth)

    assert response.status_code == 200
    assert response.json() == {
        "code": "tracked",
        "total_clicks": 3,
        "days": 30,
        "clicks": 3,
        "unique_visitors": 2,
        "clicks_by_day": {datetime.now(UTC).date().isoformat(): 3},
        "referrers": {"news.example": 2, "direct": 1},
        "devices": {"desktop": 2, "mobile": 1},
        "browsers": {"Chrome": 2, "Safari": 1},
    }


async def test_summary_without_clicks(client: AsyncClient, auth: dict[str, str]) -> None:
    response = await client.get("/api/v1/links/tracked/analytics", headers=auth)

    body = response.json()
    assert (body["total_clicks"], body["clicks"], body["unique_visitors"]) == (0, 0, 0)
    assert body["clicks_by_day"] == {}


async def test_days_limits_the_window(
    client: AsyncClient, app: FastAPI, auth: dict[str, str]
) -> None:
    await click(app, "203.0.113.1", CHROME)
    await app.state.db.clicks.update_many(
        {}, {"$set": {"clicked_at": datetime.now(UTC) - timedelta(days=5)}}
    )
    await click(app, "203.0.113.1", CHROME)
    path = "/api/v1/links/tracked/analytics"

    last_day = (await client.get(path, params={"days": 1}, headers=auth)).json()
    last_week = (await client.get(path, params={"days": 7}, headers=auth)).json()

    assert (last_day["clicks"], last_day["total_clicks"]) == (1, 2)
    assert (last_week["clicks"], len(last_week["clicks_by_day"])) == (2, 2)


@pytest.mark.parametrize("days", [0, 91, "abc"])
async def test_invalid_window(client: AsyncClient, auth: dict[str, str], days: object) -> None:
    response = await client.get(
        "/api/v1/links/tracked/analytics", params={"days": days}, headers=auth
    )

    assert response.status_code == 422


async def test_analytics_are_private(client: AsyncClient, auth: dict[str, str]) -> None:
    path = "/api/v1/links/tracked/analytics"

    assert (await client.get(path)).status_code == 401
    assert (await client.get(path, headers={"X-Manage-Token": "wrong"})).status_code == 403


async def test_only_successful_get_requests_count(
    client: AsyncClient, app: FastAPI, auth: dict[str, str]
) -> None:
    await client.head("/tracked")
    await client.get("/unknown")
    await client.delete("/api/v1/links/tracked", headers=auth)
    await client.get("/tracked")

    assert await app.state.db.clicks.count_documents({}) == 0


async def test_raw_ip_addresses_are_not_stored(app: FastAPI, auth: dict[str, str]) -> None:
    await click(app, "203.0.113.77", CHROME)

    [stored] = await app.state.db.clicks.find().to_list()

    assert "203.0.113.77" not in str(stored)


async def test_malformed_referrer_is_ignored(app: FastAPI, auth: dict[str, str]) -> None:
    await click(app, "203.0.113.1", CHROME, "http://[broken")

    [stored] = await app.state.db.clicks.find().to_list()

    assert stored["referrer"] == "direct"


async def test_redirect_survives_a_tracking_failure(
    app: FastAPI, auth: dict[str, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    async def fail(*args: object) -> None:
        raise PyMongoError("write failed")

    monkeypatch.setattr(app.state.analytics._clicks, "insert_one", fail, raising=False)

    await click(app, "203.0.113.1", CHROME)


async def test_summary_uses_the_compound_index(app: FastAPI) -> None:
    query = {"code": "tracked", "clicked_at": {"$gte": datetime.now(UTC)}}

    plan = await app.state.db.clicks.find(query).explain()

    assert "code_1_clicked_at_-1" in str(plan["queryPlanner"]["winningPlan"])
