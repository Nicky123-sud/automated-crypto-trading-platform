"""Is the stored market data complete since a given time? (S3-15, #324; reads the database only.)

    DATABASE_URL=... python -m engine.marketdata.check --since 2026-12-27T12:00:00+00:00

Prints a report in Markdown. Exit code 0: every timeframe of every pair has all its closed candles
since then, and order books and trades are being recorded. The holes that were found are listed too.
A hole in the order books or trades cannot be filled, so it does not fail the check, and neither
does a candle hole from before that time: the exchange may never have had those candles.
"""

from __future__ import annotations

import argparse
import os
import sys
from collections.abc import Sequence
from datetime import UTC, datetime, timedelta
from typing import Any, Final

import psycopg

from engine.downloader.store import TIMEFRAMES, find_gaps
from engine.marketdata.klines import floor_time, last_closed
from engine.recorder.session import APPROVED_PAIRS

__all__ = ["SETTLED", "main", "report"]

EXCHANGE: Final = "binance"
SETTLED: Final = timedelta(minutes=2)  # a candle that closed later may still be on its way
SILENT: Final = timedelta(minutes=2)

_COUNT: Final = (
    "SELECT count(*) FROM candles WHERE exchange = %s AND symbol = %s AND timeframe = %s"
    " AND open_time BETWEEN %s AND %s"
)
_ROWS: Final = {
    "book": "SELECT count(*), max(exchange_ts) FROM orderbook_snapshots"
    " WHERE exchange = %s AND symbol = %s AND exchange_ts >= %s",
    "trades": "SELECT count(*), max(exchange_ts) FROM public_trades"
    " WHERE exchange = %s AND symbol = %s AND exchange_ts >= %s",
}
_GAPS: Final = (
    "SELECT symbol, series, gap_start, gap_end, missing, found_at, closed_at"
    " FROM market_data_gaps WHERE exchange = %s AND (found_at >= %s OR (closed_at IS NULL"
    " AND series NOT IN ('book', 'trades'))) ORDER BY found_at, symbol, series"
)


def _utc(at: datetime | None) -> str:
    return "never" if at is None else f"{at.astimezone(UTC):%Y-%m-%d %H:%M:%S}"


def report(
    conn: psycopg.Connection[Any], since: datetime, now: datetime, exchange: str = EXCHANGE
) -> tuple[list[str], bool]:
    """The report's lines, and whether everything is there."""
    complete = True
    lines = [
        f"Checked from {_utc(since)} to {_utc(now)} UTC.",
        "",
        "| Pair | Timeframe | Candles expected | Candles stored | Last complete (UTC) | Result |",
        "|---|---|---|---|---|---|",
    ]
    for pair in APPROVED_PAIRS:
        for timeframe, step in TIMEFRAMES.items():
            first, last = floor_time(since, timeframe), last_closed(now - SETTLED, timeframe)
            expected = max(0, (last - first) // step + 1)
            row = conn.execute(_COUNT, (exchange, pair, timeframe, first, last)).fetchone()
            stored = 0 if row is None else int(row[0])
            seen = conn.execute(
                "SELECT last_success_at FROM market_data_status"
                " WHERE exchange = %s AND symbol = %s AND series = %s",
                (exchange, pair, timeframe),
            ).fetchone()
            good = stored == expected and seen is not None
            if expected and find_gaps(conn, exchange, pair, timeframe, first, last + step):
                good = False
            complete &= good
            lines.append(
                f"| {pair} | {timeframe} | {expected} | {stored} |"
                f" {_utc(seen[0] if seen else None)} | {'complete' if good else 'NOT COMPLETE'} |"
            )
    lines += ["", "| Pair | Recorded | Rows | Newest (UTC) | Result |", "|---|---|---|---|---|"]
    for pair in APPROVED_PAIRS:
        for series, sql in _ROWS.items():
            found = conn.execute(sql, (exchange, pair, since)).fetchone() or (0, None)
            good = found[1] is not None and now - found[1] <= SILENT
            complete &= good
            lines.append(
                f"| {pair} | {series} | {found[0]} | {_utc(found[1])} |"
                f" {'recording' if good else 'NOT RECORDING'} |"
            )
    lines += [
        "",
        "Holes found in this time, and candle holes still open:",
        "",
        "| Pair | Series | From (UTC) | To (UTC) | Missing | Result |",
        "|---|---|---|---|---|---|",
    ]
    for symbol, series, start, end, missing, _found, closed in conn.execute(
        _GAPS, (exchange, since)
    ).fetchall():
        if closed is not None:
            result = f"filled {_utc(closed)}"
        elif series not in TIMEFRAMES:
            result = "cannot be filled"
        elif end >= floor_time(since, series):
            result = "OPEN"  # the first table counts it as well: this is what fails the check
        else:
            result = "open, older than this check"
        lines.append(
            f"| {symbol} | {series} | {_utc(start)} | {_utc(end)} | {missing} | {result} |"
        )
    return lines, complete


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m engine.marketdata.check")
    parser.add_argument("--since", required=True, type=datetime.fromisoformat)
    since = parser.parse_args(argv).since
    if since.tzinfo is None:
        parser.error("--since needs a time zone, for example +00:00")
    dsn = os.environ["DATABASE_URL"].replace("postgresql+psycopg://", "postgresql://", 1)
    with psycopg.connect(dsn) as conn:
        lines, complete = report(conn, since, datetime.now(UTC))
    sys.stdout.write("\n".join(lines) + "\n")
    return 0 if complete else 1


if __name__ == "__main__":
    raise SystemExit(main())
