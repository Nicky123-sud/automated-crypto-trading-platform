"""The account's entry signals and what became of each, read only (S4-26, #331).

``GET /api/v1/accounts/{account_id}/signals?limit&cursor`` (``account_viewer``): newest candle
first, with the paging, the account rule (any other account is 404) and the 503 of the orders route.

Every item carries ``source`` (``simulated``: only a practice account's bot is recorded, A40), what
became of the signal (``outcome``), the fixed reason words when it was not approved, and the state
of its order, if any. Prices are Decimal strings. **Never** served: a strategy parameter or an
indicator value (A32), a request id, an approval id or an order reference;
``trading_signal_page`` (migration 0033) does not return them.
"""

from __future__ import annotations

from datetime import datetime
from http import HTTPStatus
from typing import Final, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from sqlalchemy import RowMapping, text
from sqlalchemy.exc import DBAPIError

from tradeapi.auth.routes import NO_STORE, auth_service, rate_limit
from tradeapi.db import account_tx
from tradeapi.errors import ApiError
from tradeapi.orders import store
from tradeapi.orders.routes import (
    DEFAULT_LIMIT,
    MAX_CURSOR,
    MAX_LIMIT,
    READ,
    encode_cursor,
    order_cursor,
    session_account,
)
from tradeapi.owner.stepup import authz_of

__all__ = ["router"]

router = APIRouter(prefix="/api/v1/accounts", tags=["signals"], dependencies=[Depends(rate_limit)])

UNAVAILABLE: Final = ApiError(
    HTTPStatus.SERVICE_UNAVAILABLE, "unavailable", "Signals are unavailable"
)
_PAGE: Final = text(
    "SELECT id, label, strategy, config_version, symbol, timeframe, candle_at, entry_price,"
    " stop_price, outcome, reasons, order_state, updated_at"
    " FROM trading_signal_page(:account, CAST(:after_at AS timestamptz), CAST(:after_id AS uuid),"
    " :limit)"
)


class SignalOut(BaseModel):
    id: UUID
    strategy: str
    config_version: str
    pair: str
    timeframe: str
    candle_at: datetime
    entry_price: str
    stop_price: str | None
    outcome: Literal["approved", "refused", "not_asked"]
    reasons: list[str]
    order_state: str | None
    updated_at: datetime
    source: Literal["simulated", "unavailable"]


class SignalPage(BaseModel):
    items: list[SignalOut]
    next_cursor: str | None
    as_of: datetime


def _signal(row: RowMapping) -> SignalOut:
    return SignalOut(
        id=row["id"],
        strategy=row["strategy"],
        config_version=row["config_version"],
        pair=row["symbol"],
        timeframe=row["timeframe"],
        candle_at=row["candle_at"],
        entry_price=format(row["entry_price"], "f"),
        stop_price=None if row["stop_price"] is None else format(row["stop_price"], "f"),
        outcome=row["outcome"],
        reasons=row["reasons"],
        order_state=row["order_state"],
        updated_at=row["updated_at"],
        source="simulated" if row["label"] == "simulated" else "unavailable",
    )


@router.get("/{account_id}/signals", response_model=SignalPage, dependencies=READ)
async def list_signals(
    account_id: UUID,
    request: Request,
    limit: int = Query(DEFAULT_LIMIT, ge=1, le=MAX_LIMIT),
    cursor: str | None = Query(None, max_length=MAX_CURSOR),
) -> JSONResponse:
    account_id = session_account(request, account_id)
    after_at, after_id = order_cursor(cursor) or (None, None)
    try:
        async with account_tx(auth_service(request).engine, authz_of(request)) as conn:
            found = await conn.execute(
                _PAGE,
                {
                    "account": account_id,
                    "after_at": after_at,
                    "after_id": after_id,
                    "limit": limit + 1,
                },
            )
            rows = found.mappings().all()
            as_of = await store.database_now(conn)
    except (DBAPIError, OSError):
        raise UNAVAILABLE from None
    page = rows[:limit]
    last = page[-1] if len(rows) > limit else None
    out = SignalPage(
        items=[_signal(r) for r in page],
        next_cursor=None if last is None else encode_cursor(last["candle_at"], last["id"]),
        as_of=as_of,
    )
    return JSONResponse(out.model_dump(mode="json"), headers=NO_STORE)
