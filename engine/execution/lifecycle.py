"""The order lifecycle: record, place at most once, follow fills, reconcile after a restart (S4-10).

- :func:`submit`: records the order as ``new`` and **commits** before anything is sent, so a
  crash after the send still leaves a row to reconcile. It then places the order through the
  client's lookup-before-send rule and applies what the exchange reports, fills included. **Only
  the call that recorded the order may send it** (TD-50): asked again for the same client id, it
  sends nothing, because the first send may still be on its way or its row may already be final.
- :func:`sync`: applies one exchange view of an order and its trades. A fill recorded twice is a
  no-op, so it can run on every fill event, every minute and at start.
- :func:`reconcile`: at start, every live order (``new``, ``submitted``, partial) is looked up by
  its client id. Found: its state and fills are applied. Not found and still ``new`` after
  ``follow.UNPLACED_AFTER`` (TD-50; until then it is left alone): it was never placed, and it is
  **not** placed now (R1, #219). It moves to ``expired`` ("not placed
  before restart; not re-sent") and is counted as ``expired_unplaced``. The caller decides again
  through the risk service, so an old intent can never bypass a halt set during an outage. Not
  found but once submitted: it is reported, never re-sent. **reconcile never places an order.**
- ``account_lock``, ``sync`` and ``reconcile`` live in :mod:`engine.execution.follow` (moved
  unchanged for S4-12, so the reconciler never imports this placing module) and are re-exported.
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

from collections.abc import Callable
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
from engine.execution.follow import (
    LOCK_NAMESPACE,
    Reconciled,
    account_lock,
    lock_key,
    reconcile,
    sync,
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


def submit(  # noqa: PLR0913 - the session, the client, the order and its source
    conn: Connection,
    account: str,
    client: TestnetClient,
    request: OrderRequest,
    *,
    source: str,
    source_id: str,
    commit: Callable[[], None] | None = None,
) -> tuple[UUID, ExchangeOrder | None]:
    """Record, commit, place at most once, apply. Raises after recording what is known.

    An order recorded by an earlier call is never sent again: still ``new``, its outcome is
    unknown (``OutcomeUnknownError``) and :func:`reconcile` decides; in any other state its id is
    returned with ``None``, and the stored row is what is known.

    ``commit`` defaults to ``conn.commit``; tests inside a rolled-back transaction pass a no-op.
    """
    commit = commit or conn.commit
    with account_lock(conn, account, commit):  # R5: reconcile waits until the send is settled
        commit()  # the wait for the lock must not count in the row's age (its transaction's start)
        known = store.state_of(conn, request.client_order_id)
        order_id = store.create(conn, account, request, source=source, source_id=source_id)
        commit()  # the row exists before the send: a crash now is reconciled, not lost
        if known == State.NEW:
            raise OutcomeUnknownError("already recorded and not settled; not sent again")
        if known is not None:
            return order_id, None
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
