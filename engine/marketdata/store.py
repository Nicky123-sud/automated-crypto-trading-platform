"""Status and gaps of the stored market data (S3-15, #324): the SQL both services share."""

from __future__ import annotations

from collections.abc import Sequence
from datetime import datetime
from typing import Any, Final

import psycopg

from engine.downloader.store import TIMEFRAMES, Gap

__all__ = [
    "GAP_SQL",
    "SILENCE_LEFT_SQL",
    "SILENCE_SQL",
    "STATUS_SQL",
    "bounds",
    "record_gaps",
    "record_success",
    "seconds_of_silence",
    "silence",
]

STATUS_SQL: Final = (
    "INSERT INTO market_data_status (exchange, symbol, series, newest_at)"
    " VALUES (%s, %s, %s, %s) ON CONFLICT (exchange, symbol, series) DO UPDATE"
    " SET newest_at = excluded.newest_at, last_success_at = excluded.last_success_at"
)
# Found again at the same place: it may have shrunk from its end, or been closed too early.
GAP_SQL: Final = (
    "INSERT INTO market_data_gaps (exchange, symbol, series, gap_start, gap_end, missing)"
    " VALUES (%s, %s, %s, %s, %s, %s) ON CONFLICT (exchange, symbol, series, gap_start)"
    " DO UPDATE SET gap_end = excluded.gap_end, missing = excluded.missing, closed_at = NULL"
)
_CLOSE_SQL: Final = (
    "UPDATE market_data_gaps SET closed_at = clock_timestamp()"
    " WHERE exchange = %s AND symbol = %s AND series = %s AND closed_at IS NULL"
    " AND gap_start <> ALL (%s::timestamptz[])"
)

Connection = psycopg.Connection[Any]


def bounds(
    conn: Connection, exchange: str, pair: str, timeframe: str
) -> tuple[datetime, datetime] | None:
    """The oldest and newest stored open time, or None if nothing is stored."""
    if timeframe not in TIMEFRAMES:
        raise ValueError(f"unsupported timeframe {timeframe}")
    row = conn.execute(
        "SELECT min(open_time), max(open_time) FROM candles"
        " WHERE exchange = %s AND symbol = %s AND timeframe = %s",
        (exchange, pair, timeframe),
    ).fetchone()
    return None if row is None or row[0] is None else (row[0], row[1])


# How long the exchange may not be asked, 0 if it may (TD-65). The recorder uses both as well.
SILENCE_LEFT_SQL: Final = (
    "SELECT ceil(extract(epoch FROM least(clock_timestamp() + interval '3 days',"
    " greatest(clock_timestamp(), quiet_until)) - clock_timestamp()))::int FROM market_rounds"
)
SILENCE_SQL: Final = "SELECT market_silence(%s::integer)"


def seconds_of_silence(conn: Connection) -> int | None:
    """How long the exchange may not be asked, 0 if it may. ``None``: the row is not there, so
    nobody can say."""
    row = conn.execute(SILENCE_LEFT_SQL).fetchone()
    return None if row is None else int(row[0])


def silence(conn: Connection, seconds: int) -> None:
    """Nobody on this computer asks the exchange for ``seconds``: the practice feed neither."""
    conn.execute(SILENCE_SQL, (seconds,))
    conn.commit()


def record_success(
    conn: Connection, exchange: str, pair: str, series: str, newest: datetime
) -> None:
    conn.execute(STATUS_SQL, (exchange, pair, series, newest))
    conn.commit()


def record_gaps(
    conn: Connection, exchange: str, pair: str, timeframe: str, gaps: Sequence[Gap]
) -> None:
    """Make the open gaps of one candle series exactly ``gaps``; the others are closed."""
    for gap in gaps:
        conn.execute(GAP_SQL, (exchange, pair, timeframe, gap.start, gap.end, gap.missing))
    conn.execute(_CLOSE_SQL, (exchange, pair, timeframe, [gap.start for gap in gaps]))
    conn.commit()
