"""Per-IP rate limit for the auth routes: a Redis fixed window (S2-03).

20 requests per minute per HMAC of the socket peer address (``X-Forwarded-For`` is not trusted in
v1). Redis never holds a raw IP. If Redis cannot be reached, the caller fails closed (503).
"""

from __future__ import annotations

import time
from collections.abc import Callable

from redis.asyncio import Redis

__all__ = ["LIMIT", "WINDOW_SECONDS", "RateLimiter"]

LIMIT = 20
WINDOW_SECONDS = 60
KEY_PREFIX = "tradeapi:rl:auth:"


class RateLimiter:
    def __init__(
        self,
        redis: Redis,
        limit: int = LIMIT,
        window_seconds: int = WINDOW_SECONDS,
        clock: Callable[[], float] = time.time,
    ) -> None:
        self._redis = redis
        self._limit = limit
        self._window = window_seconds
        self._clock = clock

    async def allow(self, client_hash: str) -> bool:
        """Count one request; True while the window's count is within the limit.

        Raises the Redis client's error if Redis is unavailable (the caller returns 503).
        """
        window = int(self._clock()) // self._window
        key = f"{KEY_PREFIX}{client_hash}:{window}"
        async with self._redis.pipeline(transaction=True) as pipe:
            pipe.incr(key)
            pipe.expire(key, self._window + 5)
            count, _ = await pipe.execute()
        return int(count) <= self._limit
