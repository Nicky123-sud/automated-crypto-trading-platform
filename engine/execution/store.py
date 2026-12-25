"""Orders and fills in the database, through migration 0017's functions only (S4-10).

The connection must act as ``trading_app`` with ``app.account_id`` set to ``account`` (row-level
security); the functions refuse any other account. Quantities and prices are passed and read as
Decimal (NEW-6).
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import timedelta
from decimal import Decimal
from uuid import UUID

from sqlalchemy import Connection, text

from engine.execution.client import ExchangeFill, OrderRequest
from engine.execution.hosts import VENUE
from engine.execution.states import State

__all__ = [
    "LIVE_STATES",
    "StoredOrder",
    "create",
    "live_orders",
    "record_fill",
    "state_of",
    "transition",
]

LIVE_STATES = (State.NEW, State.SUBMITTED, State.PARTIALLY_FILLED)


@dataclass(frozen=True)
class StoredOrder:
    id: UUID
    client_order_id: str
    pair: str
    side: str
    order_type: str
    quantity: Decimal
    price: Decimal | None
    state: State
    exchange_order_id: str | None
    filled_quantity: Decimal
    age: timedelta = timedelta(0)  # since it was recorded; 0 when not read

    def request(self) -> OrderRequest:
        return OrderRequest(
            pair=self.pair,
            side=self.side,  # type: ignore[arg-type]
            order_type=self.order_type,  # type: ignore[arg-type]
            quantity=self.quantity,
            client_order_id=self.client_order_id,
            price=self.price,
        )


def state_of(conn: Connection, client_order_id: str) -> State | None:
    """The state of the session account's order with this client id; ``None`` if not recorded."""
    found = conn.execute(
        text("SELECT state FROM orders WHERE venue = :venue AND client_order_id = :cid"),
        {"venue": VENUE, "cid": client_order_id},
    ).scalar_one_or_none()
    return None if found is None else State(found)


def create(
    conn: Connection, account: str, request: OrderRequest, *, source: str, source_id: str
) -> UUID:
    """Record ``request`` as ``new`` (or return the id already recorded for its client id)."""
    value = conn.execute(
        text(
            "SELECT order_create(CAST(:a AS uuid), :venue, :cid, :source, :source_id, :pair,"
            " :side, :type, CAST(:qty AS numeric), CAST(:price AS numeric))"
        ),
        {
            "a": account,
            "venue": VENUE,
            "cid": request.client_order_id,
            "source": source,
            "source_id": source_id,
            "pair": request.pair,
            "side": request.side,
            "type": request.order_type,
            "qty": format(request.quantity, "f"),
            "price": None if request.price is None else format(request.price, "f"),
        },
    ).scalar_one()
    return UUID(str(value))


def transition(  # noqa: PLR0913 - the order, its target state and what the exchange said
    conn: Connection,
    account: str,
    order_id: UUID,
    to_state: State,
    *,
    exchange_order_id: str | None = None,
    reason: str | None = None,
) -> str:
    """``moved`` or ``unchanged``; the database refuses an illegal move (22023)."""
    return str(
        conn.execute(
            text("SELECT order_transition(CAST(:a AS uuid), CAST(:o AS uuid), :s, :x, :r)"),
            {
                "a": account,
                "o": str(order_id),
                "s": str(to_state),
                "x": exchange_order_id,
                "r": reason,
            },
        ).scalar_one()
    )


def record_fill(conn: Connection, account: str, order_id: UUID, fill: ExchangeFill) -> str:
    """``recorded`` or ``duplicate`` (the same trade id is never counted twice)."""
    return str(
        conn.execute(
            text(
                "SELECT fill_record(CAST(:a AS uuid), CAST(:o AS uuid), :t, CAST(:q AS numeric),"
                " CAST(:p AS numeric), CAST(:f AS numeric), :asset, :at)"
            ),
            {
                "a": account,
                "o": str(order_id),
                "t": fill.trade_id,
                "q": format(fill.quantity, "f"),
                "p": format(fill.price, "f"),
                "f": format(fill.fee, "f"),
                "asset": fill.fee_asset,
                "at": fill.at,
            },
        ).scalar_one()
    )


def live_orders(conn: Connection) -> Sequence[StoredOrder]:
    """The session account's orders that may still change (``new``, ``submitted``, partial)."""
    rows = conn.execute(
        text(
            "SELECT id, client_order_id, pair, side, order_type, quantity, price, state,"
            " exchange_order_id, filled_quantity, clock_timestamp() - created_at AS age FROM orders"
            " WHERE venue = :venue AND state = ANY(:states) ORDER BY created_at, id"
        ),
        {"venue": VENUE, "states": [str(s) for s in LIVE_STATES]},
    ).all()
    return [
        StoredOrder(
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
            age=r.age,
        )
        for r in rows
    ]
