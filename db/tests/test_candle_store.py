"""Candle store against a real database: idempotent inserts and the gap report (S1-08)."""

from __future__ import annotations

import os
import random
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Any, Final

import pytest

if not os.environ.get("DATABASE_URL"):
    if os.environ.get("REQUIRE_DB") == "1":
        raise RuntimeError("REQUIRE_DB=1 but DATABASE_URL is not set")
    pytest.skip("DATABASE_URL not set; database tests run in CI", allow_module_level=True)

import psycopg
from engine.downloader.binance_vision import Candle
from engine.downloader.store import GAPS_SQL, TIMEFRAMES, find_gaps, insert_candles

T0 = datetime(2026, 1, 1, tzinfo=UTC)
MINUTE = timedelta(minutes=1)


def candle(i: int) -> Candle:
    price = Decimal("100") + i
    return Candle(T0 + i * MINUTE, price, price + 1, price - 1, price, Decimal("1.5"))


@pytest.fixture
def conn() -> Iterator[psycopg.Connection[tuple[object, ...]]]:
    dsn = os.environ["DATABASE_URL"].replace("postgresql+psycopg://", "postgresql://", 1)
    with psycopg.connect(dsn) as connection:
        connection.execute("DELETE FROM candles WHERE exchange = 'test'")
        connection.commit()
        yield connection
        connection.execute("DELETE FROM candles WHERE exchange = 'test'")
        connection.commit()


def test_insert_is_idempotent(conn: psycopg.Connection[tuple[object, ...]]) -> None:
    rows = [candle(i) for i in range(10)]
    assert insert_candles(conn, "test", "BTC/USDT", "1m", rows) == 10
    assert insert_candles(conn, "test", "BTC/USDT", "1m", rows) == 0
    assert insert_candles(conn, "test", "BTC/USDT", "1m", [*rows, candle(10)]) == 1


def test_gap_report(conn: psycopg.Connection[tuple[object, ...]]) -> None:
    present = [candle(i) for i in range(10) if i not in {3, 4, 7}]
    insert_candles(conn, "test", "ETH/USDT", "1m", present)
    gaps = find_gaps(conn, "test", "ETH/USDT", "1m", T0, T0 + 10 * MINUTE)
    assert [(g.start, g.end, g.missing) for g in gaps] == [
        (T0 + 3 * MINUTE, T0 + 4 * MINUTE, 2),
        (T0 + 7 * MINUTE, T0 + 7 * MINUTE, 1),
    ]
    assert find_gaps(conn, "test", "ETH/USDT", "1m", T0, T0 + 3 * MINUTE) == []


def test_rejects_unknown_timeframe(conn: psycopg.Connection[tuple[object, ...]]) -> None:
    with pytest.raises(ValueError, match="timeframe"):
        insert_candles(conn, "test", "BTC/USDT", "2m", [candle(0)])


def test_numeric_round_trip_never_goes_through_float(
    conn: psycopg.Connection[tuple[object, ...]],
) -> None:
    """TD-01: prices and volumes come back as the exact Decimals stored, never floats."""
    exact = Candle(
        T0,
        Decimal("42283.58000001"),  # open
        Decimal("99999999.12345678"),  # high: the CHECK needs it to be the largest
        Decimal("0.00000001"),  # low
        Decimal("42554.570000000000000001"),  # close: 18 decimal places, NUMERIC(38, 18)
        Decimal("1271.68108000"),  # volume
    )
    assert insert_candles(conn, "test", "BNB/USDT", "1d", [exact]) == 1
    row = conn.execute(
        "SELECT open, high, low, close, volume FROM candles"
        " WHERE exchange = 'test' AND symbol = 'BNB/USDT' AND timeframe = '1d'"
    ).fetchone()
    assert row is not None
    assert all(isinstance(value, Decimal) for value in row)
    assert row == (exact.open, exact.high, exact.low, exact.close, exact.volume)


@pytest.mark.parametrize("timeframe", ["15m", "4h"])
def test_the_research_timeframes_are_stored_once_with_gaps_reported(
    conn: psycopg.Connection[tuple[object, ...]], timeframe: str
) -> None:
    """S3-14: a day of candles from 00:00 UTC, the third one missing, inserted twice."""
    step = TIMEFRAMES[timeframe]
    count = timedelta(days=1) // step
    one = Decimal(1)
    rows = [Candle(T0 + i * step, one, one, one, one, one) for i in range(count) if i != 2]
    assert insert_candles(conn, "test", "BTC/USDT", timeframe, rows) == count - 1
    assert insert_candles(conn, "test", "BTC/USDT", timeframe, rows) == 0
    gaps = find_gaps(conn, "test", "BTC/USDT", timeframe, T0, T0 + timedelta(days=1))
    assert [(g.start, g.missing) for g in gaps] == [(T0 + 2 * step, 1)]


# The gap check on a long history (TD-74) ---------------------------------------------------------

# The check as it was before TD-74: right, and slow. Every expected candle is looked up by itself.
ONE_BY_ONE: Final = """
    WITH expected AS (
        SELECT generate_series(%(start)s::timestamptz, %(end)s::timestamptz - %(step)s, %(step)s) t
    ), missing AS (
        SELECT e.t FROM expected e LEFT JOIN candles c
            ON c.exchange = %(exchange)s AND c.symbol = %(pair)s
           AND c.timeframe = %(tf)s AND c.open_time = e.t
        WHERE c.open_time IS NULL
    ), grouped AS (
        SELECT t, t - (row_number() OVER (ORDER BY t)) * %(step)s AS grp FROM missing
    )
    SELECT min(t), max(t), count(*) FROM grouped GROUP BY grp ORDER BY 1
"""


def series(timeframe: str, start: datetime, end: datetime) -> dict[str, Any]:
    names = {"exchange": "test", "pair": "BTC/USDT", "tf": timeframe}
    return {**names, "start": start, "end": end, "step": TIMEFRAMES[timeframe]}


def fill(conn: psycopg.Connection[tuple[object, ...]], tf: str, times: list[datetime]) -> None:
    one = Decimal(1)
    conn.execute("DELETE FROM candles WHERE exchange = 'test'")
    insert_candles(
        conn, "test", "BTC/USDT", tf, [Candle(t, one, one, one, one, one) for t in times]
    )


@pytest.mark.parametrize("timeframe", sorted(TIMEFRAMES))
def test_the_gaps_are_the_same_as_looking_every_candle_up(
    conn: psycopg.Connection[tuple[object, ...]], timeframe: str
) -> None:
    dice = random.Random(f"TD-74 {timeframe}")  # noqa: S311 - test data, always the same
    step = TIMEFRAMES[timeframe]
    edges = set()
    for _ in range(40):
        kept = dice.choice([0.0, 0.1, 0.5, 0.9, 1.0])
        times = [T0 + i * step for i in range(-3, 40) if dice.random() < kept]
        # Rows off the grid, in a gap and beside a stored candle: they fill nothing.
        times += [
            T0 + dice.randrange(40) * step + dice.choice([1, 7]) * step / 10 for _ in range(3)
        ]
        fill(conn, timeframe, times)
        count = dice.choice([0, 1, 2, 30])
        start = T0 + dice.randrange(5) * step
        end = start + count * step + dice.choice([0 * step, step / 2])
        expected = conn.execute(ONE_BY_ONE, series(timeframe, start, end)).fetchall()
        found = find_gaps(conn, "test", "BTC/USDT", timeframe, start, end)
        assert [(g.start, g.end, g.missing) for g in found] == expected
        for gap in found:
            edges.add((gap.start == start, gap.end + 2 * step > end))
    # Gaps inside, at each edge, and over the whole time were all among them.
    assert edges == {(False, False), (True, False), (False, True), (True, True)}


def test_an_empty_series_is_one_gap_and_no_time_at_all_is_none(
    conn: psycopg.Connection[tuple[object, ...]],
) -> None:
    (gap,) = find_gaps(conn, "test", "BTC/USDT", "1h", T0, T0 + timedelta(days=1))
    assert (gap.start, gap.end, gap.missing) == (T0, T0 + timedelta(hours=23), 24)
    for end in (T0, T0 - timedelta(days=1), T0 + timedelta(minutes=59)):
        assert find_gaps(conn, "test", "BTC/USDT", "1h", T0, end) == []


def test_a_day_is_24_hours_whatever_the_time_zone_of_the_session(
    conn: psycopg.Connection[tuple[object, ...]],
) -> None:
    """The clocks change in Berlin on 29 March 2026."""
    conn.execute("SET TIME ZONE 'Europe/Berlin'")
    march = datetime(2026, 3, 1, tzinfo=UTC)
    day = timedelta(days=1)
    fill(conn, "1d", [march + i * day for i in range(60) if i not in {27, 28, 29}])
    (gap,) = find_gaps(conn, "test", "BTC/USDT", "1d", march, march + 60 * day)
    assert (gap.start, gap.end, gap.missing) == (march + 27 * day, march + 29 * day, 3)


def plan(
    conn: psycopg.Connection[tuple[object, ...]], sql: str, params: dict[str, Any]
) -> list[dict[str, Any]]:
    """Every step of the plan that PostgreSQL chose and ran."""
    row = conn.execute("EXPLAIN (ANALYZE, FORMAT JSON) " + sql, params).fetchone()
    assert row is not None
    todo: list[dict[str, Any]] = [row[0][0]["Plan"]]  # type: ignore[index]
    steps = []
    while todo:
        steps.append(todo.pop())
        todo += steps[-1].get("Plans", [])
    return steps


def test_a_long_history_is_read_once_and_never_candle_by_candle(
    conn: psycopg.Connection[tuple[object, ...]],
) -> None:
    """Five years, some 60 chunks. The plan is checked: a time would depend on the machine."""
    start, end = T0 - timedelta(days=5 * 365), T0
    hour = timedelta(hours=1)
    count = (end - start) // hour
    fill(conn, "1h", [start + i * hour for i in range(count) if i % 9000 != 17])
    conn.execute("SET max_parallel_workers_per_gather = 0")  # a worker counts as a repeat
    for analyzed in (False, True):  # on the owner's computer the table had just been filled
        if analyzed:
            conn.execute("ANALYZE candles")
        steps = plan(conn, GAPS_SQL, series("1h", start, end))
        assert [s for s in steps if "Join" in s["Node Type"] or "Loop" in s["Node Type"]] == []
        chunks = [s["Relation Name"] for s in steps if "chunk" in s.get("Relation Name", "")]
        assert len(chunks) == len(set(chunks)) >= 60
        assert {s["Actual Loops"] for s in steps} == {1}
    old = plan(conn, ONE_BY_ONE, series("1h", start, end))
    assert any("Join" in s["Node Type"] or "Loop" in s["Node Type"] for s in old)
    assert len(find_gaps(conn, "test", "BTC/USDT", "1h", start, end)) == 5
