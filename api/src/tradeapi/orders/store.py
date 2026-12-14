"""Reads of the account's ``orders`` and ``fills`` (S4-10 tables; ``api_app`` SELECT since 0018).

Every query runs inside ``tradeapi.db.account_tx``: forced row-level security shows the session
account's rows only, and each query also names the account (defence in depth). The queries name
every column they read and never read ``client_order_id``, ``source_id``, ``exchange_order_id`` or
a fill's ``trade_id``, so none of them can reach a response by accident. Paging is keyset, newest
first, with the id breaking ties.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from typing import Final
from uuid import UUID

from sqlalchemy import RowMapping, text
from sqlalchemy.ext.asyncio import AsyncConnection

__all__ = ["FillRow", "OrderRow", "database_now", "list_fills", "list_orders"]

# Fully literal statements (no string building; semgrep avoid-sqlalchemy-text): bound values only.
_ORDERS: Final = text(
    "SELECT o.id, o.venue, o.pair, o.side, o.order_type, o.quantity, o.price, o.state,"
    " o.filled_quantity, o.created_at, o.updated_at"
    " FROM orders o"
    " WHERE o.account_id = :account"
    " AND (CAST(:after_at AS timestamptz) IS NULL"
    " OR (o.created_at, o.id) < (CAST(:after_at AS timestamptz), CAST(:after_id AS uuid)))"
    " ORDER BY o.created_at DESC, o.id DESC LIMIT :limit"
)
_FILLS: Final = text(
    "SELECT f.id, f.order_id, o.venue, f.quantity, f.price, f.fee, f.fee_asset, f.filled_at"
    " FROM fills f JOIN orders o ON o.id = f.order_id AND o.account_id = f.account_id"
    " WHERE f.account_id = :account"
    " AND (CAST(:after_at AS timestamptz) IS NULL"
    " OR (f.filled_at, f.id) < (CAST(:after_at AS timestamptz), CAST(:after_id AS bigint)))"
    " ORDER BY f.filled_at DESC, f.id DESC LIMIT :limit"
)
_NOW: Final = text("SELECT now()")


@dataclass(frozen=True)
class OrderRow:
    id: UUID
    venue: str
    pair: str
    side: str
    order_type: str
    quantity: Decimal
    price: Decimal | None
    state: str
    filled_quantity: Decimal
    created_at: datetime
    updated_at: datetime


@dataclass(frozen=True)
class FillRow:
    id: int
    order_id: UUID
    venue: str
    quantity: Decimal
    price: Decimal
    fee: Decimal
    fee_asset: str
    filled_at: datetime


def _order(mapping: RowMapping) -> OrderRow:
    return OrderRow(**{name: mapping[name] for name in OrderRow.__dataclass_fields__})


def _fill(mapping: RowMapping) -> FillRow:
    return FillRow(**{name: mapping[name] for name in FillRow.__dataclass_fields__})


async def list_orders(
    conn: AsyncConnection,
    account: UUID,
    *,
    limit: int,
    after: tuple[datetime, UUID] | None,
) -> list[OrderRow]:
    """At most ``limit`` orders older than ``after`` (``created_at``, ``id``), newest first."""
    after_at, after_id = (None, None) if after is None else after
    result = await conn.execute(
        _ORDERS,
        {"account": account, "after_at": after_at, "after_id": after_id, "limit": limit},
    )
    return [_order(m) for m in result.mappings()]


async def list_fills(
    conn: AsyncConnection,
    account: UUID,
    *,
    limit: int,
    after: tuple[datetime, int] | None,
) -> list[FillRow]:
    """At most ``limit`` fills older than ``after`` (``filled_at``, ``id``), newest first."""
    after_at, after_id = (None, None) if after is None else after
    result = await conn.execute(
        _FILLS,
        {"account": account, "after_at": after_at, "after_id": after_id, "limit": limit},
    )
    return [_fill(m) for m in result.mappings()]


async def database_now(conn: AsyncConnection) -> datetime:
    """The time the page was read (the transaction's start, the database clock)."""
    value: datetime = (await conn.execute(_NOW)).scalar_one()
    return value
