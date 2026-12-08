"""Rate limits for the auth routes: Redis fixed windows (S2-03, TD-03).

- Per client: 20 requests per minute per HMAC of the client address on every ``/api/v1/auth``
  route. The address is the socket peer, or with ``TRUSTED_PROXIES`` set, the client a trusted
  proxy reports (``tradeapi.client_ip``).
- Per email (TD-03): 10 ``POST /auth/login`` requests per 15 minutes per email HMAC, counting
  every attempt (not only failures), so guesses spread over many addresses still stop.

Redis never holds a raw IP or email. If Redis cannot be reached, the caller fails closed (503).
"""

from __future__ import annotations

import time
from collections.abc import Callable

from redis.asyncio import Redis

__all__ = [
    "EMAIL_KEY_PREFIX",
    "EMAIL_LIMIT",
    "EMAIL_WINDOW_SECONDS",
    "LIMIT",
    "WINDOW_SECONDS",
    "RateLimiter",
]

LIMIT = 20
WINDOW_SECONDS = 60
KEY_PREFIX = "tradeapi:rl:auth:"
EMAIL_LIMIT = 10
EMAIL_WINDOW_SECONDS = 15 * 60
EMAIL_KEY_PREFIX = "tradeapi:rl:login-email:"


class RateLimiter:
    def __init__(
        self,
        redis: Redis,
        limit: int = LIMIT,
        window_seconds: int = WINDOW_SECONDS,
        clock: Callable[[], float] = time.time,
        key_prefix: str = KEY_PREFIX,
    ) -> None:
        self._redis = redis
        self._limit = limit
        self._window = window_seconds
        self._clock = clock
        self._prefix = key_prefix

    async def allow(self, client_hash: str) -> bool:
        """Count one request; True while the window's count is within the limit.

        Raises the Redis client's error if Redis is unavailable (the caller returns 503).
        """
        window = int(self._clock()) // self._window
        key = f"{self._prefix}{client_hash}:{window}"
        async with self._redis.pipeline(transaction=True) as pipe:
            pipe.incr(key)
            pipe.expire(key, self._window + 5)
            count, _ = await pipe.execute()
        return int(count) <= self._limit
