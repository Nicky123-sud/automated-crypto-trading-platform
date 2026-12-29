"""The account's own capital and its ledger, read only (S4-13 Part C, #71; migration 0040).

- ``GET /api/v1/accounts/{account_id}/capital``: starting capital, floor, equity, and what is free
  and what is tied up. The figures and their ages are those of the risk read (``read_state``).
- ``GET /api/v1/accounts/{account_id}/capital/postings?limit&cursor``: the rows of the capital
  ledger, newest first. A sweep instruction is advice and moved nothing: it is not among them.

Both are ``account_viewer`` for the session's own account; any other id is 404. They move nothing,
change no capital and give no instruction: the split ratio (O1) is undecided.

- **Free** is the USDT in the practice books less what approved entries may still take, their fee
  included. It is null with a reason, never negative, if that is more than the books hold.
- **What is not known is said, never guessed**, as in the risk read.
- **An empty ledger is not a result.** Nothing writes postings yet: practice fills are not posted,
  and the ledger job of a testnet account is not scheduled (#327). Until an account has a row its
  ledger is ``unknown`` with that reason.
"""

from __future__ import annotations

from datetime import datetime
from decimal import ROUND_CEILING, ROUND_FLOOR, Decimal
from typing import Final, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from sqlalchemy.exc import DBAPIError

from tradeapi.auth.routes import NO_STORE, auth_service, rate_limit
from tradeapi.db import account_tx
from tradeapi.orders.routes import (
    MAX_CURSOR,
    READ,
    encode_cursor,
    fill_cursor,
    session_account,
)
from tradeapi.orders.store import database_now
from tradeapi.owner.stepup import authz_of
from tradeapi.risk_read import store
from tradeapi.risk_read.routes import (
    MONEY,
    NO_CAPITAL,
    PRACTICE,
    UNAVAILABLE,
    CapitalOut,
    EquityOut,
    Known,
    Source,
    State,
    read_state,
    source_of,
)

__all__ = ["PAGE", "router"]

PAGE: Final = 50  # the function serves at most 100 rows, one more than a page is read
ZERO: Final = Decimal(0)

router = APIRouter(prefix="/api/v1/accounts", tags=["capital"], dependencies=[Depends(rate_limit)])


class FundsOut(BaseModel):
    status: Known
    reason: str | None
    cash: str | None  # the USDT in the books: free and reserved
    reserved: str | None  # approved entries that may still fill, with their fee
    free: str | None
    free_reason: str | None
    in_positions: str | None  # what is held, at the last bid
    in_positions_reason: str | None


class CapitalStateOut(BaseModel):
    source: Source
    reason: str | None
    as_of: datetime
    equity: EquityOut
    capital: CapitalOut
    funds: FundsOut


class PostingOut(BaseModel):
    id: int
    recorded_at: datetime
    type: Literal[
        "deposit",
        "withdrawal",
        "realised_pnl",
        "fee",
        "sweep_confirmed",
        "reconciliation_adjustment",
        "reversal",
    ]
    reverses: Literal["realised_pnl", "fee", "reconciliation_adjustment"] | None
    pair: str | None
    amount: str  # signed: what it did to the account
    currency: str
    in_result: bool  # a fee that is already inside a result or a cost: never subtract it again


class PostingPage(BaseModel):
    source: Source
    status: Known
    reason: str | None
    items: list[PostingOut]
    next_cursor: str | None
    as_of: datetime


def _money(value: Decimal, rounding: str) -> str:
    return format(value.quantize(MONEY, rounding=rounding), "f")


def _no_funds(reason: str) -> FundsOut:
    return FundsOut(
        status="unknown",
        reason=reason,
        cash=None,
        reserved=None,
        free=None,
        free_reason=None,
        in_positions=None,
        in_positions_reason=None,
    )


def _funds(state: State) -> FundsOut:
    if state.distrust is not None:
        return _no_funds(state.distrust)
    if state.cash is None:
        return _no_funds("cash_unknown")
    reserved = sum((p.pending for p in state.pairs), ZERO) * (1 + store.FEE_RATE)
    free = state.cash - reserved
    held: Decimal | None = ZERO
    for pair in state.pairs:
        if pair.held == 0:
            continue
        bid = pair.fresh_bid(state.now)
        held = None if held is None or bid is None else held + pair.held * bid
    return FundsOut(
        status="known",
        reason=None,
        cash=_money(state.cash, ROUND_FLOOR),
        reserved=_money(reserved, ROUND_CEILING),
        free=None if free < 0 else _money(free, ROUND_FLOOR),
        free_reason="reserved_above_cash" if free < 0 else None,
        in_positions=None if held is None else _money(held, ROUND_FLOOR),
        in_positions_reason="price_stale" if held is None else None,
    )


@router.get("/{account_id}/capital", response_model=CapitalStateOut, dependencies=READ)
async def capital(account_id: UUID, request: Request) -> JSONResponse:
    account_id = session_account(request, account_id)
    try:
        async with account_tx(auth_service(request).engine, authz_of(request)) as conn:
            state = await read_state(conn, account_id, request.app.state.settings)
    except (DBAPIError, OSError):
        raise UNAVAILABLE from None
    out = CapitalStateOut(
        source=source_of(state.capital),
        reason=NO_CAPITAL if state.capital is None else None,
        as_of=state.now,
        equity=state.equity,
        capital=state.part,
        funds=_funds(state),
    )
    return JSONResponse(out.model_dump(mode="json"), headers=NO_STORE)


@router.get("/{account_id}/capital/postings", response_model=PostingPage, dependencies=READ)
async def postings(
    account_id: UUID,
    request: Request,
    limit: int = Query(PAGE, ge=1, le=PAGE),
    cursor: str | None = Query(None, max_length=MAX_CURSOR),
) -> JSONResponse:
    account_id = session_account(request, account_id)
    before = fill_cursor(cursor)
    try:
        async with account_tx(auth_service(request).engine, authz_of(request)) as conn:
            found = await store.capital(conn, account_id)
            rows = await store.postings(conn, account_id, before, limit + 1)
            now = await database_now(conn)
    except (DBAPIError, OSError):
        raise UNAVAILABLE from None
    if found is None:  # rows without a known label are not shown as anything
        reason, rows = NO_CAPITAL, []
    elif not rows and before is None:
        practice = found.label == PRACTICE
        reason = "practice_postings_not_written" if practice else "ledger_not_running"
    else:
        reason = None
    page = rows[:limit]
    last = page[-1] if len(rows) > limit else None
    out = PostingPage(
        source=source_of(found),
        status="known" if reason is None else "unknown",
        reason=reason,
        items=[
            PostingOut(
                id=r.id,
                recorded_at=r.occurred_at,
                type=r.entry_type,  # type: ignore[arg-type]  # the table's CHECK
                reverses=r.reverses,  # type: ignore[arg-type]  # the function's own list
                pair=r.pair,
                amount=_plain(r.amount),
                currency=r.currency,
                in_result=r.in_result,
            )
            for r in page
        ],
        next_cursor=None if last is None else encode_cursor(last.occurred_at, last.id),
        as_of=now,
    )
    return JSONResponse(out.model_dump(mode="json"), headers=NO_STORE)


def _plain(value: Decimal) -> str:
    """All its digits, with at least two places and no zeros after them."""
    whole, _, places = format(value, "f").partition(".")
    return f"{whole}.{places.rstrip('0').ljust(2, '0')}"
