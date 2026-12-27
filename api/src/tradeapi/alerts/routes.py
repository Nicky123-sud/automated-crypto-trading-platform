"""What is wrong with the account, and who has seen it (S6-16, #334; migration 0034).

- ``GET /api/v1/accounts/{account_id}/alerts`` (``account_viewer``): every alert that is still true
  or not acknowledged yet, newest first. ``watching`` says whether the risk service finished a round
  over every watched account in the last :data:`WATCH_AGE`: if not, it is ``not_running`` and an
  empty list does **not** mean that nothing is wrong.
- ``POST /api/v1/accounts/{account_id}/alerts/{alert_id}/acknowledge`` (``account_owner``, CSRF):
  the owner has seen it. Audited. It changes nothing else: no halt is cleared.

Any other account's id is 404. Alerts are fixed words: no amount, email or account id is served.
"""

from __future__ import annotations

from datetime import datetime, timedelta
from http import HTTPStatus
from typing import Final, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from tradeapi.auth.routes import CSRF, NO_STORE, auth_service, rate_limit
from tradeapi.db import account_tx
from tradeapi.errors import ApiError
from tradeapi.orders.routes import READ, session_account
from tradeapi.owner.stepup import authz_of, user_of
from tradeapi.rbac import Declaration, requires

__all__ = ["WATCH_AGE", "router"]

router = APIRouter(prefix="/api/v1/accounts", tags=["alerts"], dependencies=[Depends(rate_limit)])

WATCH_AGE: Final = timedelta(seconds=60)  # four rounds of the risk service's monitor
UNAVAILABLE: Final = ApiError(
    HTTPStatus.SERVICE_UNAVAILABLE, "unavailable", "Alerts are unavailable"
)
NOT_FOUND: Final = ApiError(HTTPStatus.NOT_FOUND, "not_found", "Not found")

_LIVE: Final = text(
    "SELECT id, kind, severity, detail, opened_at, seen_at, times, resolved_at, acknowledged_at,"
    " notices, notified_at"
    " FROM alerts WHERE account_id = :account"
    " AND (resolved_at IS NULL OR acknowledged_at IS NULL) ORDER BY opened_at DESC, id DESC"
)
_WATCH: Final = text("SELECT monitor_last_round() AS last_round, clock_timestamp() AS now")
_ACKNOWLEDGE: Final = text("SELECT alert_acknowledge(:actor, :account, :alert)")


class AlertOut(BaseModel):
    id: UUID
    kind: Literal[
        "bot_silent",
        "balance_unknown",
        "stop_missing",
        "halted",
        "prices_stale",
        "backup_failed",
        "disk_low",
        "memory_low",
    ]
    severity: Literal["warning", "critical"]
    detail: str | None
    opened_at: datetime
    seen_at: datetime
    """When it was last found to be true."""
    times: int
    resolved_at: datetime | None
    acknowledged_at: datetime | None
    notices: int
    """How often it was told: written to the log and sent outside, if that is switched on."""
    notified_at: datetime | None
    source: Literal["simulated"] = "simulated"


class AlertsOut(BaseModel):
    watching: Literal["running", "not_running"]
    last_round_at: datetime | None
    items: list[AlertOut]
    as_of: datetime


class AcknowledgeOut(BaseModel):
    result: Literal["acknowledged", "unchanged"]


@router.get("/{account_id}/alerts", response_model=AlertsOut, dependencies=READ)
async def list_alerts(account_id: UUID, request: Request) -> JSONResponse:
    account_id = session_account(request, account_id)
    try:
        async with account_tx(auth_service(request).engine, authz_of(request)) as conn:
            rows = (await conn.execute(_LIVE, {"account": account_id})).mappings().all()
            watch = (await conn.execute(_WATCH)).one()
    except (DBAPIError, OSError):
        raise UNAVAILABLE from None
    fresh = watch.last_round is not None and watch.now - watch.last_round <= WATCH_AGE
    out = AlertsOut(
        watching="running" if fresh else "not_running",
        last_round_at=watch.last_round,
        items=[AlertOut(**row) for row in rows],
        as_of=watch.now,
    )
    return JSONResponse(out.model_dump(mode="json"), headers=NO_STORE)


@router.post(
    "/{account_id}/alerts/{alert_id}/acknowledge",
    response_model=AcknowledgeOut,
    dependencies=[*CSRF, requires(Declaration.ACCOUNT_OWNER)],
)
async def acknowledge(account_id: UUID, alert_id: UUID, request: Request) -> JSONResponse:
    account_id = session_account(request, account_id)
    authz = authz_of(request)
    try:
        async with account_tx(auth_service(request).engine, authz) as conn:
            result = (
                await conn.execute(
                    _ACKNOWLEDGE,
                    {"actor": user_of(authz), "account": account_id, "alert": alert_id},
                )
            ).scalar_one()
    except (DBAPIError, OSError):
        raise UNAVAILABLE from None
    if result == "not_found":
        raise NOT_FOUND
    out = AcknowledgeOut(result=result)
    return JSONResponse(out.model_dump(mode="json"), headers=NO_STORE)
