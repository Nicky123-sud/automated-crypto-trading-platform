"""The account's orders and fills, read only (S4-16 Part A, #234; FR-19, A40, A27).

- ``GET /api/v1/accounts/{account_id}/orders?limit&cursor`` and
  ``GET /api/v1/accounts/{account_id}/fills?limit&cursor`` (``account_viewer``: a viewer or the
  account owner, in the viewer context): newest first, ``limit`` 1 to 100 (default 50), keyset
  paging with an opaque ``cursor``; ``next_cursor`` is null on the last page; ``as_of`` is the
  database time of the read.
- The account comes from the session: any other id, a non-member or an unknown account is 404
  (no existence oracle), as the other account routes answer.
- Every item carries ``source``: ``testnet`` for the Binance Spot testnet venue (the only venue the
  table accepts, A46), ``simulated`` for a practice account's own books (S4-22, ADR-017),
  ``unavailable`` for anything else, never ``live`` (A40). Quantities, prices
  and fees are Decimal strings, never floats.
- **Never** served: the client order id or its prefix, the order's ``source_id``, the exchange
  order id, a fill's trade id, any key, host, signature or exchange account id (the queries do not
  read them). Transitions are not served.
- The database unavailable: 503 ``unavailable``, never an empty list.

Read only: nothing here places, amends or cancels anything.
"""

from __future__ import annotations

import base64
import binascii
from datetime import datetime
from decimal import Decimal
from http import HTTPStatus
from typing import Final, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from sqlalchemy.exc import DBAPIError

from tradeapi.auth.routes import NO_STORE, auth_service, rate_limit
from tradeapi.db import account_tx
from tradeapi.errors import ApiError
from tradeapi.orders import store
from tradeapi.owner.stepup import authz_of
from tradeapi.rbac import Declaration, requires

__all__ = ["DEFAULT_LIMIT", "MAX_LIMIT", "TESTNET_VENUE", "router", "session_account"]

MAX_LIMIT: Final = 100
DEFAULT_LIMIT: Final = 50
MAX_CURSOR: Final = 200
MAX_BIGINT: Final = 2**63 - 1  # fills.id is a bigint (#265 finding L2)
TESTNET_VENUE: Final = "binance-spot-testnet"
PRACTICE_VENUE: Final = "practice"  # never stored: the query names the practice tables' rows
READ = [requires(Declaration.ACCOUNT_VIEWER)]

router = APIRouter(prefix="/api/v1/accounts", tags=["orders"], dependencies=[Depends(rate_limit)])

NOT_FOUND: Final = ApiError(HTTPStatus.NOT_FOUND, "not_found", "Not found")
INVALID_CURSOR: Final = ApiError(
    HTTPStatus.UNPROCESSABLE_ENTITY, "invalid_cursor", "The cursor is not valid"
)
UNAVAILABLE: Final = ApiError(
    HTTPStatus.SERVICE_UNAVAILABLE, "unavailable", "Orders and fills are unavailable"
)

Source = Literal["testnet", "simulated", "unavailable"]


class OrderOut(BaseModel):
    id: UUID
    pair: str
    side: Literal["buy", "sell"]
    type: Literal["limit", "market", "stop"]
    quantity: str
    price: str | None
    state: str
    filled_quantity: str
    created_at: datetime
    updated_at: datetime
    source: Source


class FillOut(BaseModel):
    order_id: UUID
    quantity: str
    price: str
    fee: str
    fee_asset: str
    filled_at: datetime
    source: Source


class OrderPage(BaseModel):
    items: list[OrderOut]
    next_cursor: str | None
    as_of: datetime


class FillPage(BaseModel):
    items: list[FillOut]
    next_cursor: str | None
    as_of: datetime


def source_of(venue: str) -> Source:
    """A40: the testnet venue is ``testnet``, the practice books ``simulated``; anything else is
    ``unavailable``, never ``live``."""
    known: dict[str, Source] = {TESTNET_VENUE: "testnet", PRACTICE_VENUE: "simulated"}
    return known.get(venue, "unavailable")


def _decimal(value: Decimal) -> str:
    return format(value, "f")


def encode_cursor(at: datetime, key: object) -> str:
    raw = f"{at.isoformat()}|{key}".encode()
    return base64.urlsafe_b64encode(raw).decode().rstrip("=")


def _decode(cursor: str) -> tuple[datetime, str]:
    if len(cursor) > MAX_CURSOR:
        raise INVALID_CURSOR
    try:
        raw = base64.urlsafe_b64decode(cursor + "=" * (-len(cursor) % 4)).decode()
        at_text, key = raw.split("|")
        at = datetime.fromisoformat(at_text)
    except (binascii.Error, UnicodeDecodeError, ValueError):
        raise INVALID_CURSOR from None
    if at.tzinfo is None:
        raise INVALID_CURSOR
    return at, key


def order_cursor(cursor: str | None) -> tuple[datetime, UUID] | None:
    if cursor is None:
        return None
    at, key = _decode(cursor)
    try:
        return at, UUID(key)
    except ValueError:
        raise INVALID_CURSOR from None


def fill_cursor(cursor: str | None) -> tuple[datetime, int] | None:
    if cursor is None:
        return None
    at, key = _decode(cursor)
    if not key.isascii() or not key.isdigit() or len(key) > 19 or int(key) > MAX_BIGINT:
        raise INVALID_CURSOR  # L2: an id above bigint was a database error (503), now 422
    return at, int(key)


def order_out(row: store.OrderRow) -> OrderOut:
    return OrderOut(
        id=row.id,
        pair=row.pair,
        # The table's CHECK constraints allow only these values.
        side=row.side,  # type: ignore[arg-type]
        type=row.order_type,  # type: ignore[arg-type]
        quantity=_decimal(row.quantity),
        price=None if row.price is None else _decimal(row.price),
        state=row.state,
        filled_quantity=_decimal(row.filled_quantity),
        created_at=row.created_at,
        updated_at=row.updated_at,
        source=source_of(row.venue),
    )


def fill_out(row: store.FillRow) -> FillOut:
    return FillOut(
        order_id=row.order_id,
        quantity=_decimal(row.quantity),
        price=_decimal(row.price),
        fee=_decimal(row.fee),
        fee_asset=row.fee_asset,
        filled_at=row.filled_at,
        source=source_of(row.venue),
    )


def session_account(request: Request, account_id: UUID) -> UUID:
    if account_id != authz_of(request).active_account_id:
        raise NOT_FOUND  # another account's orders are not found
    return account_id


@router.get("/{account_id}/orders", response_model=OrderPage, dependencies=READ)
async def list_orders(
    account_id: UUID,
    request: Request,
    limit: int = Query(DEFAULT_LIMIT, ge=1, le=MAX_LIMIT),
    cursor: str | None = Query(None, max_length=MAX_CURSOR),
) -> JSONResponse:
    account_id = session_account(request, account_id)
    after = order_cursor(cursor)
    try:
        async with account_tx(auth_service(request).engine, authz_of(request)) as conn:
            rows = await store.list_orders(conn, account_id, limit=limit + 1, after=after)
            as_of = await store.database_now(conn)
    except (DBAPIError, OSError):
        raise UNAVAILABLE from None
    page, more = rows[:limit], len(rows) > limit
    last = page[-1] if more else None
    out = OrderPage(
        items=[order_out(r) for r in page],
        next_cursor=None if last is None else encode_cursor(last.created_at, last.id),
        as_of=as_of,
    )
    return JSONResponse(out.model_dump(mode="json"), headers=NO_STORE)


@router.get("/{account_id}/fills", response_model=FillPage, dependencies=READ)
async def list_fills(
    account_id: UUID,
    request: Request,
    limit: int = Query(DEFAULT_LIMIT, ge=1, le=MAX_LIMIT),
    cursor: str | None = Query(None, max_length=MAX_CURSOR),
) -> JSONResponse:
    account_id = session_account(request, account_id)
    after = fill_cursor(cursor)
    try:
        async with account_tx(auth_service(request).engine, authz_of(request)) as conn:
            rows = await store.list_fills(conn, account_id, limit=limit + 1, after=after)
            as_of = await store.database_now(conn)
    except (DBAPIError, OSError):
        raise UNAVAILABLE from None
    page, more = rows[:limit], len(rows) > limit
    last = page[-1] if more else None
    out = FillPage(
        items=[fill_out(r) for r in page],
        next_cursor=None if last is None else encode_cursor(last.filled_at, last.id),
        as_of=as_of,
    )
    return JSONResponse(out.model_dump(mode="json"), headers=NO_STORE)
