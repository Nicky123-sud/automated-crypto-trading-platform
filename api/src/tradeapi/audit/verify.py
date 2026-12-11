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

S2-06 cannot see one tamper: a superuser who edits a row and then recomputes every later hash and
the head leaves a chain that verifies. S7-04 Part A closes that with anchors kept outside the
database (``tradeapi.audit.anchor`` writes them)::

    uv run python -m tradeapi.audit.verify --anchors <file>

With ``--anchors``, after the walk above, the row at each anchor's ``chain_seq`` must carry the
anchor's hash (``anchor_mismatch`` at the lowest anchor that differs), and the chain must still
reach every anchor (``anchor_beyond_head``, at the first missing ``chain_seq``). Without
``--anchors`` the behaviour and the output are those of S2-06.

Exit 0: intact. Exit 1: broken; prints the first broken ``chain_seq`` and the reason. Exit 2:
cannot connect, not migrated, the role cannot see every row, or the anchor file is unreadable,
empty or malformed (the line number only, never its content). Never prints ``details``.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Final, Literal

from sqlalchemy import Connection, create_engine, text
from sqlalchemy.exc import SQLAlchemyError

__all__ = [
    "GENESIS",
    "Anchor",
    "Broken",
    "Intact",
    "MalformedAnchorError",
    "main",
    "parse_anchors",
    "read_anchors",
    "verify",
]

GENESIS: Final = bytes(32)
Reason = Literal[
    "missing", "reordered", "edited", "head_mismatch", "anchor_mismatch", "anchor_beyond_head"
]
ANCHOR_KEYS: Final = ("utc_date", "chain_seq", "head_hash_hex")
_DATE: Final = re.compile(r"\A[0-9]{4}-[0-9]{2}-[0-9]{2}\Z")
_HEX: Final = re.compile(r"\A[0-9a-f]{64}\Z")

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


class MalformedAnchorError(ValueError):
    """An anchor file that cannot be trusted as a list of anchors (exit 2).

    The message names the line number only, never the line's content.
    """


@dataclass(frozen=True)
class Anchor:
    """The chain head as it was on ``utc_date``: the row at ``chain_seq`` had ``head_hash``."""

    utc_date: str
    chain_seq: int
    head_hash: bytes

    def line(self) -> str:
        """The anchor file line (without the newline), keys in a fixed order."""
        return json.dumps(
            {
                "utc_date": self.utc_date,
                "chain_seq": self.chain_seq,
                "head_hash_hex": self.head_hash.hex(),
            },
            separators=(",", ":"),
        )


def _anchor(number: int, raw: str) -> Anchor:
    problem = MalformedAnchorError(f"anchor file line {number} is malformed")
    try:
        value = json.loads(raw)
    except ValueError:
        raise problem from None
    if not isinstance(value, dict) or tuple(sorted(value)) != tuple(sorted(ANCHOR_KEYS)):
        raise problem
    utc_date, seq, digest = value["utc_date"], value["chain_seq"], value["head_hash_hex"]
    if not isinstance(utc_date, str) or not _DATE.match(utc_date):
        raise problem
    try:
        date.fromisoformat(utc_date)
    except ValueError:
        raise problem from None
    if type(seq) is not int or seq < 0:  # a bool is an int subclass: refused too
        raise problem
    if not isinstance(digest, str) or not _HEX.match(digest):
        raise problem
    return Anchor(utc_date, seq, bytes.fromhex(digest))


def parse_anchors(lines: Iterable[str]) -> list[Anchor]:
    """Every line must be one anchor; an empty list is refused (it would prove nothing)."""
    anchors = [_anchor(number, line) for number, line in enumerate(lines, start=1)]
    if not anchors:
        raise MalformedAnchorError("the anchor file holds no anchor")
    return anchors


def read_anchors(path: Path) -> list[Anchor]:
    """The anchors in ``path`` (UTF-8, one JSON object per line). Raises OSError if unreadable."""
    text_ = path.read_text(encoding="utf-8")
    if text_ and not text_.endswith("\n"):
        raise MalformedAnchorError(f"anchor file line {text_.count(chr(10)) + 1} is incomplete")
    return parse_anchors(text_.split("\n")[:-1] if text_ else [])


def _can_see_every_row(conn: Connection) -> bool:
    row = conn.execute(
        text("SELECT rolsuper OR rolbypassrls FROM pg_roles WHERE rolname = current_user")
    ).scalar_one_or_none()
    return bool(row)


def verify(conn: Connection, anchors: Sequence[Anchor] = ()) -> Intact | Broken:
    """Walk the chain on ``conn`` (which must see every row) and report the first break.

    With ``anchors``, a chain that is intact on its own must also match every anchor.
    """
    if not _can_see_every_row(conn):
        raise NotVerifiableError(
            "the role must bypass row-level security (use the owner connection)"
        )
    wanted = {anchor.chain_seq for anchor in anchors}
    seen: dict[int, bytes] = {0: GENESIS} if 0 in wanted else {}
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
        if seq in wanted:
            seen[seq] = previous
        expected_seq += 1
    head = conn.execute(HEAD).one_or_none()
    last = expected_seq - 1
    if head is None or int(head[0]) != last or bytes(head[1]) != previous:
        return Broken(
            last + 1 if head is not None and int(head[0]) > last else last, "head_mismatch"
        )
    return _anchor_break(anchors, seen, last) or Intact(last)


def _anchor_break(anchors: Sequence[Anchor], seen: dict[int, bytes], last: int) -> Broken | None:
    """The lowest anchor the chain no longer matches or no longer reaches, if any."""
    for anchor in sorted(anchors, key=lambda a: a.chain_seq):
        if anchor.chain_seq > last:
            return Broken(last + 1, "anchor_beyond_head")
        if seen[anchor.chain_seq] != anchor.head_hash:
            return Broken(anchor.chain_seq, "anchor_mismatch")
    return None


def _arguments(argv: list[str] | None) -> argparse.Namespace | None:
    parser = argparse.ArgumentParser(
        prog="python -m tradeapi.audit.verify", description="Verify the audit hash chain."
    )
    parser.add_argument("--anchors", type=Path, help="anchor file written by tradeapi.audit.anchor")
    try:
        return parser.parse_args(argv)
    except SystemExit:  # argparse has written the usage to stderr
        return None


def _load_anchors(path: Path | None) -> list[Anchor] | None:
    """The anchors to check (none without ``--anchors``), or None after writing why not."""
    if path is None:
        return []
    try:
        return read_anchors(path)
    except MalformedAnchorError as exc:
        sys.stderr.write(f"audit verify: {exc}\n")
    except (OSError, UnicodeDecodeError) as exc:
        sys.stderr.write(f"audit verify: cannot read the anchor file ({type(exc).__name__})\n")
    return None


def _run(anchors: list[Anchor]) -> Intact | Broken | None:
    """Verify on a fresh connection; None after writing why it could not."""
    url = os.environ.get("DATABASE_URL")
    if not url:
        sys.stderr.write("audit verify: DATABASE_URL is not set\n")
        return None
    try:
        engine = create_engine(url)
        try:
            with engine.connect() as conn:
                return verify(conn, anchors)
        finally:
            engine.dispose()
    except NotVerifiableError as exc:
        sys.stderr.write(f"audit verify: {exc}\n")
    except SQLAlchemyError as exc:  # never echo the URL or driver detail
        sys.stderr.write(f"audit verify: cannot read the chain ({type(exc).__name__})\n")
    return None


def main(argv: list[str] | None = None) -> int:
    """The command line. The URL comes from the environment only."""
    args = _arguments(argv)
    anchors = None if args is None else _load_anchors(args.anchors)
    result = None if anchors is None else _run(anchors)
    if anchors is None or result is None:
        return 2
    if isinstance(result, Intact):
        matched = f"; {len(anchors)} anchors match" if anchors else ""
        sys.stdout.write(f"audit chain intact: {result.rows} rows{matched}\n")
        return 0
    sys.stdout.write(f"audit chain broken at chain_seq {result.chain_seq}: {result.reason}\n")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
