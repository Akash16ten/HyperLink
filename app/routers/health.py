from fastapi import APIRouter, Request, Response, status
from pymongo.errors import PyMongoError
from redis.exceptions import RedisError

router = APIRouter(prefix="/health", tags=["health"])


@router.get("")
async def liveness() -> dict[str, str]:
    """Report that the process is up."""
    return {"status": "ok"}


@router.get("/ready")
async def readiness(request: Request, response: Response) -> dict[str, str]:
    """Report whether requests can be served.

    MongoDB is required. Without Redis the app is slower but works, so that is only "degraded".
    """
    try:
        await request.app.state.db.command("ping")
    except PyMongoError:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
        return {"status": "unavailable"}
    try:
        await request.app.state.redis.ping()
    except RedisError:
        return {"status": "degraded"}
    return {"status": "ok"}
