import pytest
from httpx import AsyncClient


@pytest.fixture
async def link(client: AsyncClient) -> dict:
    response = await client.post(
        "/api/v1/links", json={"url": "https://example.com", "alias": "managed"}
    )
    return response.json()


def auth(link: dict) -> dict[str, str]:
    return {"X-Manage-Token": link["manage_token"]}


async def test_owner_can_view_a_link(client: AsyncClient, link: dict) -> None:
    response = await client.get("/api/v1/links/managed", headers=auth(link))

    assert response.status_code == 200
    assert response.json()["url"] == "https://example.com/"
    assert "manage_token" not in response.json()
    assert "token_hash" not in response.json()


@pytest.mark.parametrize("method", ["GET", "DELETE"])
async def test_a_valid_token_is_required(client: AsyncClient, link: dict, method: str) -> None:
    other = await client.post("/api/v1/links", json={"url": "https://example.org"})
    path = "/api/v1/links/managed"

    assert (await client.request(method, path)).status_code == 401
    assert (await client.request(method, path, headers=auth(other.json()))).status_code == 403
    assert (await client.get("/managed")).status_code == 302


async def test_deleted_links_stop_working(client: AsyncClient, link: dict) -> None:
    assert (await client.get("/managed")).status_code == 302

    response = await client.delete("/api/v1/links/managed", headers=auth(link))

    assert response.status_code == 204
    assert (await client.get("/managed")).status_code == 410
    assert (await client.get("/api/v1/links/managed", headers=auth(link))).status_code == 404


async def test_deleted_aliases_cannot_be_claimed_again(client: AsyncClient, link: dict) -> None:
    await client.delete("/api/v1/links/managed", headers=auth(link))

    response = await client.post(
        "/api/v1/links", json={"url": "https://attacker.example", "alias": "managed"}
    )

    assert response.status_code == 409


async def test_unknown_link(client: AsyncClient, link: dict) -> None:
    response = await client.get("/api/v1/links/nothing", headers=auth(link))

    assert response.status_code == 404
