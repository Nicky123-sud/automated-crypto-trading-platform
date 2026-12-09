"""TD-13 (A40): a price keeps the label of the message it came from, on the endpoint and the socket.

One mapping at the API edge: the relay's ``public`` (real Binance public market data) is ``live``;
``live``, ``testnet`` and ``simulated`` pass through; anything else, or nothing, is ``unavailable``
with a fixed reason, never ``live``.
"""

from __future__ import annotations

import json
from types import SimpleNamespace
from typing import Any

import pytest
from hypothesis import given
from hypothesis import strategies as st

from tradeapi.market.sources import SOURCE_LABELS, UNKNOWN_SOURCE_REASON, source_label
from tradeapi.market.ws import annotate

from .test_read_endpoints_unit import BOUND, FakeRedis, client_for

NOW_TS = "2027-01-15T08:00:00+00:00"
EXCHANGE_MS = 1_800_000_000_000  # = NOW_TS


def message(symbol: str = "BTC/USDT", **overrides: Any) -> str:
    body: dict[str, Any] = {
        "symbol": symbol,
        "bid": "1.50",
        "ask": "1.51",
        "last": "1.505",
        "exchange_ts": NOW_TS,
        "received_ts": NOW_TS,
        "source": "public",
    }
    body.update(overrides)
    return json.dumps({k: v for k, v in body.items() if v is not None})


# The mapping ----------------------------------------------------------------------------------


def test_the_mapping_table_is_exactly_the_allow_list() -> None:
    assert dict(SOURCE_LABELS) == {
        "public": "live",
        "live": "live",
        "testnet": "testnet",
        "simulated": "simulated",
    }


@pytest.mark.parametrize(
    "raw", [None, "", "PUBLIC", "Live", "dry-run", "paper", "unknown", 1, True]
)
def test_anything_else_is_unavailable(raw: object) -> None:
    assert source_label(raw) == "unavailable"


@given(st.one_of(st.text(), st.integers(), st.none(), st.booleans()))
def test_no_input_outside_the_allow_list_is_ever_live(raw: object) -> None:
    if raw not in ("public", "live"):
        assert source_label(raw) != "live"


# The socket (annotate) -------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("stored", "shown"),
    [("public", "live"), ("live", "live"), ("testnet", "testnet"), ("simulated", "simulated")],
)
def test_the_socket_keeps_the_stored_label(stored: str, shown: str) -> None:
    out = annotate(message(source=stored), EXCHANGE_MS)
    assert out is not None and out["type"] == "price" and out["source"] == shown


@pytest.mark.parametrize("stored", ["mystery", "", None])
def test_the_socket_sends_unavailable_for_an_unknown_or_missing_label(stored: str | None) -> None:
    out = annotate(message(source=stored), EXCHANGE_MS)
    assert out == {
        "type": "status",
        "symbol": "BTC/USDT",
        "status": "unavailable",
        "reason": UNKNOWN_SOURCE_REASON,
    }


# The endpoint (GET /api/v1/prices) -------------------------------------------------------------


def prices_for(stored: dict[str, str]) -> dict[str, dict[str, Any]]:
    redis = FakeRedis({f"prices:last:{k}": v for k, v in stored.items()})
    with client_for(BOUND) as client:
        client.app.state.auth = SimpleNamespace(redis=redis)  # type: ignore[attr-defined]
        body = client.get("/api/v1/prices").json()
    return {p["symbol"]: p for p in body["prices"]}


def test_the_endpoint_keeps_the_stored_label() -> None:
    by = prices_for(
        {
            "BTCUSDT": message("BTC/USDT", source="simulated"),
            "ETHUSDT": message("ETH/USDT", source="testnet"),
            "BNBUSDT": message("BNB/USDT", source="public"),
        }
    )
    assert by["BTC/USDT"]["source"] == "simulated" and by["BTC/USDT"]["last"] == "1.505"
    assert by["ETH/USDT"]["source"] == "testnet"
    assert by["BNB/USDT"]["source"] == "live"


def test_the_endpoint_never_shows_an_unknown_label_or_its_numbers() -> None:
    by = prices_for(
        {
            "BTCUSDT": message("BTC/USDT", source="mystery"),
            "ETHUSDT": message("ETH/USDT", source=None),
        }
    )
    for pair in ("BTC/USDT", "ETH/USDT"):
        assert by[pair]["source"] == "unavailable"
        assert by[pair]["reason"] == UNKNOWN_SOURCE_REASON
        assert by[pair]["bid"] is None and by[pair]["last"] is None
