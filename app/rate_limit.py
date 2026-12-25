"""Per-client rate limiting with a sliding window kept in Redis."""

import logging
import math
from dataclasses import dataclass
from ipaddress import IPv6Address, ip_address
from uuid import uuid4

from fastapi import HTTPException, Request, status
from redis.asyncio import Redis
from redis.exceptions import RedisError

logger = logging.getLogger(__name__)

WINDOW_SECONDS = 60

# Runs atomically, so concurrent requests cannot slip past the limit between the count and the
# insert. It uses the Redis clock, so app servers do not have to agree on the time.
SLIDING_WINDOW = """
local time = redis.call('TIME')
local now = time[1] * 1000 + math.floor(time[2] / 1000)
local window = tonumber(ARGV[1])
local limit = tonumber(ARGV[2])

redis.call('ZREMRANGEBYSCORE', KEYS[1], '-inf', now - window)
if redis.call('ZCARD', KEYS[1]) >= limit then
    local oldest = redis.call('ZRANGE', KEYS[1], 0, 0, 'WITHSCORES')
    return oldest[2] + window - now
end
redis.call('ZADD', KEYS[1], now, ARGV[3])
redis.call('PEXPIRE', KEYS[1], window)
return 0
"""


class RateLimiter:
    def __init__(self, redis: Redis) -> None:
        self._script = redis.register_script(SLIDING_WINDOW)

    async def hit(self, key: str, limit: int, window_seconds: float = WINDOW_SECONDS) -> float:
        """Count a request. Return 0 if it is allowed, or else the seconds until a retry."""
        try:
            wait_ms = await self._script(
                keys=[f"rate:{key}"], args=[int(window_seconds * 1000), limit, uuid4().hex]
            )
        except RedisError as error:
            # Fail open: a Redis outage should not take every link down with it.
            logger.warning("Rate limiter unavailable: %s", error)
            return 0
        return wait_ms / 1000


@dataclass(frozen=True)
class RateLimit:
    """Dependency that limits each client. The limit is read from the named setting."""

    scope: str
    setting: str

    async def __call__(self, request: Request) -> None:
        limiter: RateLimiter = request.app.state.rate_limiter
        limit = getattr(request.app.state.settings, self.setting)
        wait = await limiter.hit(f"{self.scope}:{client_key(request)}", limit)
        if wait:
            raise HTTPException(
                status.HTTP_429_TOO_MANY_REQUESTS,
                "Too many requests",
                headers={"Retry-After": str(math.ceil(wait))},
            )


def client_key(request: Request) -> str:
    """Identify the client by IP.

    X-Forwarded-For is deliberately not read here, since any client can forge it. Behind a proxy,
    set FORWARDED_ALLOW_IPS so that uvicorn resolves the real address from trusted hops only.
    """
    host = request.client.host if request.client else "unknown"
    try:
        ip = ip_address(host)
    except ValueError:
        return host
    if isinstance(ip, IPv6Address) and ip.ipv4_mapped is None:
        # One subscriber usually controls a whole /64, so limit that rather than one address.
        return ip.exploded[:19]
    return host
