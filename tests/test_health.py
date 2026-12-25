from fastapi import FastAPI
from httpx import AsyncClient
from pymongo import AsyncMongoClient

from app.cache import create_redis_client


async def test_liveness(client: AsyncClient) -> None:
    response = await client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


async def test_ready_when_everything_is_up(client: AsyncClient) -> None:
    response = await client.get("/health/ready")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


async def test_degraded_without_redis(client: AsyncClient, app: FastAPI) -> None:
    app.state.redis = create_redis_client("redis://localhost:1")

    response = await client.get("/health/ready")

    assert response.status_code == 200
    assert response.json() == {"status": "degraded"}


async def test_unavailable_without_mongo(client: AsyncClient, app: FastAPI) -> None:
    async with AsyncMongoClient("mongodb://localhost:1", serverSelectionTimeoutMS=50) as mongo:
        app.state.db = mongo["hyperlink_test"]

        response = await client.get("/health/ready")

    assert response.status_code == 503
    assert response.json() == {"status": "unavailable"}
