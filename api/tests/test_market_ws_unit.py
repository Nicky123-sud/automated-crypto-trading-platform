"""The live-price relay without services: staleness, validation, refusals (S2-07)."""

from __future__ import annotations

import json
from typing import Any

import pytest
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from tradeapi.app import create_app
from tradeapi.market.ws import PAIRS, STALE_AFTER_MS, annotate

from .conftest import make_settings

EXCHANGE_MS = 1_800_000_000_000  # 2027-01-15T08:00:00Z
ORIGIN = "https://app.example.test"


def message(**overrides: Any) -> str:
    body = {
        "symbol": "BNB/USDT",
        "bid": "450.53000000",
        "ask": "450.54000000",
        "last": "450.53000000",
        "exchange_ts": "2027-01-15T08:00:00+00:00",
        "received_ts": "2027-01-15T08:00:00.050000+00:00",
        "source": "public",
    }
    body.update(overrides)
    return json.dumps(body)


def test_fresh_at_30_seconds_stale_after() -> None:
    assert STALE_AFTER_MS == 30_000
    assert annotate(message(), EXCHANGE_MS)["stale"] is False  # type: ignore[index]
    assert annotate(message(), EXCHANGE_MS + 30_000)["stale"] is False  # type: ignore[index]
    assert annotate(message(), EXCHANGE_MS + 30_001)["stale"] is True  # type: ignore[index]
    assert annotate(message(), EXCHANGE_MS + 31_000)["stale"] is True  # type: ignore[index]


def test_prices_pass_through_as_the_exact_strings() -> None:
    out = annotate(message(), EXCHANGE_MS)
    assert out is not None
    # TD-13: the relay's "public" is shown as "live" (market.sources); the numbers stay exact.
    assert out["type"] == "price" and out["bid"] == "450.53000000" and out["source"] == "live"
    assert "heartbeat" not in out
    beat = annotate(message(), EXCHANGE_MS, heartbeat=True)
    assert beat is not None and beat["heartbeat"] is True


@pytest.mark.parametrize(
    "raw",
    [
        message(symbol="SOL/USDT"),
        message(bid=450.53),  # a number, not a string
        message(exchange_ts="not a time"),
        message(exchange_ts="2027-01-15T08:00:00"),  # no time zone
        json.dumps({"symbol": "BTC/USDT"}),
        "not json",
        "[]",
        b"\xff\xfe",
    ],
)
def test_invalid_messages_are_never_forwarded(raw: str | bytes) -> None:
    assert annotate(raw, EXCHANGE_MS) is None


def test_the_relay_serves_exactly_the_approved_pairs() -> None:
    assert PAIRS == ("BTC/USDT", "ETH/USDT", "BNB/USDT")


def test_without_a_session_the_socket_is_closed_4401() -> None:
    app = create_app(make_settings(WEB_ORIGINS=ORIGIN), checks={})
    with TestClient(app, base_url="https://testserver") as client:
        with (
            pytest.raises(WebSocketDisconnect) as closed,
            client.websocket_connect("/api/v1/ws/prices", headers={"origin": ORIGIN}),
        ):
            pass
        assert closed.value.code == 4401


@pytest.mark.parametrize("value", ["http://app.example.test", "https://x.test/path", "ftp://x"])
def test_web_origins_are_validated(value: str) -> None:
    with pytest.raises(ValueError):
        make_settings(env="production", WEB_ORIGINS=value)


def test_local_http_origins_outside_production() -> None:
    settings = make_settings(WEB_ORIGINS="http://localhost:3000, https://app.example.test")
    assert settings.web_origins == ("http://localhost:3000", "https://app.example.test")
    assert make_settings().web_origins == ()
