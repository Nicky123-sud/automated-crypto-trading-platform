"""Idempotent candle storage and gap report (S1-08)."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta

import psycopg

from engine.downloader.binance_vision import Candle

__all__ = ["TIMEFRAMES", "Gap", "find_gaps", "insert_candles"]

TIMEFRAMES: dict[str, timedelta] = {
    "1m": timedelta(minutes=1),
    "5m": timedelta(minutes=5),
    "15m": timedelta(minutes=15),
    "1h": timedelta(hours=1),
    "4h": timedelta(hours=4),
    "1d": timedelta(days=1),
}


@dataclass(frozen=True, slots=True)
class Gap:
    start: datetime
    end: datetime
    missing: int


def insert_candles(
    conn: psycopg.Connection[tuple[object, ...]],
    exchange: str,
    pair: str,
    timeframe: str,
    candles: Sequence[Candle],
) -> int:
    """Insert candles, skipping ones already stored. Returns the number of new rows."""
    if timeframe not in TIMEFRAMES:
        raise ValueError(f"unsupported timeframe {timeframe}")
    with conn.cursor() as cur:
        cur.execute(
            "CREATE TEMP TABLE IF NOT EXISTS candle_stage "
            "(LIKE candles INCLUDING DEFAULTS) ON COMMIT DELETE ROWS"
        )
        with cur.copy(
            "COPY candle_stage"
            " (exchange, symbol, timeframe, open_time, open, high, low, close, volume) FROM STDIN"
        ) as copy:
            for c in candles:
                copy.write_row(
                    (
                        exchange,
                        pair,
                        timeframe,
                        c.open_time,
                        c.open,
                        c.high,
                        c.low,
                        c.close,
                        c.volume,
                    )
                )
        cur.execute(
            "INSERT INTO candles"
            " (exchange, symbol, timeframe, open_time, open, high, low, close, volume)"
            " SELECT exchange, symbol, timeframe, open_time, open, high, low, close, volume"
            " FROM candle_stage ON CONFLICT DO NOTHING"
        )
        inserted = cur.rowcount
    conn.commit()
    return inserted


def find_gaps(  # noqa: PLR0913, PLR0917 - each argument identifies the series being checked
    conn: psycopg.Connection[tuple[object, ...]],
    exchange: str,
    pair: str,
    timeframe: str,
    start: datetime,
    end: datetime,
) -> list[Gap]:
    """Missing candles in [start, end), grouped into contiguous ranges."""
    step = TIMEFRAMES[timeframe]
    sql = """
        WITH expected AS (
            SELECT generate_series(%(start)s::timestamptz, %(end)s::timestamptz - %(step)s,
                                   %(step)s) AS t
        ), missing AS (
            SELECT e.t FROM expected e
            LEFT JOIN candles c
              ON c.exchange = %(exchange)s AND c.symbol = %(pair)s
             AND c.timeframe = %(tf)s AND c.open_time = e.t
            WHERE c.open_time IS NULL
        ), grouped AS (
            SELECT t, t - (row_number() OVER (ORDER BY t)) * %(step)s AS grp FROM missing
        )
        SELECT min(t), max(t), count(*) FROM grouped GROUP BY grp ORDER BY 1
    """
    params = {
        "start": start,
        "end": end,
        "step": step,
        "exchange": exchange,
        "pair": pair,
        "tf": timeframe,
    }
    with conn.cursor() as cur:
        cur.execute(sql, params)
        rows = cur.fetchall()
    return [Gap(start=r[0], end=r[1], missing=r[2]) for r in rows]  # type: ignore[arg-type]
