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

The connection acts as ``trading_app`` with ``app.account_id`` set **for the session** (not
``SET LOCAL``), because :func:`submit` commits. This module never decides to trade: callers
(the kill-switch ladder, cancels) do, after the risk engine; Freqtrade's own orders are observed
and reconciled, not placed here.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from uuid import UUID

from sqlalchemy import Connection

from engine.execution import store
from engine.execution.client import (
    ExchangeError,
    ExchangeOrder,
    OrderRequest,
    OutcomeUnknownError,
    TestnetClient,
)
from engine.execution.states import State

__all__ = ["Reconciled", "reconcile", "submit", "sync"]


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
            else:
                result.applied += 1
            sync(conn, account, client, order.id, order.state, seen)
            commit()
        except OutcomeUnknownError:
            result.unknown += 1
            rollback()
    return result
