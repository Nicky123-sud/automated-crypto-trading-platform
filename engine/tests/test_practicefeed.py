"""S4-21 (ADR-017): the practice feed's parsing, loop and settings (no database)."""

from __future__ import annotations

import asyncio
import json
import threading
from collections.abc import Iterator, Mapping
from datetime import UTC, datetime
from decimal import Decimal
from http.server import BaseHTTPRequestHandler, HTTPServer
from typing import Any, cast
from urllib.error import HTTPError
from urllib.parse import parse_qs

import pytest
from riskengine.equity import Mark

from engine.practicefeed import __main__ as feed_module
from engine.practicefeed.__main__ import Feed, Tick, main, marks_from, public_bids, serve

AT = datetime(2026, 12, 24, 12, tzinfo=UTC)
BTC = {"symbol": "BTCUSDT", "bidPrice": "64000.10", "bidQty": "1", "askPrice": "64000.11"}
ETH = {"symbol": "ETHUSDT", "bidPrice": "3000.00", "bidQty": "1", "askPrice": "3000.01"}


def test_marks_are_the_bids_at_the_time_the_request_was_sent() -> None:
    assert marks_from(json.dumps([BTC, ETH]).encode(), AT) == {
        "BTC/USDT": Mark("BTC/USDT", Decimal("64000.10"), AT),
        "ETH/USDT": Mark("ETH/USDT", Decimal("3000.00"), AT),
    }


@pytest.mark.parametrize(
    "row",
    [
        "BTCUSDT",
        {**BTC, "symbol": "DOGEUSDT"},
        {**BTC, "bidPrice": 64000.1},  # a float is never a price
        {**BTC, "bidPrice": "NaN"},
        {**BTC, "bidPrice": "0"},
        {**BTC, "bidPrice": "-1"},
        {"symbol": "BTCUSDT"},
    ],
)
def test_a_bad_row_is_left_out_and_the_others_stay(row: Any) -> None:
    assert set(marks_from(json.dumps([row, ETH]).encode(), AT)) == {"ETH/USDT"}


@pytest.mark.parametrize("raw", [b"not json", b"{}"])
def test_a_bad_answer_raises(raw: bytes) -> None:
    with pytest.raises(ValueError):
        marks_from(raw, AT)


@pytest.fixture
def server() -> Iterator[tuple[str, list[str]]]:
    asked: list[str] = []

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            asked.append(self.path)
            if self.path.startswith("/moved"):
                self.send_response(302)
                self.send_header("Location", "/elsewhere")
                self.end_headers()
                return
            body = json.dumps([BTC, ETH]).encode()
            self.send_response(200)
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *_: object) -> None:
            return None

    http = HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=http.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{http.server_port}", asked
    http.shutdown()
    http.server_close()


def test_the_bids_are_asked_for_the_approved_pairs_only(server: tuple[str, list[str]]) -> None:
    base, asked = server
    before = datetime.now(UTC)
    marks: Mapping[str, Mark] = asyncio.run(public_bids(base)())  # type: ignore[arg-type]
    assert set(marks) == {"BTC/USDT", "ETH/USDT"}
    assert before <= marks["BTC/USDT"].at <= datetime.now(UTC)
    path, query = asked[0].split("?")
    assert path == "/api/v3/ticker/bookTicker"
    symbols = json.loads(parse_qs(query)["symbols"][0])
    assert sorted(symbols) == ["BNBUSDT", "BTCUSDT", "ETHUSDT"]


def test_a_redirect_is_never_followed(server: tuple[str, list[str]]) -> None:
    base, asked = server
    with pytest.raises(HTTPError):
        asyncio.run(public_bids(f"{base}/moved")())  # type: ignore[arg-type]
    assert len(asked) == 1


class Scripted:
    def __init__(self, *results: Tick | Exception) -> None:
        self.results = list(results)

    async def tick(self) -> Tick:
        result = self.results.pop(0)
        if isinstance(result, Exception):
            raise result
        return result


def test_a_failed_tick_is_counted_and_the_next_one_still_runs() -> None:
    script = Scripted(RuntimeError("db"), Tick(None, "clean"), Tick(Decimal(1), None))
    failed = asyncio.run(serve(cast(Feed, script), asyncio.Event(), ticks=3, every=0))
    assert failed == 1 and script.results == []


def test_a_stop_ends_the_loop_at_once() -> None:
    async def run() -> int:
        stop = asyncio.Event()
        stop.set()
        return await serve(cast(Feed, Scripted()), stop)

    assert asyncio.run(run()) == 0


@pytest.mark.parametrize(
    "env",
    [
        {},
        {"DATABASE_URL": "x", "TRADEPLAT_ACCOUNT_ID": ""},
        {"DATABASE_URL": "x", "TRADEPLAT_ACCOUNT_ID": "not-a-uuid"},
        {"TRADEPLAT_ACCOUNT_ID": "8a0e1a52-4f6c-4b7c-9d33-1d2c3b4a5f60"},
    ],
)
def test_missing_settings_stop_it_from_starting(env: dict[str, str]) -> None:
    assert main(env) == 2


def test_main_serves_the_configured_account(monkeypatch: pytest.MonkeyPatch) -> None:
    served: list[Any] = []

    async def fake(feed: Feed, stop: asyncio.Event) -> int:
        served.append(str(feed.account_id))
        return 0

    monkeypatch.setattr(feed_module, "serve", fake)
    account = "8a0e1a52-4f6c-4b7c-9d33-1d2c3b4a5f60"
    env = {
        "DATABASE_URL": "postgresql+psycopg://nobody:placeholder@127.0.0.1:1/none",
        "TRADEPLAT_ACCOUNT_ID": account,
    }
    assert main(env) == 0 and served == [account]
