"""Row counts and coverage for a recorder run (S1-09 evidence). Reads the database only."""

from __future__ import annotations

import os
import sys

import psycopg

_SQL = """
SELECT symbol, count(*), min(exchange_ts), max(exchange_ts), max(gap)
FROM (
    SELECT symbol, exchange_ts,
           exchange_ts - lag(exchange_ts) OVER (PARTITION BY symbol ORDER BY exchange_ts) AS gap
    FROM orderbook_snapshots
) s
GROUP BY symbol ORDER BY symbol
"""
_TRADES = "SELECT symbol, count(*), min(exchange_ts), max(exchange_ts) FROM public_trades"
_TRADES += " GROUP BY symbol ORDER BY symbol"


def main() -> int:
    dsn = os.environ["DATABASE_URL"].replace("postgresql+psycopg://", "postgresql://", 1)
    lines = ["## Rows in the database", "", "| table | pair | rows | first | last | max gap |"]
    lines.append("|---|---|---|---|---|---|")
    with psycopg.connect(dsn) as conn:
        for symbol, n, first, last, gap in conn.execute(_SQL):
            lines.append(f"| orderbook_snapshots | {symbol} | {n} | {first} | {last} | {gap} |")
        for symbol, n, first, last in conn.execute(_TRADES):
            lines.append(f"| public_trades | {symbol} | {n} | {first} | {last} | |")
    sys.stdout.write("\n".join(lines) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
