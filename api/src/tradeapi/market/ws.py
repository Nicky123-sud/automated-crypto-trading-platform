"""Live prices to browsers over an authenticated WebSocket (S2-07, FR-05).

``GET /api/v1/ws/prices`` (declaration ``session``: any signed-in context; prices are public
market data and nothing account-specific is sent):

- refused before it is accepted when there is no session (4401), when the ``Origin`` is not in
  ``WEB_ORIGINS`` (4403; the Origin check is the WebSocket's CSRF protection) or when the session
  already holds 5 price sockets (4403);
- relays every message the feed publishes on ``prices.*`` and adds ``stale``: true when
  ``now - exchange_ts > 30 s``; the relay computes it, not the publisher;
- every 5 s sends a heartbeat per pair from ``prices:last:<SYMBOL>``, so a dead feed shows
  ``stale: true`` within 31 s instead of silence;
- listens for the browser's close while it relays (TD-43): a closed or reloaded page frees its place
  and its Redis subscription at once, not at the next send. Anything the browser sends is ignored;
- if Redis cannot be reached, sends ``{"type": "status", "status": "unavailable"}``, never an old
  price without its flag, and tries again.

Prices stay the strings the exchange sent. Time is integer milliseconds (the no-float check covers
this package).
"""

from __future__ import annotations

import asyncio
import json
from collections import Counter
from datetime import UTC, datetime, timedelta
from typing import Any, Final

from fastapi import APIRouter, WebSocket, WebSocketDisconnect, WebSocketException
from redis.asyncio import Redis
from redis.exceptions import RedisError

from tradeapi.auth.cookies import SESSION_COOKIE
from tradeapi.auth.crypto import token_hash
from tradeapi.market.sources import UNKNOWN_SOURCE_REASON, source_label
from tradeapi.rbac import Declaration, requires
from tradeapi.rbac.deps import WS_FORBIDDEN

__all__ = [
    "HEARTBEAT_MS",
    "MAX_SOCKETS_PER_SESSION",
    "PAIRS",
    "STALE_AFTER_MS",
    "annotate",
    "router",
]

PAIRS: Final = ("BTC/USDT", "ETH/USDT", "BNB/USDT")  # A13, A30 (ADR-013); same as the feed
STALE_AFTER_MS: Final = 30_000
HEARTBEAT_MS: Final = 5_000
MAX_SOCKETS_PER_SESSION: Final = 5
FIELDS: Final = ("symbol", "bid", "ask", "last", "exchange_ts", "received_ts")
UNAVAILABLE: Final = {"type": "status", "status": "unavailable"}
EPOCH: Final = datetime(1970, 1, 1, tzinfo=UTC)
ONE_MS: Final = timedelta(milliseconds=1)

router = APIRouter()


def _key(pair: str) -> str:
    return pair.replace("/", "")


def annotate(raw: str | bytes, now_ms: int, *, heartbeat: bool = False) -> dict[str, Any] | None:
    """The message for the browser with its ``stale`` flag, or None if it is not a valid price.

    TD-13 (A40): ``source`` is the label from ``market.sources`` (the relay's ``public`` is
    ``live``). A price whose source is unknown or missing is sent as that pair's ``unavailable``
    status, never as a price.
    """
    try:
        data = json.loads(raw)
        if not isinstance(data, dict) or any(not isinstance(data.get(f), str) for f in FIELDS):
            return None
        if data["symbol"] not in PAIRS:
            return None
        exchange_ts = datetime.fromisoformat(data["exchange_ts"])
        if exchange_ts.tzinfo is None:
            return None
    except (ValueError, UnicodeDecodeError):
        return None
    label = source_label(data.get("source"))
    if label == "unavailable":
        return {
            "type": "status",
            "symbol": data["symbol"],
            "status": "unavailable",
            "reason": UNKNOWN_SOURCE_REASON,
        }
    exchange_ms = (exchange_ts - EPOCH) // ONE_MS
    message: dict[str, Any] = {"type": "price", **{f: data[f] for f in FIELDS}, "source": label}
    message["stale"] = now_ms - exchange_ms > STALE_AFTER_MS
    if heartbeat:
        message["heartbeat"] = True
    return message


def _now_ms(websocket: WebSocket) -> int:
    """The app's clock (the same one TOTP uses; tests freeze it) in integer milliseconds."""
    return int(websocket.app.state.clock() * 1000)


def _origin_allowed(websocket: WebSocket) -> bool:
    allowed = getattr(websocket.app.state, "web_origins", ())
    origin = websocket.headers.get("origin")
    return origin is not None and origin in allowed


def _redis_of(websocket: WebSocket) -> Redis | None:
    redis = getattr(getattr(websocket.app.state, "auth", None), "redis", None)
    return redis if isinstance(redis, Redis) else None


async def _heartbeat(websocket: WebSocket, redis: Redis) -> None:
    for pair in PAIRS:
        raw = await redis.get(f"prices:last:{_key(pair)}")
        message = annotate(raw, _now_ms(websocket), heartbeat=True) if raw is not None else None
        await websocket.send_json(
            message or {"type": "status", "symbol": pair, "status": "unavailable"}
        )


async def _relay(websocket: WebSocket, redis: Redis) -> None:
    pubsub = redis.pubsub()
    try:
        await pubsub.psubscribe("prices.*")
        next_beat = _now_ms(websocket)
        while True:
            if _now_ms(websocket) >= next_beat:
                await _heartbeat(websocket, redis)
                next_beat = _now_ms(websocket) + HEARTBEAT_MS
            event = await pubsub.get_message(ignore_subscribe_messages=True, timeout=1)
            if event is not None and event.get("type") == "pmessage":
                message = annotate(event["data"], _now_ms(websocket))
                if message is not None:
                    await websocket.send_json(message)
    finally:
        await pubsub.aclose()


async def _serve(websocket: WebSocket) -> None:
    """Relay until cancelled, or until a send finds the browser gone."""
    while True:
        redis = _redis_of(websocket)
        try:
            if redis is None:
                raise RedisError("no redis")
            await _relay(websocket, redis)
        except (RedisError, OSError, TimeoutError):
            await websocket.send_json(UNAVAILABLE)
            await asyncio.sleep(1)


async def _closed(websocket: WebSocket) -> None:
    """Return when the browser closes the connection (TD-43)."""
    while (await websocket.receive())["type"] != "websocket.disconnect":
        pass


@router.websocket("/api/v1/ws/prices", dependencies=[requires(Declaration.SESSION)])
async def prices(websocket: WebSocket) -> None:
    if not _origin_allowed(websocket):
        raise WebSocketException(code=WS_FORBIDDEN, reason="origin")
    session = token_hash(websocket.cookies.get(SESSION_COOKIE, ""))
    sockets: Counter[str] = websocket.app.state.price_sockets
    if sockets[session] >= MAX_SOCKETS_PER_SESSION:
        raise WebSocketException(code=WS_FORBIDDEN, reason="too_many_sockets")
    sockets[session] += 1
    try:
        await websocket.accept()
        # The group waits for the cancelled relay, so its Redis subscription is closed before the
        # place is given back below.
        async with asyncio.TaskGroup() as tasks:
            relay = tasks.create_task(_serve(websocket))
            await _closed(websocket)
            relay.cancel()
    except* WebSocketDisconnect:
        pass
    finally:
        sockets[session] -= 1
        if sockets[session] <= 0:
            del sockets[session]
