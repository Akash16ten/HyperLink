import json
import logging
from dataclasses import asdict

from redis.asyncio import Redis
from redis.asyncio.retry import Retry
from redis.backoff import NoBackoff
from redis.exceptions import RedisError

from app.target import MISSING, Target

logger = logging.getLogger(__name__)

FOUND_TTL = 60 * 60
# Short, because anyone can request codes that do not exist.
MISSING_TTL = 60


def create_redis_client(url: str) -> Redis:
    # Redis is optional at runtime, so fail fast rather than hold up a redirect.
    return Redis.from_url(
        url,
        decode_responses=True,
        socket_timeout=0.5,
        socket_connect_timeout=0.5,
        retry=Retry(NoBackoff(), 1),
    )


class LinkCache:
    """Cache of redirect targets, including codes known not to exist.

    Writers call put(), which always overwrites. Readers call fill(), which never does. A slow
    reader holding an outdated target therefore cannot undo a newer creation or deletion.

    A Redis failure is logged and treated as a cache miss.
    """

    def __init__(self, redis: Redis) -> None:
        self._redis = redis

    async def get(self, code: str) -> Target | None:
        try:
            value = await self._redis.get(_key(code))
        except RedisError as error:
            logger.warning("Cache read failed: %s", error)
            return None
        return Target(**json.loads(value)) if value else None

    async def put(self, code: str, target: Target) -> None:
        await self._set(code, target, only_if_absent=False)

    async def fill(self, code: str, target: Target) -> None:
        await self._set(code, target, only_if_absent=True)

    async def _set(self, code: str, target: Target, *, only_if_absent: bool) -> None:
        ttl = MISSING_TTL if target == MISSING else FOUND_TTL
        try:
            await self._redis.set(_key(code), json.dumps(asdict(target)), ex=ttl, nx=only_if_absent)
        except RedisError as error:
            logger.warning("Cache write failed: %s", error)


def _key(code: str) -> str:
    return f"link:{code}"
