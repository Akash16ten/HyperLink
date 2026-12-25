import pytest
from fastapi import FastAPI
from httpx import AsyncClient
from pydantic import ValidationError
from pymongo.errors import ServerSelectionTimeoutError

from app.config import Settings


@pytest.mark.parametrize("path", ["/health", "/unknown", "/docs"])
async def test_security_headers(client: AsyncClient, path: str) -> None:
    response = await client.get(path)

    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["x-frame-options"] == "DENY"


async def test_database_outage_returns_503(
    client: AsyncClient, app: FastAPI, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def fail(code: str) -> None:
        raise ServerSelectionTimeoutError("secret-host:27017 unreachable")

    monkeypatch.setattr(app.state.links, "resolve", fail)

    response = await client.get("/my-link")

    assert response.status_code == 503
    assert "secret-host" not in response.text


def test_secret_key_is_required(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("SECRET_KEY", raising=False)

    with pytest.raises(ValidationError):
        Settings(_env_file=None)
