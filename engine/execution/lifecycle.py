"""The order lifecycle: record, place at most once, follow fills, reconcile after a restart (S4-10).

- :func:`submit`: records the order as ``new`` and **commits** before anything is sent, so a
  crash after the send still leaves a row to reconcile. It then places the order through the
  client's lookup-before-send rule and applies what the exchange reports, fills included.
- :func:`sync`: applies one exchange view of an order and its trades. A fill recorded twice is a
  no-op, so it can run on every fill event, every minute and at start.
- :func:`reconcile`: at start, every live order (``new``, ``submitted``, partial) is looked up by
  its client id. Found: its state and fills are applied. Not found and still ``new``: it was
  never placed, and it is **not** placed now (R1, #219). It moves to ``expired`` ("not placed
  before restart; not re-sent") and is counted as ``expired_unplaced``. The caller decides again
  through the risk service, so an old intent can never bypass a halt set during an outage. Not
  found but once submitted: it is reported, never re-sent. **reconcile never places an order.**
- **submit and reconcile never race (R5, #219).** Both hold one session-level advisory lock per
  account (:func:`account_lock`): ``submit`` from before the insert until after its last commit,
  ``reconcile`` for its whole pass. So reconcile can never see a ``new`` row whose send is still
  in progress and expire it; it waits, then finds the order the send placed. The database
  session holds the lock, so a crashed process releases it when its connection closes. Two
  submits for one account also run one after the other.

The connection acts as ``trading_app`` with ``app.account_id`` set **for the session** (not
``SET LOCAL``), because :func:`submit` commits. This module never decides to trade: callers
(the kill-switch ladder, cancels) do, after the risk engine; Freqtrade's own orders are observed
and reconciled, not placed here.
"""

from __future__ import annotations

import hashlib
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from typing import Final
from uuid import UUID

from sqlalchemy import Connection, text
from sqlalchemy.exc import DBAPIError

from engine.execution import store
from engine.execution.client import (
    ExchangeError,
    ExchangeOrder,
    OrderRequest,
    OutcomeUnknownError,
    TestnetClient,
)
from engine.execution.states import State

__all__ = [
    "LOCK_NAMESPACE",
    "Reconciled",
    "account_lock",
    "lock_key",
    "reconcile",
    "submit",
    "sync",
]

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


def submit(  # noqa: PLR0913 - the session, the client, the order and its source
    conn: Connection,
    account: str,
    client: TestnetClient,
    request: OrderRequest,
    *,
    source: str,
    source_id: str,
    commit: Callable[[], None] | None = None,
) -> tuple[UUID, ExchangeOrder]:
    """Record, commit, place at most once, apply. Raises after recording what is known.

    ``commit`` defaults to ``conn.commit``; tests inside a rolled-back transaction pass a no-op.
    """
    commit = commit or conn.commit
    with account_lock(conn, account, commit):  # R5: reconcile waits until the send is settled
        order_id = store.create(conn, account, request, source=source, source_id=source_id)
        commit()  # the row exists before the send: a crash now is reconciled, not lost
        try:
            seen = client.place(request)
        except ExchangeError as refusal:
            store.transition(
                conn, account, order_id, State.REJECTED, reason=f"exchange: code {refusal.code}"
            )
            commit()
            raise
        except OutcomeUnknownError:
            commit()  # still new: reconcile() looks it up later and never sends it twice
            raise
        sync(conn, account, client, order_id, State.NEW, seen)
        commit()
    return order_id, seen


@dataclass
class Reconciled:
    applied: int = 0  # found on the exchange; state and fills applied
    expired_unplaced: int = 0  # still new and confirmed absent: expired, never placed (R1)
    missing: int = 0  # once submitted, now absent: reported, never re-sent
    unknown: int = 0  # the exchange did not answer: left for the next run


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
