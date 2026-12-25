"""Cancel an account's open entry orders when it is halted at L2 or above (S4-07b, #235; ADR-007).

:func:`cancel_entries_on_halt` runs for **one account** (ADR-011 R1). If that account, or the
platform, is halted at L2 or L3, every live **entry** order of the account (a ``buy``; exits are
sells and are never touched) is cancelled through the S4-10 client's ``cancel``, which looks the
order up first and refuses a protective stop, an order in an order list or an unknown type with
no DELETE sent (A0, A53). Each cancelled order's state is then recorded from the exchange's own
answer (``follow.sync``), so a second pass finds nothing live and sends nothing (idempotent).

A cancel that fails (the exchange refuses, does not answer after the client's retries, or still
shows the order open afterwards, H-1) leaves the halt in force, writes a critical ``risk_events``
row (``halt_cancel_failed``) and is retried by the next pass; the halt never waits for a cancel.
An order that is done on the exchange but whose fills or state could not be recorded now is
``unrecorded``: a warning event (``halt_cancel_unrecorded``), our row left as it was for the next
pass or the reconciler. That includes an order whose recorded fills fall short of the exchange's
``executedQty``, such as ``FILLED`` with an empty trades list (H-5, TD-39): its recording is rolled
back. A number the exchange sends that is not a number makes only that order unreadable (H-4).
A local ``new`` order that the exchange confirms absent never reached it: ``not_sent``, an info
event (``halt_cancel_not_sent``), nothing to cancel and the row unchanged; it is never expired or
re-sent here, the reconciler owns that (R1, H-3). An order the exchange shows open is always a
failure. One order's failure never stops the pass (H-2). Every pass that acts
writes one ``audit_log`` row with the counts and the source label (A40: ``testnet`` here;
``simulated`` for a dry-run account), never an order or key identifier.

It never places or amends an order, and never imports the placing ``lifecycle`` (A0, ADR-014).
Nothing calls it on a schedule yet: the engine's halt watcher (with S4-12 Part B's wiring of
the reconciler) does; the function is complete and tested on its own.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from dataclasses import dataclass
from decimal import Decimal
from typing import Final, Literal
from uuid import UUID

from sqlalchemy import Connection, text
from sqlalchemy.exc import DBAPIError

from engine.execution import follow, store
from engine.execution.client import (
    ExchangeError,
    ExchangeOrder,
    NotOnExchangeError,
    OutcomeUnknownError,
    ProtectiveStopError,
    TestnetClient,
)
from engine.execution.hosts import VENUE
from engine.execution.states import TERMINAL, State

__all__ = ["CANCEL_LEVELS", "Cancelled", "cancel_entries_on_halt", "halted_at_l2"]

CANCEL_LEVELS: Final = frozenset({"L2", "L3"})
Source = Literal["testnet", "simulated"]
# No answer, a refusal, or an answer that cannot be read: this order fails, the pass goes on.
# ArithmeticError (H-4): decimal.InvalidOperation for a number that is not a number.
# AttributeError: an answer of the wrong shape (a list where an object belongs).
_UNREADABLE: Final = (
    OutcomeUnknownError,
    ExchangeError,
    KeyError,
    TypeError,
    ValueError,
    ArithmeticError,
    AttributeError,
    OSError,
)


class FillsMissingError(Exception):
    """H-5: the trades recorded fall short of the exchange's ``executedQty``; rolled back."""


@dataclass
class Cancelled:
    cancelled: int = 0  # entries done on the exchange (cancelled or already done) and recorded
    kept: int = 0  # refused by the client: a protective stop or an order in a list
    failed: int = 0  # not cancelled now; retried by the next pass, halt stays in force
    unrecorded: int = 0  # done on the exchange, but not recorded here yet; retried likewise
    not_sent: int = 0  # still ``new`` here and absent on the exchange: nothing to cancel (H-3)


def halted_at_l2(conn: Connection, account: str) -> bool:
    """True when the account's own row, or the platform's, is halted at L2 or L3.

    B-1 (review of the S4-07b branch): the platform scope is needed only to read the platform
    row. Both settings are made transaction-locally inside a savepoint that is rolled back after
    the read, so the caller's ``app.scope`` and ``app.account_id`` are exactly as they were (the
    platform scope never leaks to a later query, for example on ``audit_log``)."""
    savepoint = conn.begin_nested()
    try:
        conn.execute(
            text(
                "SELECT set_config('app.account_id', :a, true),"
                " set_config('app.scope', 'platform', true)"
            ),
            {"a": account},
        )
        rows = conn.execute(
            text(
                "SELECT halted, level FROM halt_state"
                " WHERE account_id = CAST(:a AS uuid) OR account_id IS NULL"
            ),
            {"a": account},
        ).all()
    finally:
        savepoint.rollback()  # restores both settings (and nothing was written)
    return any(r.halted and r.level in CANCEL_LEVELS for r in rows)


def _this_account(conn: Connection, account: str) -> None:
    """The account for the current transaction only (``set_config(..., true)``); called again
    after each commit, so no account setting outlives the pass."""
    conn.execute(text("SELECT set_config('app.account_id', :a, true)"), {"a": account})


def _live_entries(conn: Connection, account: str) -> list[store.StoredOrder]:
    """B-2: this account's live buy orders, filtered explicitly as well as by row-level
    security (a superuser session, which bypasses RLS, still sees only this account)."""
    rows = conn.execute(
        text(
            "SELECT id, client_order_id, pair, side, order_type, quantity, price, state,"
            " exchange_order_id, filled_quantity FROM orders"
            " WHERE account_id = CAST(:a AS uuid) AND venue = :venue AND side = 'buy'"
            " AND state = ANY(:states) ORDER BY created_at, id"
        ),
        {"a": account, "venue": VENUE, "states": [str(x) for x in store.LIVE_STATES]},
    ).all()
    return [
        store.StoredOrder(
            id=UUID(str(r.id)),
            client_order_id=r.client_order_id,
            pair=r.pair,
            side=r.side,
            order_type=r.order_type,
            quantity=Decimal(r.quantity),
            price=None if r.price is None else Decimal(r.price),
            state=State(r.state),
            exchange_order_id=r.exchange_order_id,
            filled_quantity=Decimal(r.filled_quantity),
        )
        for r in rows
    ]


def _event(
    conn: Connection, account: str, kind: str, severity: str, details: dict[str, object]
) -> None:
    conn.execute(
        text(
            "INSERT INTO risk_events (account_id, event_type, severity, details)"
            " VALUES (CAST(:a AS uuid), :k, :s, CAST(:d AS jsonb))"
        ),
        {"a": account, "k": kind, "s": severity, "d": json.dumps(details)},
    )


def _record(
    conn: Connection,
    account: str,
    client: TestnetClient,
    order: store.StoredOrder,
    seen: ExchangeOrder,
) -> str | None:
    """Record the exchange's view all or nothing; None, or the error's type if it could not be
    (H-2). The fills recorded must reach the exchange's ``executedQty``, or the whole recording
    is rolled back and the order is retried by the next pass (H-5). A lost database connection
    still raises: the savepoint cannot be rolled back."""
    try:
        with conn.begin_nested():
            follow.sync(conn, account, client, order.id, order.state, seen)
            (filled,) = conn.execute(
                text("SELECT filled_quantity FROM orders WHERE id = CAST(:o AS uuid)"),
                {"o": str(order.id)},
            ).one()
            if Decimal(filled) < seen.filled:
                raise FillsMissingError
    except (*_UNREADABLE, FillsMissingError, DBAPIError) as error:
        return type(error).__name__
    return None


def _never_sent(order: store.StoredOrder, error: BaseException) -> bool:
    """H-3: our row is still ``new`` (never acknowledged) and the exchange answered that no such
    order exists on the first look. Any other state or error is a failure, and so is an order seen
    open that is gone after the cancel attempts."""
    return order.state == State.NEW and isinstance(error, NotOnExchangeError)


def cancel_entries_on_halt(
    conn: Connection,
    account: str,
    client: TestnetClient,
    *,
    source: Source = "testnet",
    commit: Callable[[], None] | None = None,
) -> Cancelled:
    """Cancel the account's live entry orders if it is halted at L2 or above."""
    commit = commit or conn.commit
    result = Cancelled()
    if not halted_at_l2(conn, account):
        return result
    with follow.account_lock(conn, account, commit):  # never while a submit is sending
        _this_account(conn, account)
        for order in _live_entries(conn, account):  # buys only: exits are never cancelled here
            _this_account(conn, account)  # a commit below ended the previous transaction
            try:
                seen = client.cancel(order.pair, order.client_order_id)
            except ProtectiveStopError:
                result.kept += 1
                continue
            except _UNREADABLE as error:
                if _never_sent(order, error):
                    result.not_sent += 1
                    noted: dict[str, object] = {"pair": order.pair, "source": source}
                    _event(conn, account, "halt_cancel_not_sent", "info", noted)
                    commit()
                    continue
                failure: str | None = type(error).__name__
                unrecorded = None
            else:
                # H-1: no DELETE was answered and the lookup shows it still open: not cancelled.
                failure = None if seen.state in TERMINAL else "OrderStillOpen"
                unrecorded = _record(conn, account, client, order, seen)
            details: dict[str, object] = {"pair": order.pair, "source": source}
            if failure is not None:
                result.failed += 1
                failed = {**details, "error_type": failure}
                _event(conn, account, "halt_cancel_failed", "critical", failed)
            elif unrecorded is None:
                result.cancelled += 1
            else:
                result.unrecorded += 1
            if unrecorded is not None:
                lagging = {**details, "error_type": unrecorded}
                _event(conn, account, "halt_cancel_unrecorded", "warning", lagging)
            commit()
        if result != Cancelled():
            _this_account(conn, account)
            conn.execute(
                text(
                    "INSERT INTO audit_log (account_id, actor, action, details)"
                    " VALUES (CAST(:a AS uuid), 'engine', 'halt.cancel_entries', CAST(:d AS jsonb))"
                ),
                {
                    "a": account,
                    "d": json.dumps(
                        {
                            "cancelled": result.cancelled,
                            "kept": result.kept,
                            "failed": result.failed,
                            "unrecorded": result.unrecorded,
                            "not_sent": result.not_sent,
                            "source": source,
                        }
                    ),
                },
            )
            commit()
    return result
