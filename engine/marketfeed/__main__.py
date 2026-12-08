"""Publish public prices for the approved pairs to Redis (S2-07). No API key.

Usage::

    REDIS_URL=redis://127.0.0.1:6379/0 python -m engine.marketfeed

Each complete quote is published to ``prices.<SYMBOL>`` and stored at ``prices:last:<SYMBOL>``
(JSON, prices as strings). The WebSocket is reopened after any failure with capped exponential
backoff (1 s up to 60 s, with jitter); every reconnect is logged with a reason class only, never an
address or host. A Redis outage is logged and the feed keeps running; the API's relay marks prices
stale when they stop arriving, so silence never looks fresh.

Time is integer milliseconds throughout: the no-float check covers this package.
"""

from __future__ import annotations

import asyncio
import json
import logging
import os
import secrets
import sys
import time
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import AbstractAsyncContextManager
from typing import Any, Final, Protocol

from engine.marketfeed.binance_public import PriceBook, channel_for, last_key_for, stream_url

__all__ = ["MAX_BACKOFF_MS", "MIN_BACKOFF_MS", "backoff_ms", "main", "publish", "run"]

log = logging.getLogger("engine.marketfeed")
MAX_BACKOFF_MS: Final = 60_000
MIN_BACKOFF_MS: Final = 1_000


class Redis(Protocol):
    def set(self, name: str, value: str) -> Awaitable[Any]: ...
    def publish(self, channel: str, message: str) -> Awaitable[Any]: ...


Connect = Callable[[str], AbstractAsyncContextManager[AsyncIterator[str | bytes]]]


def _jitter_permille() -> int:
    return 500 + secrets.randbelow(501)  # 500..1000: half to all of the ceiling


def _now_ms() -> int:
    return time.time_ns() // 1_000_000


async def _sleep_ms(milliseconds: int) -> None:
    await asyncio.sleep(milliseconds / 1000)


def backoff_ms(attempt: int, jitter: Callable[[], int] = _jitter_permille) -> int:
    """Milliseconds before reconnect ``attempt`` (1, 2, ...): capped exponential with jitter."""
    ceiling = min(MAX_BACKOFF_MS, 1_000 << min(max(attempt - 1, 0), 6))
    return max(MIN_BACKOFF_MS, ceiling * jitter() // 1000)


async def publish(redis: Redis, message: dict[str, Any]) -> bool:
    """Store and publish one message; False (logged) if Redis is unavailable."""
    body = json.dumps(message, separators=(",", ":"), sort_keys=True)
    try:
        await redis.set(last_key_for(message["symbol"]), body)
        await redis.publish(channel_for(message["symbol"]), body)
    except Exception as exc:  # any Redis failure: log the class, keep the feed
        log.warning("redis_unavailable error=%s", type(exc).__name__)
        return False
    return True


async def run(  # noqa: PLR0913 - every dependency is injectable for tests
    redis: Redis,
    connect: Connect,
    *,
    sleep_ms: Callable[[int], Awaitable[None]] = _sleep_ms,
    clock_ms: Callable[[], int] = _now_ms,
    jitter: Callable[[], int] = _jitter_permille,
    max_connections: int | None = None,
) -> PriceBook:
    """Stream until cancelled (or until ``max_connections`` connections have ended, for tests)."""
    book = PriceBook()
    url = stream_url()
    attempt = connections = 0
    while max_connections is None or connections < max_connections:
        connections += 1
        try:
            async with connect(url) as frames:
                log.info("connected streams=%d", url.count("@"))
                attempt = 0
                async for raw in frames:
                    message = book.handle(raw, clock_ms())
                    if message is not None:
                        await publish(redis, message)
            reason = "closed"
        except asyncio.CancelledError:
            raise
        except Exception as exc:  # any upstream failure means: reconnect
            reason = type(exc).__name__
        attempt += 1
        delay = backoff_ms(attempt, jitter)
        log.warning(
            "reconnect attempt=%d reason=%s delay_ms=%d dropped=%d",
            attempt,
            reason,
            delay,
            book.dropped,
        )
        await sleep_ms(delay)
    return book


def main() -> int:  # pragma: no cover - wiring only; every part is tested
    import websockets  # noqa: PLC0415
    from redis.asyncio import Redis as RedisClient  # noqa: PLC0415

    url = os.environ.get("REDIS_URL", "")
    if not url.startswith(("redis://", "rediss://")):
        sys.stderr.write("REDIS_URL is not set (redis:// or rediss://)\n")
        return 2
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    client = RedisClient.from_url(url)

    def connect(target: str) -> Any:
        return websockets.connect(target, open_timeout=10, ping_interval=20, max_size=2**16)

    try:
        asyncio.run(run(client, connect))
    except KeyboardInterrupt:
        return 0
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
