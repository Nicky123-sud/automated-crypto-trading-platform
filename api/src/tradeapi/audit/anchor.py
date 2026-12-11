"""Anchor the audit chain's head outside the database (S7-04 Part A, FR-31).

Run as the role the verifier documents (one that bypasses row-level security)::

    DATABASE_URL=postgresql+psycopg://<owner>:<pw>@<host>:5432/<db> \\
        uv run python -m tradeapi.audit.anchor --out <file outside the repository>

It appends one JSON line ``{"utc_date", "chain_seq", "head_hash_hex"}`` read from
``audit_chain_head``. ``python -m tradeapi.audit.verify --anchors <file>`` later checks that the row
at each anchored ``chain_seq`` still carries that hash, which detects a superuser who edited a row
and recomputed every later hash and the head (the gap S2-06 cannot see).

Rules:

- The chain is verified first, against the file's existing anchors too, in the same snapshot as the
  head is read: a broken chain is never anchored (exit 1).
- ``--out`` inside a git work tree is refused: anchors stay out of the public repository.
- Lines are only appended, never rewritten; a file whose last line is incomplete is refused.
- Nothing but the three fields is read, printed or stored (never ``details``).

Residual risk (Part A): a local file is not write-once. Part B anchors to an Object Lock bucket.

Exit 0: anchored. Exit 1: the chain is broken (nothing written). Exit 2: no ``DATABASE_URL``,
cannot connect, the role cannot see every row, or the output path or file is refused.
"""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path
from typing import Final

from sqlalchemy import Connection, create_engine, text
from sqlalchemy.exc import SQLAlchemyError

from .verify import (
    Anchor,
    Broken,
    MalformedAnchorError,
    NotVerifiableError,
    read_anchors,
    verify,
)

__all__ = ["OutputRefusedError", "append", "inside_git_work_tree", "main", "take"]

ANCHOR_HEAD: Final = text(
    "SELECT seq, hash, to_char(now() AT TIME ZONE 'UTC', 'YYYY-MM-DD')"
    " FROM audit_chain_head WHERE id = 1"
)


class OutputRefusedError(RuntimeError):
    """The anchor file cannot be written safely (exit 2)."""


def inside_git_work_tree(path: Path) -> bool:
    """True when ``path`` (resolved, links followed) lies inside any git work tree."""
    resolved = path.resolve()
    return any((parent / ".git").exists() for parent in (resolved, *resolved.parents))


def take(conn: Connection, existing: list[Anchor]) -> Anchor | Broken:
    """The current head as an anchor, or the break that stops it from being anchored.

    ``conn`` should run at REPEATABLE READ (``main`` does), so the walk and the head share one
    snapshot.
    """
    result = verify(conn, existing)
    if isinstance(result, Broken):
        return result
    row = conn.execute(ANCHOR_HEAD).one()
    return Anchor(str(row[2]), int(row[0]), bytes(row[1]))


def append(path: Path, anchor: Anchor) -> None:
    """Append ``anchor`` as one line; never truncate or rewrite what is there."""
    if path.exists() and path.stat().st_size > 0:
        with path.open("rb") as existing:
            existing.seek(-1, os.SEEK_END)
            if existing.read(1) != b"\n":
                raise OutputRefusedError("the anchor file's last line is incomplete")
    flags = os.O_WRONLY | os.O_APPEND | os.O_CREAT | getattr(os, "O_BINARY", 0)
    descriptor = os.open(path, flags, 0o600)
    with os.fdopen(descriptor, "ab") as out:
        out.write(anchor.line().encode("utf-8") + b"\n")


def _existing(path: Path) -> list[Anchor]:
    if not path.exists() or (path.is_file() and path.stat().st_size == 0):
        return []  # a new or empty anchor file (anything else is read, or refused below)
    return read_anchors(path)


def _prepare(argv: list[str] | None) -> tuple[Path, list[Anchor]] | None:
    """The output path and its anchors so far, or None after writing why it is refused."""
    parser = argparse.ArgumentParser(
        prog="python -m tradeapi.audit.anchor",
        description="Append the audit chain head to an anchor file outside the repository.",
    )
    parser.add_argument("--out", type=Path, required=True, help="anchor file (appended)")
    try:
        out: Path = parser.parse_args(argv).out
    except SystemExit:  # argparse has written the usage to stderr
        return None
    if inside_git_work_tree(out):
        sys.stderr.write("audit anchor: refused: --out is inside a git work tree\n")
        return None
    try:
        return out, _existing(out)
    except MalformedAnchorError as exc:
        sys.stderr.write(f"audit anchor: refused: {exc}\n")
    except (OSError, UnicodeDecodeError) as exc:
        sys.stderr.write(f"audit anchor: cannot read the anchor file ({type(exc).__name__})\n")
    return None


def _take(existing: list[Anchor]) -> Anchor | Broken | None:
    """Verify and read the head in one snapshot; None after writing why it could not."""
    url = os.environ.get("DATABASE_URL")
    if not url:
        sys.stderr.write("audit anchor: DATABASE_URL is not set\n")
        return None
    try:
        engine = create_engine(url, isolation_level="REPEATABLE READ")
        try:
            with engine.connect() as conn:
                return take(conn, existing)
        finally:
            engine.dispose()
    except NotVerifiableError as exc:
        sys.stderr.write(f"audit anchor: {exc}\n")
    except SQLAlchemyError as exc:  # never echo the URL or driver detail
        sys.stderr.write(f"audit anchor: cannot read the chain ({type(exc).__name__})\n")
    return None


def _write(out: Path, anchor: Anchor) -> bool:
    try:
        append(out, anchor)
    except OutputRefusedError as exc:
        sys.stderr.write(f"audit anchor: refused: {exc}\n")
        return False
    except OSError as exc:
        sys.stderr.write(f"audit anchor: cannot write the anchor file ({type(exc).__name__})\n")
        return False
    return True


def main(argv: list[str] | None = None) -> int:
    prepared = _prepare(argv)
    result = None if prepared is None else _take(prepared[1])
    if prepared is None or result is None:
        return 2
    if isinstance(result, Broken):
        sys.stdout.write(
            f"audit chain broken at chain_seq {result.chain_seq}: {result.reason}; not anchored\n"
        )
        return 1
    if not _write(prepared[0], result):
        return 2
    sys.stdout.write(f"audit chain anchored at chain_seq {result.chain_seq}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
