"""Verify the audit log's hash chain (S2-06, FR-31).

Run as the database owner (a role that bypasses row-level security; never ``api_login``)::

    DATABASE_URL=postgresql+psycopg://<owner>:<pw>@<host>:5432/<db> \\
        uv run python -m tradeapi.audit.verify

For every row in ``chain_seq`` order it fetches the stored columns and ``audit_canonical`` of those
stored values, recomputes ``sha256(prev_hash || canonical)`` in Python and checks:

- ``chain_seq`` runs 1, 2, 3, ... with no gap (``missing``);
- ``prev_hash`` is the previous row's ``hash``, or 32 zero bytes for the first row (``reordered``:
  the row is intact but no longer follows its predecessor);
- the stored ``hash`` equals the recomputed one (``edited``);
- ``audit_chain_head`` names the last row (``head_mismatch``, for example a deleted last row).

Exit 0: intact. Exit 1: broken; prints the first broken ``chain_seq`` and the reason. Exit 2:
cannot connect, not migrated, or the role cannot see every row. Never prints ``details``.
"""

from __future__ import annotations

import hashlib
import os
import sys
from dataclasses import dataclass
from typing import Final, Literal

from sqlalchemy import Connection, create_engine, text
from sqlalchemy.exc import SQLAlchemyError

__all__ = ["GENESIS", "Broken", "Intact", "main", "verify"]

GENESIS: Final = bytes(32)
Reason = Literal["missing", "reordered", "edited", "head_mismatch"]

ROWS: Final = text(
    "SELECT chain_seq, prev_hash, hash,"
    " audit_canonical(chain_seq, id, occurred_at, actor, action, actor_user_id, account_id,"
    " details)"
    " FROM audit_log ORDER BY chain_seq"
)
HEAD: Final = text("SELECT seq, hash FROM audit_chain_head WHERE id = 1")


@dataclass(frozen=True)
class Intact:
    rows: int


@dataclass(frozen=True)
class Broken:
    chain_seq: int
    reason: Reason


class NotVerifiableError(RuntimeError):
    """The chain cannot be checked from this connection (exit 2)."""


def _can_see_every_row(conn: Connection) -> bool:
    row = conn.execute(
        text("SELECT rolsuper OR rolbypassrls FROM pg_roles WHERE rolname = current_user")
    ).scalar_one_or_none()
    return bool(row)


def verify(conn: Connection) -> Intact | Broken:
    """Walk the chain on ``conn`` (which must see every row) and report the first break."""
    if not _can_see_every_row(conn):
        raise NotVerifiableError(
            "the role must bypass row-level security (use the owner connection)"
        )
    expected_seq = 1
    previous = GENESIS
    for seq, prev_hash, stored, canonical in conn.execute(ROWS):
        if seq != expected_seq:
            return Broken(expected_seq, "missing")
        if bytes(prev_hash) != previous:
            return Broken(seq, "reordered")
        recomputed = hashlib.sha256(bytes(prev_hash) + str(canonical).encode("utf-8")).digest()
        if bytes(stored) != recomputed:
            return Broken(seq, "edited")
        previous = bytes(stored)
        expected_seq += 1
    head = conn.execute(HEAD).one_or_none()
    last = expected_seq - 1
    if head is None or int(head[0]) != last or bytes(head[1]) != previous:
        return Broken(
            last + 1 if head is not None and int(head[0]) > last else last, "head_mismatch"
        )
    return Intact(last)


def main(argv: list[str] | None = None) -> int:
    del argv  # no options; the URL comes from the environment only
    url = os.environ.get("DATABASE_URL")
    if not url:
        sys.stderr.write("audit verify: DATABASE_URL is not set\n")
        return 2
    try:
        engine = create_engine(url)
        try:
            with engine.connect() as conn:
                result = verify(conn)
        finally:
            engine.dispose()
    except NotVerifiableError as exc:
        sys.stderr.write(f"audit verify: {exc}\n")
        return 2
    except SQLAlchemyError as exc:  # never echo the URL or driver detail
        sys.stderr.write(f"audit verify: cannot read the chain ({type(exc).__name__})\n")
        return 2
    if isinstance(result, Intact):
        sys.stdout.write(f"audit chain intact: {result.rows} rows\n")
        return 0
    sys.stdout.write(f"audit chain broken at chain_seq {result.chain_seq}: {result.reason}\n")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
