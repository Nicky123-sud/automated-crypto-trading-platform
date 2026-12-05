"""Download public Binance spot candles into the candles hypertable (S1-08).

Usage:
  DATABASE_URL=postgresql://... python -m engine.downloader \
      --pairs BTC/USDT ETH/USDT BNB/USDT --timeframes 1m 5m 1h 1d --start 2023-12 --end 2026-11 \
      --report reports/candles.md

Months are inclusive. Each archive is checksum-verified. Prints and writes a report with rows
inserted, rows stored and gaps per pair and timeframe. A rerun inserts zero rows.
"""

from __future__ import annotations

import argparse
import os
import sys
from datetime import UTC, datetime
from pathlib import Path

import psycopg

from engine.downloader.binance_vision import archive_url, fetch, parse_klines_zip, verify_checksum
from engine.downloader.store import TIMEFRAMES, find_gaps, insert_candles

EXCHANGE = "binance"
APPROVED_PAIRS = ("BTC/USDT", "ETH/USDT", "BNB/USDT")  # A13, A30 (ADR-013)


def _months(start: str, end: str) -> list[tuple[int, int]]:
    y, m = (int(x) for x in start.split("-"))
    ey, em = (int(x) for x in end.split("-"))
    months: list[tuple[int, int]] = []
    while (y, m) <= (ey, em):
        months.append((y, m))
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)
    return months


def _dsn() -> str:
    url = os.environ.get("DATABASE_URL", "")
    if not url:
        raise SystemExit("DATABASE_URL is not set")
    return url.replace("postgresql+psycopg://", "postgresql://", 1)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m engine.downloader")
    parser.add_argument("--pairs", nargs="+", default=list(APPROVED_PAIRS))
    parser.add_argument("--timeframes", nargs="+", default=list(TIMEFRAMES))
    parser.add_argument("--start", required=True, help="first month, YYYY-MM")
    parser.add_argument("--end", required=True, help="last month, YYYY-MM")
    parser.add_argument("--report", type=Path)
    args = parser.parse_args(argv)
    if not set(args.pairs) <= set(APPROVED_PAIRS):
        parser.error(f"pairs must be within {APPROVED_PAIRS} (decisions A13, A30)")
    if not set(args.timeframes) <= set(TIMEFRAMES):
        parser.error(f"timeframes must be within {list(TIMEFRAMES)}")

    months = _months(args.start, args.end)
    first = datetime(months[0][0], months[0][1], 1, tzinfo=UTC)
    ly, lm = months[-1]
    after_last = datetime(ly + (lm == 12), 1 if lm == 12 else lm + 1, 1, tzinfo=UTC)

    lines = [
        f"# Candle download report ({datetime.now(tz=UTC):%Y-%m-%d %H:%M} UTC)",
        "",
        f"Source: data.binance.vision monthly archives, {args.start} to {args.end},"
        " checksum-verified.",
        "",
        "| Pair | Timeframe | Archives | Missing archives | Rows inserted | Rows stored"
        " | Gaps | Missing candles |",
        "|---|---|---|---|---|---|---|---|",
    ]
    gap_lines: list[str] = []
    total_inserted = 0
    with psycopg.connect(_dsn()) as conn:
        for pair in args.pairs:
            for tf in args.timeframes:
                inserted = archives = absent = 0
                for year, month in months:
                    url = archive_url(pair, tf, year, month)
                    data = fetch(url)
                    if data is None:
                        absent += 1
                        continue
                    checksum = fetch(url + ".CHECKSUM")
                    if checksum is None:
                        raise SystemExit(f"no checksum published for {url}")
                    verify_checksum(data, checksum, url.rsplit("/", 1)[1])
                    inserted += insert_candles(conn, EXCHANGE, pair, tf, parse_klines_zip(data))
                    archives += 1
                with conn.cursor() as cur:
                    cur.execute(
                        "SELECT count(*) FROM candles WHERE exchange = %s AND symbol = %s"
                        " AND timeframe = %s AND open_time >= %s AND open_time < %s",
                        (EXCHANGE, pair, tf, first, after_last),
                    )
                    row = cur.fetchone()
                    stored = int(row[0]) if row else 0
                gaps = find_gaps(conn, EXCHANGE, pair, tf, first, after_last)
                missing = sum(g.missing for g in gaps)
                total_inserted += inserted
                lines.append(
                    f"| {pair} | {tf} | {archives} | {absent} | {inserted} | {stored} |"
                    f" {len(gaps)} | {missing} |"
                )
                gap_lines += [f"- {pair} {tf}: {g.start} to {g.end} ({g.missing})" for g in gaps]
                sys.stdout.write(lines[-1] + "\n")
    lines += [
        "",
        "## Gaps",
        "",
        *(gap_lines or ["None."]),
        "",
        f"Total rows inserted: {total_inserted}",
    ]
    report = "\n".join(lines) + "\n"
    sys.stdout.write(report)
    if args.report:
        args.report.parent.mkdir(parents=True, exist_ok=True)
        args.report.write_text(report, encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
