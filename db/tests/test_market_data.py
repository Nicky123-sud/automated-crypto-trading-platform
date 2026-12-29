"""S3-15 (#324): the market-data services against a real database, with their own role's rights.

The exchange is a stand-in: made-up candles with a clock that the test moves, and a local WebSocket
server that cuts connections. Nothing here reaches Binance.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import time
from collections.abc import Callable, Iterator
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest

if not os.environ.get("DATABASE_URL"):
    if os.environ.get("REQUIRE_DB") == "1":
        raise RuntimeError("REQUIRE_DB=1 but DATABASE_URL is not set")
    pytest.skip("DATABASE_URL not set; database tests run in CI", allow_module_level=True)

import psycopg
import websockets
from engine.downloader.binance_vision import Candle
from engine.downloader.store import TIMEFRAMES, insert_candles
from engine.marketdata import __main__ as service_module
from engine.marketdata import check, retention
from engine.marketdata.__main__ import BACKFILL, CandleService, QuietError, serve
from engine.marketdata.klines import PAGE, RateLimitedError, UpstreamError, floor_time
from engine.marketdata.store import silence
from engine.practicefeed.market import Market
from engine.recorder import __main__ as recorder
from engine.recorder.session import APPROVED_PAIRS
from sqlalchemy.ext.asyncio import create_async_engine

URL = os.environ["DATABASE_URL"].replace("postgresql+psycopg://", "postgresql://", 1)
EXCHANGE = "test"
MINUTE = timedelta(minutes=1)
MIDNIGHT = datetime(2026, 12, 1, tzinfo=UTC)  # a month begins
SERIES = len(APPROVED_PAIRS) * len(TIMEFRAMES)

Connection = psycopg.Connection[Any]


def connect(role: str | None = "market_app") -> Connection:
    """As the services connect: every statement runs with the rights of ``market_app``."""
    return psycopg.connect(URL, options=f"-c role={role}" if role else "")


def clean() -> None:
    tables = (
        "candles",
        "orderbook_snapshots",
        "public_trades",
        "market_data_status",
        "market_data_gaps",
    )
    with connect(None) as conn:
        for table in tables:
            conn.execute(f"DELETE FROM {table} WHERE exchange = 'test'")  # noqa: S608
        conn.execute("UPDATE market_rounds SET quiet_until = '-infinity'")


@pytest.fixture(autouse=True)
def empty(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Iterator[None]:
    monkeypatch.setattr(recorder, "EXCHANGE", EXCHANGE)
    monkeypatch.setattr(recorder, "HEARTBEAT", tmp_path / "recorder.tick")
    monkeypatch.setattr(service_module, "HEARTBEAT", tmp_path / "marketdata.tick")
    clean()
    yield
    clean()


def rows(sql: str, *params: object) -> list[tuple[Any, ...]]:
    with connect(None) as conn:
        return conn.execute(sql, params).fetchall()


def quiet(until: str) -> None:
    with connect(None) as conn:
        conn.execute("UPDATE market_rounds SET quiet_until = %s", (until,))


def left() -> float:
    """Seconds of silence that are stored."""
    sql = "SELECT extract(epoch FROM quiet_until - clock_timestamp()) FROM market_rounds"
    return float(rows(sql)[0][0])


class Killed(BaseException):
    """The process is gone: nothing in the service may catch this."""


class Exchange:
    """Every candle that is closed at ``now``, except the ones it never had."""

    def __init__(self, now: datetime) -> None:
        self.now = now
        self.never: set[tuple[str, datetime]] = set()
        self.asked: list[tuple[str, str, datetime, datetime]] = []
        self.fail: BaseException | None = None
        self.fail_at: int | None = None
        self.requests = 0  # of any kind

    def server_time(self) -> datetime:
        self.requests += 1
        return self.now

    def candles(self, pair: str, timeframe: str, first: datetime, last: datetime) -> list[Candle]:
        self.requests += 1
        self.asked.append((pair, timeframe, first, last))
        if self.fail is not None and self.fail_at in {None, len(self.asked)}:
            raise self.fail
        step = TIMEFRAMES[timeframe]
        assert last + step <= self.now, "a candle that is still forming was asked for"
        found: list[Candle] = []
        at = first
        while at <= last and len(found) < PAGE:
            if (timeframe, at) not in self.never:
                price = Decimal(100)
                found.append(Candle(at, price, price, price, price, Decimal(1)))
            at += step
        return found


def service(exchange: Exchange) -> CandleService:
    return CandleService(exchange, connect, EXCHANGE, pause=lambda: None)


def stored(timeframe: str, pair: str = "BTC/USDT") -> list[datetime]:
    sql = (
        "SELECT open_time FROM candles WHERE exchange = 'test' AND symbol = %s AND timeframe = %s"
        " ORDER BY open_time"
    )
    return [row[0] for row in rows(sql, pair, timeframe)]


def gaps(series: str, pair: str = "BTC/USDT") -> list[tuple[Any, ...]]:
    """Each gap: first and last missing, how many, and whether it was filled."""
    sql = (
        "SELECT gap_start, gap_end, missing, closed_at IS NOT NULL FROM market_data_gaps"
        " WHERE exchange = 'test' AND symbol = %s AND series = %s ORDER BY gap_start"
    )
    return rows(sql, pair, series)


def seed(timeframe: str, first: datetime, last: datetime) -> None:
    """History from before the service ran, so that a test reads minutes and not a month."""
    step = TIMEFRAMES[timeframe]
    price = Decimal(100)
    count = (last - first) // step + 1
    with connect() as conn:
        for pair in APPROVED_PAIRS:
            candles = [
                Candle(first + i * step, price, price, price, price, Decimal(1))
                for i in range(count)
            ]
            insert_candles(conn, EXCHANGE, pair, timeframe, candles)


def seed_all(now: datetime) -> None:
    for timeframe, step in TIMEFRAMES.items():
        last = floor_time(now, timeframe) - step
        seed(timeframe, last - 4 * step, last)


# Candles ------------------------------------------------------------------------------------------


def test_an_empty_database_gets_a_month_and_nothing_twice() -> None:
    exchange = Exchange(MIDNIGHT + timedelta(seconds=3))
    candles = service(exchange)
    assert candles.round() == []
    for timeframe, step in TIMEFRAMES.items():
        have = stored(timeframe)
        assert have[-1] == MIDNIGHT - step  # closed at midnight; the one that forms is not stored
        assert len(have) == BACKFILL // step + 1
        assert have[0] == have[-1] - BACKFILL
    asked = len(exchange.asked)
    assert candles.round() == []  # nothing new closed: nothing is read
    assert len(exchange.asked) == asked


def test_each_candle_arrives_after_it_closes_over_midnight_and_month_end() -> None:
    before = MIDNIGHT - 2 * MINUTE
    seed_all(before)
    exchange = Exchange(before)
    candles = service(exchange)
    assert candles.round() == []
    exchange.asked.clear()
    exchange.now = MIDNIGHT - timedelta(milliseconds=1)
    assert candles.round() == []
    assert {timeframe for _, timeframe, _, _ in exchange.asked} == {"1m"}
    exchange.now = MIDNIGHT
    assert candles.round() == []
    for timeframe, step in TIMEFRAMES.items():
        assert stored(timeframe)[-1] == MIDNIGHT - step
        assert gaps(timeframe) == []


def test_a_kill_in_the_middle_leaves_no_duplicate_and_no_missing_candle() -> None:
    now = MIDNIGHT + timedelta(hours=1)
    seed_all(now - timedelta(days=2))
    exchange = Exchange(now)
    exchange.fail, exchange.fail_at = Killed(), 2  # the second page of 2,880 one-minute candles
    with pytest.raises(Killed):
        service(exchange).round()
    half = len(stored("1m"))
    assert half == 5 + PAGE
    exchange.fail = None
    assert service(exchange).round() == []  # a new process
    for timeframe, step in TIMEFRAMES.items():
        have = stored(timeframe)
        assert have == [have[0] + i * step for i in range(len(have))]
        assert have[-1] == floor_time(now, timeframe) - step
    # The first start saw all it had missed, the second what was left. Both are closed.
    assert [(gap[2], gap[3]) for gap in gaps("1m")] == [(2880, True), (1880, True)]


def test_a_hole_in_the_history_is_filled_on_start_and_a_real_one_stays_recorded() -> None:
    now = MIDNIGHT + timedelta(hours=2)
    seed_all(now)
    seed("5m", MIDNIGHT - timedelta(hours=5), MIDNIGHT - timedelta(hours=4))
    exchange = Exchange(now)
    lost = [MIDNIGHT - timedelta(hours=2), MIDNIGHT - timedelta(hours=2) + 5 * MINUTE]
    exchange.never = {("5m", at) for at in lost}
    first = service(exchange)
    assert first.round() == []
    hole = MIDNIGHT - timedelta(hours=4) + 5 * MINUTE
    assert [(g[0], g[2], g[3]) for g in gaps("5m")] == [(hole, 66, True), (lost[0], 2, False)]
    # The next day the exchange has them after all.
    exchange.never = set()
    exchange.now = now + timedelta(days=1)
    assert first.round() == []
    assert all(gap[3] for gap in gaps("5m"))
    have = stored("5m")
    assert have == [have[0] + i * 5 * MINUTE for i in range(len(have))]


def test_one_series_that_cannot_be_read_does_not_stop_the_others() -> None:
    seed_all(MIDNIGHT)
    exchange = Exchange(MIDNIGHT + MINUTE)
    exchange.fail, exchange.fail_at = UpstreamError("HTTP 500"), 1
    candles = service(exchange)
    assert candles.round() == ["BTC/USDT 1m"]
    status = "SELECT count(*) FROM market_data_status WHERE exchange = 'test'"
    assert rows(status) == [(SERIES - 1,)]
    assert candles.round() == []
    assert rows(status) == [(SERIES,)]


def test_serve_waits_when_told_to_and_survives_every_failure(
    caplog: pytest.LogCaptureFixture,
) -> None:
    seed_all(MIDNIGHT)
    exchange = Exchange(MIDNIGHT)
    candles = service(exchange)
    waits: list[int] = []

    def sleep(seconds: int) -> None:
        waits.append(seconds)
        exchange.fail = None
        exchange.now += MINUTE
        quiet("-infinity")  # as if the time had passed
        if len(waits) == 1:
            exchange.fail = RateLimitedError(300)
        if len(waits) == 2:
            candles.connect = lambda: psycopg.connect(URL + "&host=" if "?" in URL else "host=/no")
        if len(waits) == 3:
            candles.connect = connect

    caplog.set_level("INFO")
    serve(candles, sleep=sleep, now=lambda: MIDNIGHT + timedelta(seconds=4), rounds=4)
    assert waits == [59, 300, 59, 59]
    assert "rate_limited wait_seconds=300" in caplog.text
    assert "round_failed reason=OperationalError" in caplog.text
    assert "/no" not in caplog.text  # the class only: an address never reaches the log
    assert stored("1m")[-1] == MIDNIGHT + 2 * MINUTE
    assert service_module.HEARTBEAT.exists()


# Silence (TD-65) ----------------------------------------------------------------------------------


def test_a_stored_silence_stops_every_request_until_it_ends(
    caplog: pytest.LogCaptureFixture,
) -> None:
    seed_all(MIDNIGHT)
    exchange = Exchange(MIDNIGHT + 5 * MINUTE)
    with connect() as conn:
        silence(conn, 7200)
    waits: list[int] = []
    for _ in range(2):  # each is a new process, as after a restart
        serve(service(exchange), sleep=waits.append, rounds=1)
    assert exchange.requests == 0
    assert waits == [3600, 3600]  # the end may have moved: it is read again after an hour
    assert "quiet wait_seconds=7" in caplog.text
    assert not service_module.HEARTBEAT.exists()
    quiet("-infinity")
    assert service(exchange).round() == []
    have = stored("1m")
    assert have[-1] == MIDNIGHT + 4 * MINUTE
    assert have == [have[0] + i * MINUTE for i in range(len(have))]


def test_a_silence_that_begins_during_a_round_stops_it_and_loses_no_candle() -> None:
    now = MIDNIGHT + timedelta(days=2)
    seed_all(MIDNIGHT)
    exchange = Exchange(now)
    candles = service(exchange)
    candles.pause = lambda: quiet("infinity") if len(exchange.asked) == 1 else None
    quiet("-infinity")
    with pytest.raises(QuietError):
        candles.round()
    assert len(exchange.asked) == 1
    quiet("-infinity")
    candles.pause = lambda: None
    assert candles.round() == []
    for timeframe, step in TIMEFRAMES.items():
        have = stored(timeframe)
        assert have == [have[0] + i * step for i in range(len(have))]
        assert have[-1] == floor_time(now, timeframe) - step
        assert all(gap[3] for gap in gaps(timeframe))


@pytest.mark.parametrize("at", ["time", "candles"])
def test_told_to_slow_down_it_tells_the_practice_feed_and_never_shortens(at: str) -> None:
    seed_all(MIDNIGHT)
    exchange = Exchange(MIDNIGHT + MINUTE)
    limited = RateLimitedError(300)
    if at == "time":
        exchange.server_time = lambda: (_ for _ in ()).throw(limited)  # type: ignore[method-assign]
    else:
        exchange.fail, exchange.fail_at = limited, 2
    with pytest.raises(RateLimitedError):
        service(exchange).round()
    assert len(exchange.asked) == (0 if at == "time" else 2)
    assert 290 < left() <= 300

    async def feed_is_quiet() -> bool:
        engine = create_async_engine(os.environ["DATABASE_URL"])
        try:
            return await Market(engine).quiet()
        finally:
            await engine.dispose()

    assert asyncio.run(feed_is_quiet())
    with connect() as conn:
        silence(conn, 60)
        assert left() > 200
        silence(conn, -60)
        conn.execute("SELECT market_silence(NULL)")
        assert left() > 200
        silence(conn, 2_000_000_000)
    assert 259_100 < left() <= 259_200  # three days at most


def test_an_end_that_cannot_be_read_means_no_request() -> None:
    exchange = Exchange(MIDNIGHT)
    candles = service(exchange)
    candles.connect = lambda: connect("api_app")  # has no right to it
    with pytest.raises(psycopg.errors.InsufficientPrivilege):
        candles.round()
    with connect(None) as conn:
        conn.execute("DELETE FROM market_rounds")
    try:
        with pytest.raises(QuietError):
            service(exchange).round()
    finally:
        with connect(None) as conn:
            conn.execute("INSERT INTO market_rounds DEFAULT VALUES")
    assert exchange.requests == 0


def test_a_silence_that_cannot_be_stored_is_kept_all_the_same(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    def broken(*_: object) -> None:
        raise psycopg.OperationalError("host=secret")

    monkeypatch.setattr(service_module, "silence", broken)
    exchange = Exchange(MIDNIGHT)
    exchange.fail = RateLimitedError(900)
    waits: list[int] = []
    serve(service(exchange), sleep=waits.append, rounds=1)
    assert waits == [900]
    assert "silence_not_stored reason=OperationalError" in caplog.text
    assert "secret" not in caplog.text


# Rights -------------------------------------------------------------------------------------------


def test_the_role_adds_market_data_and_can_do_nothing_else() -> None:
    seed("1m", MIDNIGHT, MIDNIGHT)
    refused = [
        "DELETE FROM candles",
        "UPDATE candles SET close = 1",
        "TRUNCATE public_trades",
        "DELETE FROM market_data_gaps",
        "UPDATE market_data_gaps SET gap_start = now()",
        "SELECT drop_chunks('public_trades', older_than => now())",
        "CREATE TABLE extra (id int)",
        "UPDATE market_rounds SET quiet_until = '-infinity'",
        "UPDATE market_rounds SET claimed_at = now()",
        "SELECT claimed_at FROM market_rounds",
        "SELECT * FROM market_rounds",
        "DELETE FROM market_rounds",
        "INSERT INTO market_rounds DEFAULT VALUES",
        "SELECT * FROM market_books",
    ]
    for sql in refused:
        with connect() as conn, pytest.raises(psycopg.Error):
            conn.execute(sql)
    granted = rows(
        "SELECT DISTINCT table_name::text FROM information_schema.column_privileges"
        " WHERE grantee = 'market_app' AND table_schema = 'public' ORDER BY 1"
    )
    assert [name for (name,) in granted] == [
        "candles",
        "market_data_gaps",
        "market_data_status",
        "market_rounds",
        "orderbook_snapshots",
        "public_trades",
    ]
    assert rows(
        "SELECT column_name::text, privilege_type::text FROM information_schema.column_privileges"
        " WHERE grantee = 'market_app' AND table_name = 'market_rounds'"
    ) == [("quiet_until", "SELECT")]
    assert rows(
        "SELECT rolname::text FROM pg_roles WHERE rolname LIKE '%%\\_app'"
        " AND has_function_privilege(oid, 'market_silence(integer)', 'EXECUTE')"
    ) == [("market_app",)]
    assert len(stored("1m")) == 1


# The recorder -------------------------------------------------------------------------------------


def frames(first_trade: int, at: datetime, update: int) -> list[str]:
    """For every pair: one trade, and one order book change right after the snapshot."""
    ms = int(at.timestamp()) * 1000
    out = []
    for pair in APPROVED_PAIRS:
        symbol = pair.replace("/", "")
        change = {"U": update + 1, "u": update + 1, "b": [["100.0", "1"]], "a": [["101.0", "1"]]}
        trade = {"a": first_trade, "p": "100.5", "q": "1", "T": ms, "m": True}
        out += [
            json.dumps({"data": {"e": "aggTrade", "s": symbol, **trade}}),
            json.dumps({"data": {"e": "depthUpdate", "s": symbol, "E": ms, **change}}),
        ]
    return out


def books(asked: list[str], *answers: Exception | None) -> Callable[[str, str], dict[str, Any]]:
    """The exchange's order book request: each answer in turn, then always a book."""
    turn = iter(answers)

    def fetch(_base: str, symbol: str) -> dict[str, Any]:
        asked.append(symbol)
        if (error := next(turn, None)) is not None:
            raise error
        return {"lastUpdateId": 100, "bids": [], "asks": []}

    return fetch


def record(
    monkeypatch: pytest.MonkeyPatch,
    *connections: list[str],
    fetch: Callable[[str, str], dict[str, Any]] | None = None,
) -> recorder.Totals:
    """Run the recorder against a server that sends each list on its own connection, then cuts."""
    monkeypatch.setenv("DATABASE_URL", URL + "?options=-c%20role%3Dmarket_app")
    monkeypatch.setattr(recorder, "_fetch_snapshot", fetch or books([]))
    monkeypatch.setattr(recorder, "backoff", lambda _attempt: 0.05)
    left = list(connections)

    async def go() -> recorder.Totals:
        totals: recorder.Totals | None = None

        async def send(ws: websockets.ServerConnection) -> None:
            if not left:
                await ws.wait_closed()
                return
            await asyncio.sleep(0.3)  # the order book snapshots are loaded by then
            for frame in left.pop(0):
                await ws.send(frame)
            await asyncio.sleep(0.3)

        async with websockets.serve(send, "127.0.0.1", 0) as server:
            port = next(iter(server.sockets)).getsockname()[1]
            monkeypatch.setattr(recorder, "stream_url", lambda *_: f"ws://127.0.0.1:{port}")
            args = argparse.Namespace(
                duration_hours=(1.5 + len(connections)) / 3600,
                interval=0.2,
                depth=20,
                ws_base="",
                rest_base="",
            )
            totals = await recorder.run(args)
        return totals

    return asyncio.run(go())


def test_what_a_cut_connection_or_a_stop_missed_is_recorded(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    later = MIDNIGHT + timedelta(minutes=1)
    totals = record(monkeypatch, frames(10, MIDNIGHT, 100), frames(15, later, 100))
    assert totals.reconnects == 2  # cut twice; the last connection stays
    assert totals.trades == 6
    for pair in APPROVED_PAIRS:
        assert gaps("trades", pair) == [(MIDNIGHT, later, 4, False)]
        assert gaps("book", pair) == [(MIDNIGHT, later, 299, False)]
    assert recorder.HEARTBEAT.exists()
    # Stopped, and started again an hour later: the database says where the recording ended.
    much_later = MIDNIGHT + timedelta(hours=1)
    record(monkeypatch, frames(16, much_later, 100))
    assert len(gaps("trades")) == 1  # trade 16 follows 15: none was missed
    assert gaps("book")[1][:2] == (later, much_later)
    newest = "SELECT series, newest_at FROM market_data_status WHERE symbol = 'BTC/USDT'"
    assert dict(rows(newest + " AND exchange = 'test'")) == {
        "book": much_later,
        "trades": much_later,
    }


def test_the_recorder_asks_for_no_order_book_during_a_silence_and_keeps_the_trades(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    record(monkeypatch, frames(10, MIDNIGHT, 100))
    with connect() as conn:
        silence(conn, 600)
    asked: list[str] = []
    during = MIDNIGHT + timedelta(minutes=1)
    # Two connections, and each run is a new process.
    first, second = frames(11, during, 100), frames(12, during + timedelta(seconds=1), 100)
    totals = record(monkeypatch, first, second, fetch=books(asked))
    assert asked == []
    assert (totals.trades, totals.snapshots, totals.resyncs) == (6, 0, 0)
    assert "quiet wait_seconds=" in caplog.text
    assert gaps("trades") == []
    # Over: the books are taken up again, and the hole is on record.
    quiet("-infinity")
    after = MIDNIGHT + timedelta(minutes=5)
    record(monkeypatch, frames(13, after, 100), fetch=books(asked))
    assert set(asked) == {pair.replace("/", "") for pair in APPROVED_PAIRS}
    assert gaps("trades") == []
    assert gaps("book")[0][:2] == (MIDNIGHT, after)


def test_the_recorder_takes_the_books_up_again_on_the_same_connection(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(recorder, "SILENCE_CHECK_SECONDS", 0.05)
    with connect() as conn:
        silence(conn, 1)
    asked: list[str] = []
    totals = record(monkeypatch, fetch=books(asked))
    assert len(asked) == len(APPROVED_PAIRS)
    assert (totals.reconnects, totals.resyncs) == (0, 0)


@pytest.mark.parametrize("stored", [True, False])
def test_the_recorder_told_to_slow_down_tells_the_others_and_does_not_reconnect_to_ask(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture, stored: bool
) -> None:
    if not stored:
        monkeypatch.setattr(recorder, "SILENCE_SQL", "SELECT not_there(%s)")
    asked: list[str] = []
    limited = [RateLimitedError(300)] * 3
    totals = record(
        monkeypatch,
        frames(10, MIDNIGHT, 100),
        frames(11, MIDNIGHT + MINUTE, 100),
        fetch=books(asked, *limited),
    )
    assert 1 <= len(asked) <= len(APPROVED_PAIRS)  # those already on their way, none after
    assert (totals.trades, totals.snapshots) == (6, 0)
    assert totals.reconnects == 2  # the server's own cuts
    assert ("silence_not_stored reason=UndefinedFunction" in caplog.text) is not stored
    if stored:
        assert 290 < left() <= 300
        exchange = Exchange(MIDNIGHT)
        with pytest.raises(QuietError):
            service(exchange).round()
        assert exchange.requests == 0


def test_an_answer_on_its_way_when_the_connection_ends_still_counts(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def late(_base: str, _symbol: str) -> dict[str, Any]:
        time.sleep(1)  # the server cuts after 0.6 s
        raise RateLimitedError(300)

    record(monkeypatch, frames(10, MIDNIGHT, 100), fetch=late)
    assert left() > 200


def test_the_recorder_that_cannot_read_the_silence_asks_for_nothing(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    asked: list[str] = []
    monkeypatch.setattr(recorder, "SILENCE_LEFT_SQL", "SELECT quiet_until FROM not_there")
    totals = record(monkeypatch, frames(10, MIDNIGHT, 100), fetch=books(asked))
    assert (asked, totals.trades) == ([], 3)
    assert "silence_not_read reason=UndefinedTable" in caplog.text
    monkeypatch.setattr(recorder, "SILENCE_LEFT_SQL", "SELECT 1 WHERE false")  # the row is gone
    record(monkeypatch, frames(11, MIDNIGHT, 100), fetch=books(asked))
    assert asked == []


# The report and the retention rule ----------------------------------------------------------------


def test_the_report_names_what_is_missing() -> None:
    now = datetime.now(UTC)
    since = now - timedelta(hours=1)
    for timeframe in TIMEFRAMES:
        last = floor_time(now, timeframe) - TIMEFRAMES[timeframe]
        seed(timeframe, min(floor_time(since, timeframe), last), last)
    assert service(Exchange(now)).round() == []
    with connect(None) as conn:
        lines, complete = check.report(conn, since, now, EXCHANGE)
        assert not complete  # nobody records order books
        assert "NOT RECORDING" in "\n".join(lines)
        assert "NOT COMPLETE" not in "\n".join(lines)
        for pair in APPROVED_PAIRS:
            conn.execute(recorder._SNAPSHOT_SQL, (EXCHANGE, pair, now, 1, 20, "[]", "[]"))
            conn.execute(recorder._TRADE_SQL, (EXCHANGE, pair, "1", now, 1, 1, "buy"))
        lines, complete = check.report(conn, since, now, EXCHANGE)
        assert complete, lines
        conn.execute(
            "DELETE FROM candles WHERE exchange = 'test' AND symbol = 'ETH/USDT'"
            " AND timeframe = '1m' AND open_time = %s",
            (floor_time(now, "1m") - 10 * MINUTE,),
        )
        lines, complete = check.report(conn, since, now, EXCHANGE)
        assert not complete
        bad = [line for line in lines if "NOT COMPLETE" in line]
        assert len(bad) == 1 and bad[0].startswith("| ETH/USDT | 1m")
        conn.rollback()


def test_only_a_hole_inside_the_checked_time_fails_the_report() -> None:
    now = MIDNIGHT + timedelta(hours=6)
    since = MIDNIGHT + timedelta(hours=2)
    for timeframe in TIMEFRAMES:
        seed(timeframe, MIDNIGHT - timedelta(days=2), MIDNIGHT - timedelta(days=2))
    exchange = Exchange(now)
    old, inside = MIDNIGHT - timedelta(days=1), since + timedelta(hours=1)
    exchange.never = {("5m", old)}
    assert service(exchange).round() == []
    with connect(None) as conn:
        for pair in APPROVED_PAIRS:
            conn.execute(recorder._SNAPSHOT_SQL, (EXCHANGE, pair, now, 1, 20, "[]", "[]"))
            conn.execute(recorder._TRADE_SQL, (EXCHANGE, pair, "1", now, 1, 1, "buy"))
        conn.commit()
        lines, complete = check.report(conn, since, now, EXCHANGE)
        assert complete, lines
        assert sum("open, older than this check" in line for line in lines) == len(APPROVED_PAIRS)
        conn.execute("DELETE FROM candles WHERE exchange = 'test' AND open_time = %s", (inside,))
        conn.commit()
        exchange.never.add(("5m", inside))  # the exchange does not have this one either
        service(exchange).round()
        lines, complete = check.report(conn, since, now, EXCHANGE)
        assert not complete
        assert sum(line.endswith("| OPEN |") for line in lines) == len(APPROVED_PAIRS)
        assert sum("NOT COMPLETE" in line for line in lines) == len(APPROVED_PAIRS)


def test_retention_deletes_only_what_an_approved_rule_allows(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("DATABASE_URL", URL)
    with connect() as conn:
        conn.execute(recorder._TRADE_SQL, (EXCHANGE, "BTC/USDT", "1", MIDNIGHT, 1, 1, "buy"))
    assert retention.main(["--apply"]) == 0
    assert "Retention is off" in capsys.readouterr().out
    with connect(None) as conn:
        ours = [c for c in retention.chunks(conn) if c.end == MIDNIGHT + timedelta(days=1)]
        assert any(chunk.table == "public_trades" and chunk.size > 0 for chunk in ours)
    rule = tmp_path / "rule.toml"
    rule.write_text("[retention]\nmax_gb = 1\nkeep_days = 1\n", encoding="utf-8")
    monkeypatch.setattr(retention, "GB", 0)  # any size is over the limit
    late = datetime(2027, 1, 1, tzinfo=UTC)

    class Clock(datetime):
        @classmethod
        def now(cls, tz: Any = None) -> datetime:  # type: ignore[override]
            return late

    monkeypatch.setattr(retention, "datetime", Clock)
    count = "SELECT count(*) FROM public_trades WHERE exchange = 'test'"
    assert retention.main([], rule) == 0  # only says what it would do
    assert "Would delete" in capsys.readouterr().out
    assert rows(count) == [(1,)]
    assert retention.main(["--apply"], rule) == 0
    assert rows(count) == [(0,)]
