"""Record what a stored walk-forward says about each pair, for the permission gate (S4-28, #426).

    DATABASE_URL=postgresql+psycopg://...           # reads the run (the research login) \\
    VERDICT_DATABASE_URL=postgresql+psycopg://...   # adds the record (verdict_login) \\
    RESEARCH_STORE=file:///abs/outside/repo \\
    uv run python -m backtest.g2_record --run <run id>

It hands the stored report to the database function ``g2_record_add`` (migration 0051), which
checks that it is the report of that run and reads the verdicts from it itself. So nobody types a
verdict here. A record **permits nothing**: a pass counts only once the owner approves a
configuration that names it, with the security key (ADR-019, A78). A ``fail`` counts at once.

Standard output: each pair with its verdict and the record's id and hash, never an edge, a
parameter or an address (A32). Running it twice for one run changes nothing.

Exit codes: 0 done; 2 refused (settings, no such run); 4 the store or the database failed.
"""

from __future__ import annotations

import argparse
import os
import sys
from collections.abc import Callable, Mapping, Sequence
from typing import Final, TextIO
from uuid import UUID

from sqlalchemy import create_engine, text
from sqlalchemy.exc import SQLAlchemyError

from backtest.store import Store, StoreError, open_store

__all__ = ["main"]

REFUSED, FAILED = 2, 4
_REPORT: Final = text(
    "SELECT artifact_sha256 FROM research_runs WHERE id = :run AND run_kind = 'walk_forward'"
)
_ADD: Final = text(
    "SELECT pair, verdict, record_id, record_hash FROM g2_record_add(:run, :report) ORDER BY pair"
)


def _setting(env: Mapping[str, str], name: str) -> str:
    value = env.get(name, "").strip()
    if not value:
        raise ValueError(f"{name} is not set")
    return value


def _why(exc: Exception) -> str:
    """What may be printed of a failure: the database's own first line, never our values."""
    said = str(getattr(exc, "orig", None) or type(exc).__name__)
    return said.splitlines()[0]


def main(
    argv: Sequence[str] | None = None,
    environ: Mapping[str, str] | None = None,
    store: Callable[[Mapping[str, str]], Store] = open_store,
    out: TextIO | None = None,
) -> int:
    env = os.environ if environ is None else environ
    parser = argparse.ArgumentParser(prog="python -m backtest.g2_record", description="S4-28")
    parser.add_argument("--run", required=True, type=UUID, help="the run id the runner printed")
    run = parser.parse_args(argv).run
    try:
        # hide_parameters: an error must not print the report, which holds tuned values (A32).
        research = create_engine(_setting(env, "DATABASE_URL"), hide_parameters=True)
        verdicts = create_engine(_setting(env, "VERDICT_DATABASE_URL"), hide_parameters=True)
    except (ValueError, SQLAlchemyError) as exc:
        sys.stderr.write(f"REFUSED: {exc if isinstance(exc, ValueError) else 'a bad address'}\n")
        return REFUSED
    try:
        with research.connect() as conn:
            address = conn.execute(_REPORT, {"run": run}).scalar_one_or_none()
        if address is None:
            sys.stderr.write("REFUSED: no walk-forward run has this id\n")
            return REFUSED
        report = store(env).get(address)
        with verdicts.begin() as conn:
            rows = conn.execute(_ADD, {"run": run, "report": report}).all()
    except (SQLAlchemyError, StoreError, OSError) as exc:
        sys.stderr.write(f"FAILED: {_why(exc)}\n")
        return FAILED
    finally:
        research.dispose()
        verdicts.dispose()
    for pair, verdict, record_id, record_hash in rows:
        (out or sys.stdout).write(f"{pair} {verdict} record={record_id} hash={record_hash}\n")
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
