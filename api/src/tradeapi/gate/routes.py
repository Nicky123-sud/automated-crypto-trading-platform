"""``GET /api/v1/not-trading-because``: the permission gate's latest reasons (S4-06 Part A, #64).

The risk service records every refusal by the permission gate in ``risk_events`` (strategy, pair
and every reason). The API cannot read ``risk_events``; it calls ``not_trading_because()``
(migration 0021), which returns only the latest gate refusal per strategy and pair of the
session's own account and nothing else from that table. Read only, viewer and above, the active
account only (another account's reasons never appear: tested). Reasons are fixed codes; no
threshold, price or balance is ever returned.

``as_of`` is when the risk service last refused that strategy and pair. With no refusal recorded
yet the list is empty, which the dashboard shows as "no decision recorded yet" (never as
"trading").
"""

from __future__ import annotations

from datetime import datetime
from typing import Final

from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from sqlalchemy import text

from tradeapi.auth.routes import NO_STORE, auth_service, rate_limit
from tradeapi.db import account_tx
from tradeapi.owner.stepup import authz_of
from tradeapi.rbac import Declaration, requires

__all__ = ["GateReasons", "NotTradingOut", "router"]

router = APIRouter(prefix="/api/v1", tags=["risk"], dependencies=[Depends(rate_limit)])
_READ: Final = text(
    "SELECT strategy, pair, reasons, as_of FROM not_trading_because() ORDER BY strategy, pair"
)


class GateReasons(BaseModel):
    strategy: str
    pair: str
    reasons: list[str]
    as_of: datetime


class NotTradingOut(BaseModel):
    items: list[GateReasons]


@router.get(
    "/not-trading-because",
    response_model=NotTradingOut,
    dependencies=[requires(Declaration.ACCOUNT_VIEWER)],
)
async def not_trading_because(request: Request) -> JSONResponse:
    async with account_tx(auth_service(request).engine, authz_of(request)) as conn:
        rows = (await conn.execute(_READ)).all()
    out = NotTradingOut(
        items=[
            GateReasons(strategy=r.strategy, pair=r.pair, reasons=list(r.reasons), as_of=r.as_of)
            for r in rows
        ]
    )
    return JSONResponse(out.model_dump(mode="json"), headers=NO_STORE)
