"""The alerts about the machine, for the platform owner in the admin view (S2-26, #492).

- ``GET /api/v1/platform/machine-alerts`` (``platform_owner``): what is wrong with the backups, the
  disk or the memory, or was and has not been seen yet; one row for each kind. The monitor writes
  such an alert once for every account it watches (migration 0055 merges nothing and names nobody),
  so the copies are put together here: still true if one is, seen only if all are. The home page
  reads it every minute, so like the bell's count it does not use up the sign-in limit.
- ``POST /api/v1/platform/machine-alerts/{kind}/acknowledge`` (``platform_owner``, CSRF): seen, for
  every copy. Audited. It changes nothing else: no halt is cleared.

``watching`` is ``no_account`` while no practice bot has been heard: the monitor then checks nobody,
and the machine neither. No account, amount or address is in any answer.
"""

from __future__ import annotations

from datetime import datetime
from typing import Final, Literal

from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from tradeapi.admin.store import record_admin
from tradeapi.alerts.routes import NOT_FOUND, UNAVAILABLE, AcknowledgeOut, watching
from tradeapi.auth.routes import CSRF, NO_STORE, auth_service, rate_limit
from tradeapi.db import platform_tx
from tradeapi.owner.stepup import authz_of, user_of
from tradeapi.rbac import Declaration, requires

__all__ = ["router"]

router = APIRouter(prefix="/api/v1/platform/machine-alerts", tags=["alerts"])

Kind = Literal["backup_failed", "disk_low", "memory_low"]

_LIVE: Final = text(
    "SELECT kind, CASE WHEN bool_or(severity = 'critical') THEN 'critical' ELSE 'warning' END"
    " AS severity, min(opened_at) AS opened_at, max(seen_at) AS seen_at, max(times) AS times,"
    " CASE WHEN bool_and(resolved_at IS NOT NULL) THEN max(resolved_at) END AS resolved_at,"
    " CASE WHEN bool_and(acknowledged_at IS NOT NULL) THEN max(acknowledged_at) END"
    " AS acknowledged_at"
    " FROM platform_machine_alerts(:actor) GROUP BY kind ORDER BY min(opened_at) DESC, kind"
)
_WATCH: Final = text(
    "SELECT monitor_last_round() AS last_round, platform_watched_accounts(:actor) AS accounts,"
    " clock_timestamp() AS now"
)
_ACKNOWLEDGE: Final = text("SELECT platform_acknowledge_machine_alert(:actor, :kind)")


class MachineAlertOut(BaseModel):
    kind: Kind
    severity: Literal["warning", "critical"]
    opened_at: datetime
    seen_at: datetime
    """When it was last found to be true."""
    times: int
    resolved_at: datetime | None
    acknowledged_at: datetime | None


class MachineAlertsOut(BaseModel):
    watching: Literal["running", "not_running", "no_account"]
    last_round_at: datetime | None
    items: list[MachineAlertOut]
    as_of: datetime


@router.get(
    "", response_model=MachineAlertsOut, dependencies=[requires(Declaration.PLATFORM_OWNER)]
)
async def machine_alerts(request: Request) -> JSONResponse:
    authz = authz_of(request)
    actor = {"actor": user_of(authz)}
    try:
        async with platform_tx(auth_service(request).engine, authz) as conn:
            rows = (await conn.execute(_LIVE, actor)).mappings().all()
            watch = (await conn.execute(_WATCH, actor)).one()
    except (DBAPIError, OSError):
        raise UNAVAILABLE from None
    out = MachineAlertsOut(
        watching="no_account" if watch.accounts == 0 else watching(watch.last_round, watch.now),
        last_round_at=watch.last_round,
        items=[MachineAlertOut(**row) for row in rows],
        as_of=watch.now,
    )
    return JSONResponse(out.model_dump(mode="json"), headers=NO_STORE)


@router.post(
    "/{kind}/acknowledge",
    response_model=AcknowledgeOut,
    dependencies=[Depends(rate_limit), *CSRF, requires(Declaration.PLATFORM_OWNER)],
)
async def acknowledge_machine_alert(kind: Kind, request: Request) -> JSONResponse:
    authz = authz_of(request)
    actor = user_of(authz)
    try:
        async with platform_tx(auth_service(request).engine, authz) as conn:
            result = (await conn.execute(_ACKNOWLEDGE, {"actor": actor, "kind": kind})).scalar_one()
            if result == "acknowledged":
                await record_admin(conn, "admin.machine_alert.acknowledged", actor, None, kind=kind)
    except (DBAPIError, OSError):
        raise UNAVAILABLE from None
    if result == "not_found":
        raise NOT_FOUND
    out = AcknowledgeOut(result=result)
    return JSONResponse(out.model_dump(mode="json"), headers=NO_STORE)
