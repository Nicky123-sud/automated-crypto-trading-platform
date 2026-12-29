"""What is wrong with the account, and what was (S6-16, #334; S6-12, #302; migration 0034).

- ``GET /api/v1/accounts/{account_id}/alerts`` (``account_viewer``): every alert that is still true
  or not acknowledged yet, newest first. ``watching`` says whether the risk service finished a round
  over every watched account in the last :data:`WATCH_AGE`: if not, it is ``not_running`` and an
  empty list does **not** mean that nothing is wrong.
- ``GET .../alerts/history?limit&cursor`` (``account_viewer``): the alerts that are over **and**
  acknowledged, newest first, with the paging of the orders route. No alert is in both lists.
- ``GET .../alerts/count`` (``account_viewer``): how many of the first list nobody has acknowledged,
  for the number in the top bar. Every page reads it once a minute, so it does not use up the
  sign-in limit of the other routes; like them it needs a live session.
- ``POST /api/v1/accounts/{account_id}/alerts/{alert_id}/acknowledge`` (``account_owner``, CSRF):
  the owner has seen it. Audited. It changes nothing else: no halt is cleared.

Any other account's id is 404. Alerts are fixed words: no amount, email or account id is served, and
nothing about the outside channel but how often and when it was used. Alerts about the machine
(:data:`MACHINE`) are not about an account: only the platform owner reads or counts them.
"""

from __future__ import annotations

from datetime import datetime, timedelta
from http import HTTPStatus
from typing import Final, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from tradeapi.auth.routes import CSRF, NO_STORE, auth_service, rate_limit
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
from tradeapi.owner.stepup import authz_of, user_of
from tradeapi.rbac import Authz, Declaration, requires

__all__ = ["MACHINE", "WATCH_AGE", "count_router", "router", "watching"]

router = APIRouter(prefix="/api/v1/accounts", tags=["alerts"], dependencies=[Depends(rate_limit)])
count_router = APIRouter(prefix="/api/v1/accounts", tags=["alerts"])

WATCH_AGE: Final = timedelta(seconds=60)  # four rounds of the risk service's monitor
UNAVAILABLE: Final = ApiError(
    HTTPStatus.SERVICE_UNAVAILABLE, "unavailable", "Alerts are unavailable"
)
NOT_FOUND: Final = ApiError(HTTPStatus.NOT_FOUND, "not_found", "Not found")

MACHINE: Final = ("backup_failed", "disk_low", "memory_low", "email_failed")

# Whole statements, without any put-together text: nothing but the bound values ever varies.
_LIVE: Final = text(
    "SELECT id, kind, severity, detail, opened_at, seen_at, times, resolved_at, acknowledged_at,"
    " notices, notified_at FROM alerts"
    " WHERE account_id = :account AND kind <> ALL(CAST(:hidden AS text[]))"
    " AND (resolved_at IS NULL OR acknowledged_at IS NULL) ORDER BY opened_at DESC, id DESC"
)
_PAST: Final = text(
    "SELECT id, kind, severity, detail, opened_at, seen_at, times, resolved_at, acknowledged_at,"
    " notices, notified_at FROM alerts"
    " WHERE account_id = :account AND kind <> ALL(CAST(:hidden AS text[]))"
    " AND resolved_at IS NOT NULL AND acknowledged_at IS NOT NULL"
    " AND (CAST(:after_at AS timestamptz) IS NULL"
    " OR (opened_at, id) < (CAST(:after_at AS timestamptz), CAST(:after_id AS uuid)))"
    " ORDER BY opened_at DESC, id DESC LIMIT :limit"
)
_COUNT: Final = text(
    "SELECT count(*) AS unseen, count(*) FILTER (WHERE severity = 'critical') AS critical"
    " FROM alerts WHERE account_id = :account AND kind <> ALL(CAST(:hidden AS text[]))"
    " AND acknowledged_at IS NULL"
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
        "exchange_rules_changed",
        "email_failed",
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


class AlertHistoryPage(BaseModel):
    items: list[AlertOut]
    next_cursor: str | None
    as_of: datetime


class AlertCountOut(BaseModel):
    watching: Literal["running", "not_running"]
    unseen: int
    critical: int
    """How many of the unseen ones are critical."""
    as_of: datetime


class AcknowledgeOut(BaseModel):
    result: Literal["acknowledged", "unchanged"]


def _mine(authz: Authz, account_id: UUID) -> dict[str, object]:
    return {
        "account": account_id,
        "hidden": [] if authz.platform_role == "owner" else list(MACHINE),
    }


def watching(last_round: datetime | None, now: datetime) -> Literal["running", "not_running"]:
    fresh = last_round is not None and now - last_round <= WATCH_AGE
    return "running" if fresh else "not_running"


@router.get("/{account_id}/alerts", response_model=AlertsOut, dependencies=READ)
async def list_alerts(account_id: UUID, request: Request) -> JSONResponse:
    account_id = session_account(request, account_id)
    authz = authz_of(request)
    try:
        async with account_tx(auth_service(request).engine, authz) as conn:
            rows = (await conn.execute(_LIVE, _mine(authz, account_id))).mappings().all()
            watch = (await conn.execute(_WATCH)).one()
    except (DBAPIError, OSError):
        raise UNAVAILABLE from None
    out = AlertsOut(
        watching=watching(watch.last_round, watch.now),
        last_round_at=watch.last_round,
        items=[AlertOut(**row) for row in rows],
        as_of=watch.now,
    )
    return JSONResponse(out.model_dump(mode="json"), headers=NO_STORE)


@router.get("/{account_id}/alerts/history", response_model=AlertHistoryPage, dependencies=READ)
async def list_history(
    account_id: UUID,
    request: Request,
    limit: int = Query(DEFAULT_LIMIT, ge=1, le=MAX_LIMIT),
    cursor: str | None = Query(None, max_length=MAX_CURSOR),
) -> JSONResponse:
    account_id = session_account(request, account_id)
    after_at, after_id = order_cursor(cursor) or (None, None)
    authz = authz_of(request)
    page = {"after_at": after_at, "after_id": after_id, "limit": limit + 1}
    try:
        async with account_tx(auth_service(request).engine, authz) as conn:
            found = await conn.execute(_PAST, _mine(authz, account_id) | page)
            rows = found.mappings().all()
            as_of = await store.database_now(conn)
    except (DBAPIError, OSError):
        raise UNAVAILABLE from None
    last = rows[limit - 1] if len(rows) > limit else None
    out = AlertHistoryPage(
        items=[AlertOut(**row) for row in rows[:limit]],
        next_cursor=None if last is None else encode_cursor(last["opened_at"], last["id"]),
        as_of=as_of,
    )
    return JSONResponse(out.model_dump(mode="json"), headers=NO_STORE)


@count_router.get("/{account_id}/alerts/count", response_model=AlertCountOut, dependencies=READ)
async def count_alerts(account_id: UUID, request: Request) -> JSONResponse:
    account_id = session_account(request, account_id)
    authz = authz_of(request)
    try:
        async with account_tx(auth_service(request).engine, authz) as conn:
            found = (await conn.execute(_COUNT, _mine(authz, account_id))).one()
            watch = (await conn.execute(_WATCH)).one()
    except (DBAPIError, OSError):
        raise UNAVAILABLE from None
    out = AlertCountOut(
        watching=watching(watch.last_round, watch.now),
        unseen=found.unseen,
        critical=found.critical,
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
