"""Candle store against a real database: idempotent inserts and the gap report (S1-08)."""

from __future__ import annotations

import os
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest

if not os.environ.get("DATABASE_URL"):
    if os.environ.get("REQUIRE_DB") == "1":
        raise RuntimeError("REQUIRE_DB=1 but DATABASE_URL is not set")
    pytest.skip("DATABASE_URL not set; database tests run in CI", allow_module_level=True)

import psycopg
from engine.downloader.binance_vision import Candle
from engine.downloader.store import TIMEFRAMES, find_gaps, insert_candles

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
