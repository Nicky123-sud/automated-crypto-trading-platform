"""The live-price relay against real Redis and a real session (S2-07). Runs where the services run
(CI ``quality`` job); skipped without them unless ``REQUIRE_DB=1``.

The app's clock is the frozen TOTP clock, so staleness is tested without waiting 31 real seconds.
"""

from __future__ import annotations

import json
import time
from collections.abc import Iterator
from datetime import UTC, datetime
from typing import Any

import pytest
import redis as redis_sync
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from tradeapi.app import create_app
from tradeapi.auth.cookies import SESSION_COOKIE
from tradeapi.auth.passwords import Passwords
from tradeapi.market.ws import MAX_SOCKETS_PER_SESSION, PAIRS

from ..auth.conftest import (
    BACKEND_OPTIONS,
    FAST_HASHER,
    HMAC_KEY,
    KEK_B64,
    AuthClient,
    FakeClock,
    Services,
    require_services,
    seed_user,
    services,  # noqa: F401 - the session fixture
)
from ..conftest import make_settings

require_services()

ORIGIN = "https://app.example.test"
WS = "/api/v1/ws/prices"


def body_at(epoch_seconds: float, symbol: str = "BNB/USDT") -> str:
    ts = datetime.fromtimestamp(epoch_seconds, tz=UTC).isoformat()
    return json.dumps(
        {
            "symbol": symbol,
            "bid": "450.53000000",
            "ask": "450.54000000",
            "last": "450.53000000",
            "exchange_ts": ts,
            "received_ts": ts,
            "source": "public",
        }
    )


@pytest.fixture
def redis_client(services: Services) -> Iterator[redis_sync.Redis]:  # noqa: F811
    client = redis_sync.Redis.from_url(services.redis_url)
    for pair in PAIRS:
        client.delete(f"prices:last:{pair.replace('/', '')}")
    yield client
    client.close()


@pytest.fixture
def signed_in(services: Services) -> Iterator[AuthClient]:  # noqa: F811
    settings = make_settings(
        DATABASE_URL=services.api_url,
        REDIS_URL=services.redis_url,
        TOTP_KEK=KEK_B64,
        AUTH_HMAC_KEY=HMAC_KEY,  # TD-07: the run's key, so the seeded user signs in
        WEB_ORIGINS=ORIGIN,
    )
    clock = FakeClock()
    app = create_app(settings, passwords=Passwords(FAST_HASHER), clock=clock)
    with TestClient(app, base_url="https://testserver", backend_options=BACKEND_OPTIONS) as client:
        auth = AuthClient(client=client, clock=clock)
        auth.sign_in(seed_user(services))
        # The login cookie is Secure (__Host-). Browsers send it over wss://, but the test client
        # opens ws://, so the same value is set again without the flag for the WebSocket tests.
        token = auth.last[SESSION_COOKIE]
        client.cookies.clear()
        client.cookies.set(SESSION_COOKIE, token)
        auth.csrf_token = ""  # the CSRF cookie was cleared too; fetch a new one when needed
        yield auth


def receive_until(ws: Any, predicate: Any, limit: int = 20) -> dict[str, Any]:
    for _ in range(limit):
        message: dict[str, Any] = ws.receive_json()
        if predicate(message):
            return message
    raise AssertionError("no matching message")


def test_a_published_price_reaches_the_client_within_one_second(
    signed_in: AuthClient, redis_client: redis_sync.Redis
) -> None:
    with signed_in.client.websocket_connect(WS, headers={"origin": ORIGIN}) as ws:
        # The first heartbeat (no price stored yet) says unavailable for every pair, never a zero.
        first = [ws.receive_json() for _ in PAIRS]
        assert all(
            m == {"type": "status", "symbol": p, "status": "unavailable"}
            for m, p in zip(first, PAIRS, strict=True)
        )
        started = time.monotonic()
        redis_client.publish("prices.BNBUSDT", body_at(signed_in.clock.now))
        message = receive_until(ws, lambda m: m.get("type") == "price")
        assert time.monotonic() - started < 1.5  # 1 s budget, plus the relay's 1 s poll
        assert message["symbol"] == "BNB/USDT" and message["bid"] == "450.53000000"
        assert message["stale"] is False and "heartbeat" not in message


def test_a_dead_feed_shows_stale_within_31_seconds(
    signed_in: AuthClient, redis_client: redis_sync.Redis
) -> None:
    redis_client.set("prices:last:BNBUSDT", body_at(signed_in.clock.now))
    with signed_in.client.websocket_connect(WS, headers={"origin": ORIGIN}) as ws:
        fresh = receive_until(ws, lambda m: m.get("symbol") == "BNB/USDT")
        assert fresh["stale"] is False and fresh["heartbeat"] is True
        signed_in.clock.now += 31  # the feed published nothing for 31 s
        stale = receive_until(ws, lambda m: m.get("symbol") == "BNB/USDT")
        assert stale["stale"] is True and stale["bid"] == "450.53000000"


@pytest.mark.parametrize("headers", [{}, {"origin": "https://evil.example.test"}])
def test_a_wrong_or_missing_origin_is_refused_4403(
    signed_in: AuthClient, headers: dict[str, str]
) -> None:
    with (
        pytest.raises(WebSocketDisconnect) as closed,
        signed_in.client.websocket_connect(WS, headers=headers),
    ):
        pass
    assert closed.value.code == 4403


def test_at_most_five_sockets_per_session(
    signed_in: AuthClient, redis_client: redis_sync.Redis
) -> None:
    opened = []
    try:
        for _ in range(MAX_SOCKETS_PER_SESSION):
            ws = signed_in.client.websocket_connect(WS, headers={"origin": ORIGIN})
            ws.__enter__()
            ws.receive_json()
            opened.append(ws)
        with (
            pytest.raises(WebSocketDisconnect) as closed,
            signed_in.client.websocket_connect(WS, headers={"origin": ORIGIN}),
        ):
            pass
        assert closed.value.code == 4403
    finally:
        for ws in opened:
            ws.__exit__(None, None, None)


def test_a_signed_out_session_cannot_connect(signed_in: AuthClient) -> None:
    token = signed_in.client.cookies.get(SESSION_COOKIE)
    assert signed_in.post("/logout").status_code == 200
    signed_in.client.cookies.set(SESSION_COOKIE, token or "")  # the revoked session's cookie
    with (
        pytest.raises(WebSocketDisconnect) as closed,
        signed_in.client.websocket_connect(WS, headers={"origin": ORIGIN}),
    ):
        pass
    assert closed.value.code == 4401
