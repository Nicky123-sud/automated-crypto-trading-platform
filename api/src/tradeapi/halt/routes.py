"""Emergency stop and clear of the persistent halt (S4-07a, #65; ADR-007 L2), and the platform
owner's read of every halt (TD-64).

Under ``/api/v1/halt``, each with the per-client rate limit, the CSRF check and a hardware-key
step-up bound to the payload (S2-05):

- ``POST stop`` (``account_owner``, step-up ``halt.stop.account``): L2 for the session's own
  account. The payload names the account (it must be the session's) and a reason.
- ``POST platform/stop`` (``platform_owner``, step-up ``halt.stop.platform``): L2 for the platform
  halt, which refuses entries for every account. (The ticket names one path for both; two paths
  keep one RBAC declaration per route, deny by default.)
- ``POST clear`` (``platform_owner``, step-up ``halt.clear``): clears one account's halt or the
  platform halt (``account_id`` null) with a written incident report of 20 to 4000 characters.
  It runs as the role that owns ``halt_state``; ``trading_app``, ``risk_app`` and ``api_app``
  cannot clear. Until the reconciler exists (S4-12) the clean reconciliation run is recorded and
  answered as "not available". Clearing never starts trading by itself: it only lifts the
  refusal; every entry still needs a risk approval.

``GET all`` (``platform_owner``, admin view) only reads: the platform's halt and every account's. It
has no per-client limit, so that reading never uses up the requests a stop needs. A failed read is
an error, never a shorter or an empty list.

A stop is idempotent and never lowers a halt. Nothing here places, changes or cancels an order
(cancelling open entry orders is S4-07b). The reason and the report are free text from the owner:
they are stored in ``audit_log`` and never logged.
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Annotated, Final, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse
from pydantic import AfterValidator, BaseModel, ConfigDict, Field

from tradeapi.admin import store as admin_store
from tradeapi.auth.routes import CSRF, NO_STORE, auth_service, rate_limit
from tradeapi.db import account_tx, platform_tx
from tradeapi.halt import store
from tradeapi.owner.stepup import (
    INVALID_PAYLOAD,
    StepUpBody,
    authz_of,
    user_of,
    verify_step_up,
)
from tradeapi.rbac import Declaration, requires

__all__ = ["RECONCILIATION_NOT_AVAILABLE", "read_router", "router"]

RECONCILIATION_NOT_AVAILABLE: Final = "not available"  # until S4-12 (the reconciler) exists

router = APIRouter(prefix="/api/v1/halt", tags=["halt"], dependencies=[Depends(rate_limit)])
read_router = APIRouter(prefix="/api/v1/halt", tags=["halt"])


def _not_blank(minimum: int) -> AfterValidator:
    """The text, trimmed, must still have ``minimum`` characters (the database checks the same)."""

    def check(value: str) -> str:
        if len(value.strip()) < minimum:
            raise ValueError("too short")
        return value

    return AfterValidator(check)


# Free text from the owner: no control characters (a report may have line breaks and tabs).
Reason = Annotated[
    str, Field(min_length=1, max_length=500, pattern=r"^[^\x00-\x1f\x7f]+$"), _not_blank(1)
]
Report = Annotated[
    str,
    Field(min_length=20, max_length=4000, pattern=r"^[^\x00-\x08\x0b\x0c\x0e-\x1f\x7f]+$"),
    _not_blank(20),
]


class _Body(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class AccountStopPayload(_Body):
    account_id: UUID
    reason: Reason


class PlatformStopPayload(_Body):
    reason: Reason


class ClearPayload(_Body):
    account_id: UUID | None
    incident_report: Report


class StopOut(BaseModel):
    scope: Literal["account", "platform"]
    account_id: UUID | None
    level: Literal["L2"] = "L2"
    result: Literal["set", "unchanged"]


class ClearOut(BaseModel):
    scope: Literal["account", "platform"]
    account_id: UUID | None
    result: Literal["cleared", "not_halted"]
    reconciliation_run: str = RECONCILIATION_NOT_AVAILABLE


class HaltEntryOut(BaseModel):
    scope: Literal["account", "platform"]
    account_id: UUID | None
    account_name: str | None  # None: the platform, or a name that could not be opened
    halted: bool | None  # None: the halt row is missing, so the state is unknown
    level: str | None
    reason: str | None
    set_at: datetime | None


class EveryHaltOut(BaseModel):
    as_of: datetime
    halts: list[HaltEntryOut]


def _payload[T: BaseModel](model: type[T], payload: dict[str, object]) -> T:
    try:
        return model.model_validate(payload)
    except ValueError:
        raise INVALID_PAYLOAD from None


@router.post(
    "/stop", response_model=StopOut, dependencies=[*CSRF, requires(Declaration.ACCOUNT_OWNER)]
)
async def stop_account(body: StepUpBody, request: Request) -> JSONResponse:
    payload = _payload(AccountStopPayload, body.payload)
    authz = authz_of(request)
    if payload.account_id != authz.active_account_id:
        raise INVALID_PAYLOAD  # the account comes from the session; the payload must name it
    await verify_step_up(request, "halt.stop.account", body.payload, body.step_up)
    actor = user_of(authz)
    async with account_tx(auth_service(request).engine, authz) as conn:
        result = await store.account_stop(conn, actor, payload.account_id, payload.reason)
    out = StopOut(scope="account", account_id=payload.account_id, result=_stop(result))
    return JSONResponse(out.model_dump(mode="json"), headers=NO_STORE)


@router.post(
    "/platform/stop",
    response_model=StopOut,
    dependencies=[*CSRF, requires(Declaration.PLATFORM_OWNER)],
)
async def stop_platform(body: StepUpBody, request: Request) -> JSONResponse:
    payload = _payload(PlatformStopPayload, body.payload)
    await verify_step_up(request, "halt.stop.platform", body.payload, body.step_up)
    authz = authz_of(request)
    actor = user_of(authz)
    async with platform_tx(auth_service(request).engine, authz) as conn:
        result = await store.platform_stop(conn, actor, payload.reason)
    out = StopOut(scope="platform", account_id=None, result=_stop(result))
    return JSONResponse(out.model_dump(mode="json"), headers=NO_STORE)


@router.post(
    "/clear", response_model=ClearOut, dependencies=[*CSRF, requires(Declaration.PLATFORM_OWNER)]
)
async def clear(body: StepUpBody, request: Request) -> JSONResponse:
    authz = authz_of(request)
    actor = user_of(authz)
    service = auth_service(request)
    try:
        payload = ClearPayload.model_validate(body.payload)
    except ValueError:
        # No report, or one too short: refused and audited, the halt unchanged (ticket S4-07a).
        async with platform_tx(service.engine, authz) as conn:
            await admin_store.record_admin(
                conn, "admin.halt.clear_refused", actor, None, reason="invalid_payload"
            )
        raise INVALID_PAYLOAD from None
    await verify_step_up(request, "halt.clear", body.payload, body.step_up)
    async with platform_tx(service.engine, authz) as conn:
        result = await store.platform_clear(
            conn, actor, payload.account_id, payload.incident_report, RECONCILIATION_NOT_AVAILABLE
        )
    out = ClearOut(
        scope="platform" if payload.account_id is None else "account",
        account_id=payload.account_id,
        result="cleared" if result == "cleared" else "not_halted",
    )
    return JSONResponse(out.model_dump(mode="json"), headers=NO_STORE)


@read_router.get(
    "/all", response_model=EveryHaltOut, dependencies=[requires(Declaration.PLATFORM_OWNER)]
)
async def every_halt(request: Request) -> JSONResponse:
    service = auth_service(request)
    authz = authz_of(request)
    async with platform_tx(service.engine, authz) as conn:
        rows = await store.every_halt(conn, user_of(authz), service.secrets.pii_kek_bytes)
    halts = [
        HaltEntryOut(
            scope="platform" if row.account_id is None else "account",
            account_id=row.account_id,
            account_name=row.name,
            halted=row.halted,
            level=row.level if row.halted else None,
            reason=row.reason if row.halted else None,
            set_at=row.set_at if row.halted else None,
        )
        for row in rows
    ]
    out = EveryHaltOut(as_of=datetime.now(tz=UTC), halts=halts)
    return JSONResponse(out.model_dump(mode="json"), headers=NO_STORE)


def _stop(result: str) -> Literal["set", "unchanged"]:
    return "set" if result == "set" else "unchanged"
