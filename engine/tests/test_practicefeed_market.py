"""S4-28 step 2 (#426, ADR-019): what the feed asks the exchange for the permission gate, and how
it reads the answers. The rounds themselves need a database: risk/tests/test_market_inputs_db.py.
"""

from __future__ import annotations

import json
import threading
from collections.abc import Iterator
from datetime import UTC, datetime
from decimal import Decimal
from http.server import BaseHTTPRequestHandler, HTTPServer
from typing import Any
from urllib.error import HTTPError

import pytest
from riskengine.exchange_rules import Published

from engine.practicefeed import market
from engine.practicefeed.market import RateLimitedError, book_from, fetch, rules_from, trading_from

ALL = [{"symbol": s, "status": "TRADING"} for s in ("BTCUSDT", "ETHUSDT", "BNBUSDT")]


def test_a_depth_answer_is_a_book() -> None:
    raw = json.dumps({"lastUpdateId": 1, "bids": [["99", "1"]], "asks": [["101", "2"]]}).encode()
    assert book_from(raw).bids == ((Decimal(99), Decimal(1)),)


@pytest.mark.parametrize("raw", [b"", b"<html>", b"[]", b"{}", b'{"bids": [], "asks": []}'])
def test_a_bad_depth_answer_raises(raw: bytes) -> None:
    with pytest.raises(ValueError):
        book_from(raw)


def test_only_the_word_trading_is_trading() -> None:
    rows = [ALL[0], {**ALL[1], "status": "BREAK"}, {"symbol": "BNBUSDT"}]
    assert trading_from(json.dumps({"symbols": rows}).encode()) == {
        "BTC/USDT": True,
        "ETH/USDT": False,
        "BNB/USDT": False,
    }


@pytest.mark.parametrize(
    "answer",
    [
        [],
        {},
        {"symbols": None},
        {"symbols": ALL[:2]},
        {"symbols": [*ALL, ALL[0]]},
        {"symbols": [1]},
    ],
)
def test_an_answer_that_does_not_name_every_pair_once_raises(answer: Any) -> None:
    with pytest.raises(ValueError):
        trading_from(json.dumps(answer).encode())


AT = datetime(2026, 12, 28, tzinfo=UTC)
FILTERS: list[Any] = [
    {"filterType": "PRICE_FILTER", "minPrice": "0.10000000", "tickSize": "0.10000000"},
    {"filterType": "LOT_SIZE", "minQty": "0.00200000", "stepSize": "0.00100000"},
    {"filterType": "MARKET_LOT_SIZE", "minQty": "0.00000000", "stepSize": "0.00000000"},
    {"filterType": "NOTIONAL", "minNotional": "5.00000000", "maxNotional": "9000000.00000000"},
]


def rules(filters: object) -> list[Decimal | None]:
    """The four rules of BTC/USDT when its filters are ``filters``."""
    rows = [{**ALL[0], "filters": filters}, *ALL[1:]]
    found = rules_from(json.dumps({"symbols": rows}).encode(), AT)
    assert set(found) == {"BTC/USDT", "ETH/USDT", "BNB/USDT"}
    assert found["ETH/USDT"] == Published(AT, None, None, None, None)  # it names no filter
    one = found["BTC/USDT"]
    assert one.seen_at == AT
    return [one.tick_size, one.step_size, one.min_qty, one.min_notional]


def test_the_order_rules_are_read_from_their_own_filters() -> None:
    assert rules(FILTERS) == [Decimal("0.1"), Decimal("0.001"), Decimal("0.002"), Decimal(5)]


@pytest.mark.parametrize(
    "value", [None, 0.1, 1, "", "0", "0.00000000", "-0.1", "NaN", "Infinity", "much", ["0.1"]]
)
def test_a_rule_that_is_not_a_positive_number_as_text_is_missing(value: object) -> None:
    changed = [{**FILTERS[0], "tickSize": value}, *FILTERS[1:]]
    assert rules(changed) == [None, Decimal("0.001"), Decimal("0.002"), Decimal(5)]


@pytest.mark.parametrize(
    ("filters", "known"),
    [
        (None, 0),
        ({}, 0),
        ([], 0),
        (["PRICE_FILTER"], 0),
        (FILTERS[1:], 3),
        ([*FILTERS, FILTERS[1]], 2),  # two answers for one rule are no answer
    ],
)
def test_a_filter_that_is_absent_or_there_twice_is_missing(filters: object, known: int) -> None:
    assert sum(value is not None for value in rules(filters)) == known


@pytest.fixture
def server() -> Iterator[tuple[str, dict[str, Any]]]:
    said: dict[str, Any] = {"status": 200, "headers": {}, "body": b"{}", "asked": 0}

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            said["asked"] += 1
            self.send_response(said["status"])
            for name, value in said["headers"].items():
                self.send_header(name, value)
            self.end_headers()
            self.wfile.write(said["body"])

        def log_message(self, *_: object) -> None:
            return None

    http = HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=http.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{http.server_port}/", said
    http.shutdown()
    http.server_close()


@pytest.mark.parametrize(
    ("status", "header", "wait"),
    [
        (429, "120", 120),
        (418, "7200", 7200),
        (418, "9999999", 259_200),
        (429, "1", 60),
        (429, None, 60),
        (429, "soon", 60),
        (429, "-5", 60),
    ],
)
def test_the_exchange_names_how_long_to_be_silent(
    server: tuple[str, dict[str, Any]], status: int, header: str | None, wait: int
) -> None:
    url, said = server
    said |= {"status": status, "headers": {} if header is None else {"Retry-After": header}}
    with pytest.raises(RateLimitedError) as caught:
        fetch(url)
    assert caught.value.wait_seconds == wait and said["asked"] == 1


def test_the_units_used_are_read_and_nonsense_is_none(server: tuple[str, dict[str, Any]]) -> None:
    url, said = server
    said["headers"] = {"X-MBX-USED-WEIGHT-1M": "1044"}
    assert fetch(url).weight == 1044
    said["headers"] = {"X-MBX-USED-WEIGHT-1M": "many"}
    assert fetch(url).weight is None


def test_other_failures_raise_and_redirects_are_not_followed(
    server: tuple[str, dict[str, Any]], monkeypatch: pytest.MonkeyPatch
) -> None:
    url, said = server
    said |= {"status": 302, "headers": {"Location": "/elsewhere"}}
    with pytest.raises(HTTPError):
        fetch(url)
    said |= {"status": 503, "headers": {}}
    with pytest.raises(HTTPError):
        fetch(url)
    monkeypatch.setattr(market, "MAX_ANSWER_BYTES", 1)
    said["status"] = 200
    with pytest.raises(ValueError, match="too large"):
        fetch(url)
    assert said["asked"] == 3
