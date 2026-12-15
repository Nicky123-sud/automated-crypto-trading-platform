"""Entries wait for a successful reconciliation (S4-12 Part A; ADR-011 R4, R5c).

The reconciler (``engine.reconcile``) records every run in ``reconciliation_runs``. The risk
service refuses an entry, right after the halt check, unless the account has:

- a successful run (``clean`` or ``explained``) **since its latest start run** (R4a: after every
  start, entries stay blocked until the first reconcile succeeds): else
  ``reconciliation_pending``;
- that success no more than **120 seconds** ago by the database clock (R4: a run that has not
  succeeded for 120 seconds is stale, R5c): else ``reconciliation_stale``;
- a latest run that is not ``unexplained`` (its L2 halt refuses first; this holds even if that
  halt row could not be written): else ``reconciliation_unexplained``.

State that cannot be read is ``None``: the entry is refused with ``reconciliation_unknown``
(fail closed). This adds refusals only; it never approves anything.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Final
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection

__all__ = [
    "PENDING",
    "STALE",
    "STALE_AFTER",
    "UNEXPLAINED",
    "UNKNOWN",
    "Reconciliation",
    "read_reconciliation",
    "refusal",
]

STALE_AFTER: Final = timedelta(seconds=120)  # ADR-011 R4
PENDING: Final = "reconciliation_pending"
STALE: Final = "reconciliation_stale"
UNEXPLAINED: Final = "reconciliation_unexplained"
UNKNOWN: Final = "reconciliation_unknown"


@dataclass(frozen=True)
class Reconciliation:
    """What the service knows about an account's reconciliation, by the database clock."""

    last_success_at: datetime | None  # the latest successful run since the latest start run
    latest_outcome: str | None  # the latest run's outcome (None: no run at all)
    now: datetime


def refusal(state: Reconciliation | None) -> str | None:
    """The refusal reason for an entry, or None when the account is reconciled and fresh."""
    if state is None:
        return UNKNOWN
    if state.latest_outcome == "unexplained":
        return UNEXPLAINED
    if state.last_success_at is None:
        return PENDING
    if state.now - state.last_success_at > STALE_AFTER:
        return STALE
    return None


# #309 review R-2: every subquery names the account, as well as row-level security.
_READ = text(
    "WITH latest_start AS ("
    "  SELECT coalesce(max(id), 0) AS id FROM reconciliation_runs"
    "   WHERE account_id = CAST(:a AS uuid) AND run_trigger = 'start')"
    " SELECT"
    "  (SELECT max(r.finished_at) FROM reconciliation_runs r, latest_start s"
    "    WHERE r.account_id = CAST(:a AS uuid) AND r.outcome IN ('clean', 'explained')"
    "      AND r.id >= s.id) AS last_success_at,"
    "  (SELECT r.outcome FROM reconciliation_runs r WHERE r.account_id = CAST(:a AS uuid)"
    "    ORDER BY r.id DESC LIMIT 1) AS latest_outcome,"
    "  clock_timestamp() AS now"
)


async def read_reconciliation(conn: AsyncConnection, account_id: UUID) -> Reconciliation:
    """The account's reconciliation state (row-level security: this account's runs only)."""
    await conn.execute(
        text("SELECT set_config('app.account_id', :a, true)"), {"a": str(account_id)}
    )
    row = (await conn.execute(_READ, {"a": str(account_id)})).one()
    return Reconciliation(row.last_success_at, row.latest_outcome, row.now)
