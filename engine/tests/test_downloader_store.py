"""The candle store through a fake connection (TD-01, S1-08).

The same functions run against the real database in ``db/tests/test_candle_store.py``
(idempotent upsert, gap report, NUMERIC round-trip); here every branch runs without one.
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Any

import pytest

from engine.downloader.binance_vision import Candle
from engine.downloader.store import TIMEFRAMES, Gap, find_gaps, insert_candles

T0 = datetime(2026, 1, 1, tzinfo=UTC)


class FakeCopy:
    def __init__(self) -> None:
        self.rows: list[tuple[object, ...]] = []

    def write_row(self, row: tuple[object, ...]) -> None:
        self.rows.append(row)


class FakeCursor:
    def __init__(self, conn: FakeConnection) -> None:
        self.conn = conn
        self.rowcount = -1

    def __enter__(self) -> FakeCursor:
        return self

    def __exit__(self, *args: object) -> None:
        return None

    def execute(self, sql: str, params: Any = None) -> None:
        self.conn.executed.append((sql, params))
        if sql.startswith("INSERT INTO candles"):
            new = [r for r in self.conn.copy.rows if r[3] not in self.conn.stored]
            self.conn.stored.update(r[3] for r in new)
            self.rowcount = len(new)

    @contextmanager
    def copy(self, sql: str) -> Iterator[FakeCopy]:
        self.conn.copy_sql = sql
        self.conn.copy = FakeCopy()
        yield self.conn.copy

    def fetchall(self) -> list[tuple[object, ...]]:
        return list(self.conn.gap_rows)


class FakeConnection:
    def __init__(self) -> None:
        self.executed: list[tuple[str, Any]] = []
        self.stored: set[object] = set()
        self.copy = FakeCopy()
        self.copy_sql = ""
        self.commits = 0
        self.gap_rows: list[tuple[object, ...]] = []

    def cursor(self) -> FakeCursor:
        return FakeCursor(self)

    def commit(self) -> None:
        self.commits += 1


def candle(i: int) -> Candle:
    price = Decimal("42283.58") + i
    return Candle(
        T0 + i * timedelta(minutes=1), price, price + 1, price - 1, price, Decimal("1271.68108")
    )


def test_insert_stages_with_copy_and_upserts_once() -> None:
    conn = FakeConnection()
    rows = [candle(i) for i in range(3)]
    assert insert_candles(conn, "binance", "BTC/USDT", "1m", rows) == 3  # type: ignore[arg-type]
    assert insert_candles(conn, "binance", "BTC/USDT", "1m", rows) == 0  # type: ignore[arg-type]
    assert conn.commits == 2
    assert "ON CONFLICT DO NOTHING" in conn.executed[-1][0]
    assert conn.copy_sql.startswith("COPY candle_stage")


def test_prices_reach_the_copy_as_decimal_never_float() -> None:
    conn = FakeConnection()
    insert_candles(conn, "binance", "BNB/USDT", "1h", [candle(0)])  # type: ignore[arg-type]
    (row,) = conn.copy.rows
    assert row[:3] == ("binance", "BNB/USDT", "1h")
    assert all(isinstance(v, Decimal) for v in row[4:])
    assert row[4] == Decimal("42283.58") and row[8] == Decimal("1271.68108")


def test_an_unknown_timeframe_is_refused_before_any_sql() -> None:
    conn = FakeConnection()
    with pytest.raises(ValueError, match="unsupported timeframe 2m"):
        insert_candles(conn, "binance", "BTC/USDT", "2m", [candle(0)])  # type: ignore[arg-type]
    assert conn.executed == []


@pytest.mark.parametrize("timeframe", sorted(TIMEFRAMES))
def test_gaps_use_the_timeframes_step(timeframe: str) -> None:
    conn = FakeConnection()
    conn.gap_rows = [(T0, T0 + TIMEFRAMES[timeframe], 2)]
    gaps = find_gaps(conn, "binance", "ETH/USDT", timeframe, T0, T0 + 10 * TIMEFRAMES[timeframe])  # type: ignore[arg-type]
    assert gaps == [Gap(T0, T0 + TIMEFRAMES[timeframe], 2)]
    sql, params = conn.executed[-1]
    assert "generate_series" in sql
    assert params["step"] == TIMEFRAMES[timeframe] and params["pair"] == "ETH/USDT"


def test_no_gaps_is_an_empty_list() -> None:
    conn = FakeConnection()
    assert find_gaps(conn, "binance", "BTC/USDT", "1d", T0, T0 + timedelta(days=3)) == []  # type: ignore[arg-type]
