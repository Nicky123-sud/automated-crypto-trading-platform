"""Follow our orders to the exchange's view, never placing one (S4-10, moved out for S4-12).

Moved unchanged from ``engine.execution.lifecycle`` so the reconciler (S4-12) can bring our rows
to the exchange's view without importing the one module that places orders (A0, ADR-014: only
tests import ``lifecycle``). ``lifecycle`` re-exports every name here.

- :func:`account_lock`: the account's order-lifecycle advisory lock (R5, #219); ``submit`` and
  every reconciliation hold it, so they never race.
- :func:`sync`: applies one exchange view of an order and its trades (a fill recorded twice is a
  no-op).
- :func:`reconcile`: looks up every live order and applies what the exchange shows. **It never
  places an order**: a ``new`` order confirmed absent is expired, never re-sent (R1, #219), once
  it is too old for a send still to arrive (TD-50); until then it counts as unknown.
"""

from __future__ import annotations

import hashlib
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import timedelta
from typing import Final
from uuid import UUID

from sqlalchemy import Connection, text
from sqlalchemy.exc import DBAPIError

from engine.execution import store
from engine.execution.client import (
    TAKEN_BY_MS,
    ExchangeOrder,
    OutcomeUnknownError,
    TestnetClient,
)
from engine.execution.states import State

__all__ = ["LOCK_NAMESPACE", "Reconciled", "account_lock", "lock_key", "reconcile", "sync"]

UNPLACED_AFTER: Final = timedelta(milliseconds=TAKEN_BY_MS)
LOCK_NAMESPACE: Final = 5410  # first key of the two-key advisory lock: the S4-10 lifecycle


def lock_key(account: str) -> int:
    """The second advisory-lock key for ``account``: 32 signed bits of its SHA-256.

    Two accounts that share a key only wait for each other; they never share data.
    """
    return int.from_bytes(hashlib.sha256(account.encode()).digest()[:4], "big", signed=True)


@contextmanager
def account_lock(
    conn: Connection, account: str, commit: Callable[[], None] | None = None
) -> Iterator[None]:
    """Hold the account's order-lifecycle lock (R5) for the body; wait while another session has it.

    The lock is session-level, so it outlives the commits inside the body. On the way out it is
    released and the short transaction that released it is committed. If the session's
    transaction has failed, the release cannot run: the connection is then invalidated, which
    closes the session and so releases the lock, and the original error goes on.
    """
    params = {"ns": LOCK_NAMESPACE, "key": lock_key(account)}
    conn.execute(text("SELECT pg_advisory_lock(:ns, :key)"), params)
    try:
        yield
    finally:
        try:
            conn.execute(text("SELECT pg_advisory_unlock(:ns, :key)"), params)
            (commit or conn.commit)()
        except DBAPIError:
            conn.invalidate()


def sync(  # noqa: PLR0913, PLR0917 - the session, the client, the order and the exchange's view
    conn: Connection,
    account: str,
    client: TestnetClient,
    order_id: UUID,
    current: State,
    seen: ExchangeOrder,
) -> None:
    """Bring the stored order to the exchange's view: its id, its fills, then its final state."""
    if seen.state == State.REJECTED:
        store.transition(
            conn,
            account,
            order_id,
            State.REJECTED,
            exchange_order_id=seen.exchange_order_id,
            reason="exchange: rejected",
        )
        return
    if current == State.NEW:
        store.transition(
            conn,
            account,
            order_id,
            State.SUBMITTED,
            exchange_order_id=seen.exchange_order_id,
            reason="exchange: accepted",
        )
    if seen.filled > 0:
        for fill in client.fills(seen.pair, seen.exchange_order_id):
            store.record_fill(conn, account, order_id, fill)
    if seen.state in (State.CANCELLED, State.EXPIRED):
        store.transition(
            conn,
            account,
            order_id,
            seen.state,
            exchange_order_id=seen.exchange_order_id,
            reason=f"exchange: {seen.status}",
        )


@dataclass
class Reconciled:
    applied: int = 0  # found on the exchange; state and fills applied
    expired_unplaced: int = 0  # still new and confirmed absent: expired, never placed (R1)
    missing: int = 0  # once submitted, now absent: reported, never re-sent
    unknown: int = 0  # no answer, or absent too soon to prove it: left for the next run


def reconcile(
    conn: Connection,
    account: str,
    client: TestnetClient,
    *,
    commit: Callable[[], None] | None = None,
    rollback: Callable[[], None] | None = None,
) -> Reconciled:
    """Look up every live order of the session's account and apply the exchange's view."""
    commit, rollback = commit or conn.commit, rollback or conn.rollback
    result = Reconciled()
    with account_lock(conn, account, commit):  # R5: never while a submit is still sending
        for order in store.live_orders(conn):
            try:
                seen = client.lookup(order.pair, order.client_order_id)
                if seen is None and order.state == State.NEW and order.age < UNPLACED_AFTER:
                    result.unknown += 1  # TD-50: its send may still arrive
                    continue
                if seen is None and order.state == State.NEW:
                    store.transition(
                        conn,
                        account,
                        order.id,
                        State.EXPIRED,
                        reason="not placed before restart; not re-sent",
                    )
                    commit()
                    result.expired_unplaced += 1
                    continue
                if seen is None:
                    result.missing += 1
                    continue
                result.applied += 1
                sync(conn, account, client, order.id, order.state, seen)
                commit()
            except OutcomeUnknownError:
                result.unknown += 1
                rollback()
    return result
