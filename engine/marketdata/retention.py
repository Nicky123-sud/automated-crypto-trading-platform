"""The retention rule for order books and trades, by disk use (S3-15, #324). Off until approved.

    DATABASE_URL (the database owner) python -m engine.marketdata.retention [--apply]

The two values are in ``config/market_data.toml`` and are the owner's to approve. While either is 0
nothing can be deleted, whatever the command line says. Without ``--apply`` it only says how much
space is used and what would go. It deletes whole UTC days, oldest first, while the two tables
together use more than ``max_gb``, and never a day younger than ``keep_days``. The market-data
services cannot run it: their database role has no right to delete.
"""

from __future__ import annotations

import argparse
import os
import sys
import tomllib
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any, Final

import psycopg

__all__ = ["TABLES", "Chunk", "Rule", "chunks", "main", "read_rule", "to_drop"]

CONFIG: Final = Path(__file__).resolve().parents[2] / "config" / "market_data.toml"
TABLES: Final = ("orderbook_snapshots", "public_trades")
GB: Final = 1 << 30


@dataclass(frozen=True, slots=True)
class Rule:
    max_gb: int
    keep_days: int

    @property
    def on(self) -> bool:
        return self.max_gb > 0 and self.keep_days > 0


@dataclass(frozen=True, slots=True)
class Chunk:
    table: str
    end: datetime
    size: int


def read_rule(text: str) -> Rule:
    """Exactly two whole numbers, or an error: a mistyped rule must not become another rule."""
    table = tomllib.loads(text).get("retention")
    names = {"max_gb", "keep_days"}
    if not isinstance(table, dict) or set(table) != names:
        raise ValueError("[retention] must hold exactly max_gb and keep_days")
    if any(type(value) is not int or value < 0 for value in table.values()):
        raise ValueError("max_gb and keep_days must be whole numbers, 0 or more")
    return Rule(**table)


def to_drop(held: Sequence[Chunk], rule: Rule, now: datetime) -> list[Chunk]:
    """The days to delete, oldest first. Both tables lose the same days."""
    if not rule.on:
        return []
    used = sum(chunk.size for chunk in held)
    youngest = now - timedelta(days=rule.keep_days)
    dropped: list[Chunk] = []
    for end in sorted({chunk.end for chunk in held}):
        if used <= rule.max_gb * GB or end > youngest:
            break
        day = [chunk for chunk in held if chunk.end == end]
        dropped += day
        used -= sum(chunk.size for chunk in day)
    return dropped


def chunks(conn: psycopg.Connection[Any]) -> list[Chunk]:
    held = []
    for table in TABLES:
        rows = conn.execute(
            "SELECT c.range_end, s.total_bytes FROM timescaledb_information.chunks c"
            " JOIN chunks_detailed_size(%s::regclass) s USING (chunk_schema, chunk_name)"
            " WHERE c.hypertable_schema = 'public' AND c.hypertable_name = %s",
            (table, table),
        ).fetchall()
        held += [Chunk(table, end, size) for end, size in rows]
    return held


def main(argv: Sequence[str] | None = None, config: Path = CONFIG) -> int:
    parser = argparse.ArgumentParser(prog="python -m engine.marketdata.retention")
    parser.add_argument("--apply", action="store_true", help="delete what the approved rule allows")
    apply = parser.parse_args(argv).apply
    rule = read_rule(config.read_text(encoding="utf-8"))
    dsn = os.environ["DATABASE_URL"].replace("postgresql+psycopg://", "postgresql://", 1)
    lines = []
    with psycopg.connect(dsn) as conn:
        held = chunks(conn)
        for table in TABLES:
            sizes = [chunk.size for chunk in held if chunk.table == table]
            lines.append(f"{table}: {len(sizes)} days, {sum(sizes) // (1 << 20)} MB")
        gone = to_drop(held, rule, datetime.now(UTC))
        for chunk in gone if apply else []:
            conn.execute(
                "SELECT drop_chunks(%s::regclass, older_than => %s::timestamptz)",
                (chunk.table, chunk.end),
            )
    if not rule.on:
        lines.append("Retention is off: nothing is deleted.")
    else:
        verb = "Deleted" if apply else "Would delete"
        lines.append(
            f"{verb} {len(gone)} table days ({sum(c.size for c in gone) // (1 << 20)} MB)."
        )
    sys.stdout.write("\n".join(lines) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
