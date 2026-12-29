"""Idempotent candle storage and gap report (S1-08)."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Final

import psycopg

from engine.downloader.binance_vision import Candle

__all__ = ["GAPS_SQL", "TIMEFRAMES", "Gap", "find_gaps", "insert_candles"]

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


# Reads the stored candles of one series once and compares neighbours (TD-74). A join with a list of
# every expected candle could look each one up in every chunk of the table: many minutes on years of
# history. The candles just before and just after the checked time are taken as stored, so that a
# gap at either edge, or no candle at all, needs no case of its own.
GAPS_SQL: Final = """
    WITH present AS (
        SELECT open_time AS t FROM candles
        WHERE exchange = %(exchange)s AND symbol = %(pair)s AND timeframe = %(tf)s
          AND open_time >= %(start)s::timestamptz AND open_time < %(end)s::timestamptz
          AND open_time = date_bin(%(step)s, open_time, %(start)s::timestamptz)
        UNION ALL SELECT %(start)s::timestamptz - %(step)s
        UNION ALL SELECT %(end)s::timestamptz
    ), neighbours AS (
        SELECT t, lead(t) OVER (ORDER BY t) AS following FROM present
    )
    SELECT t + %(step)s, following - %(step)s,
           (extract(epoch FROM following - t) / extract(epoch FROM %(step)s))::bigint - 1
    FROM neighbours WHERE following - t > %(step)s ORDER BY t
"""


def find_gaps(  # noqa: PLR0913, PLR0917 - each argument identifies the series being checked
    conn: psycopg.Connection[tuple[object, ...]],
    exchange: str,
    pair: str,
    timeframe: str,
    start: datetime,
    end: datetime,
) -> list[Gap]:
    """Missing candles in [start, end), grouped into contiguous ranges. Candles are expected every
    timeframe from ``start``; a stored row at any other time counts for nothing."""
    step = TIMEFRAMES[timeframe]
    count = (end - start) // step
    if count <= 0:
        return []
    params = {
        "start": start,
        "end": start + count * step,  # a last piece shorter than the timeframe expects no candle
        "step": step,
        "exchange": exchange,
        "pair": pair,
        "tf": timeframe,
    }
    with conn.cursor() as cur:
        cur.execute(GAPS_SQL, params)
        rows = cur.fetchall()
    return [Gap(start=r[0], end=r[1], missing=r[2]) for r in rows]  # type: ignore[arg-type]
