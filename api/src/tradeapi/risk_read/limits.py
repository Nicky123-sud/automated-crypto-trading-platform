"""An account's own risk limits, set by its owner (TD-67, #447; ADR-012, A76; migration 0045).

- ``POST /api/v1/accounts/{account_id}/risk-limits``: the owner's choice of risk per trade, daily
  loss and drawdown, with a security key bound to the account and all three values. Stricter counts
  at once; if any value is looser than the one in force, the whole change waits 24 hours, and is
  refused with 409 ``halted`` while the account or the platform is halted.
- ``POST /api/v1/accounts/{account_id}/risk-limits/{change_id}/cancel``: a change that still waits.
  No key: the values in force stay as they are.

Both are ``account_owner`` for the session's own account; any other id is 404. The database compares
the values, keeps the time and writes the audit log; it refuses anything above 0.5%, 2% or 10%
itself. A limit the account has already passed is accepted (A76): the page warns before the key.

Values are plain decimal strings; a JSON number is refused. Zeros at the end mean nothing.
"""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from http import HTTPStatus
from typing import Annotated, Final, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, StringConstraints, ValidationError
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncConnection

from tradeapi.admin.store import record_admin
from tradeapi.auth.audit import AUDIT_BUSY, LOCK_NOT_AVAILABLE
from tradeapi.auth.routes import CSRF, NO_STORE, auth_service, rate_limit
from tradeapi.db import account_tx
from tradeapi.errors import ApiError
from tradeapi.orders.routes import session_account
from tradeapi.owner.stepup import INVALID_PAYLOAD, StepUpBody, authz_of, user_of, verify_step_up
from tradeapi.rbac.deps import requires
from tradeapi.rbac.roles import FORBIDDEN, Declaration
from tradecore.config import APPROVED_CEILINGS

__all__ = ["ACTION", "PLACES", "router"]

ACTION: Final = "risk.limits.change"
PLACES: Final = 6  # as the table: 0.000001 is 0.0001%
INSUFFICIENT_PRIVILEGE: Final = "42501"

router = APIRouter(prefix="/api/v1/accounts", tags=["risk"], dependencies=[Depends(rate_limit)])
OWNER_WRITE = [*CSRF, requires(Declaration.ACCOUNT_OWNER)]

NOT_FOUND: Final = ApiError(HTTPStatus.NOT_FOUND, "not_found", "Not found")
HALTED: Final = ApiError(
    HTTPStatus.CONFLICT,
    "halted",
    "A limit cannot be made looser while the account or platform is halted",
)
NOT_WAITING: Final = ApiError(
    HTTPStatus.CONFLICT, "not_waiting", "Only a change that is still waiting can be cancelled"
)

Fraction = Annotated[str, StringConstraints(pattern=r"^0\.[0-9]{1,18}$")]


class _Body(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class LimitsPayload(_Body):
    account_id: UUID
    risk_per_trade: Fraction
    daily_loss_limit: Fraction
    max_drawdown: Fraction


class LimitsChangedOut(BaseModel):
    result: Literal["set", "waiting"]
    effective_at: datetime


class LimitsCancelledOut(BaseModel):
    result: Literal["cancelled"]


def _value(payload: LimitsPayload, name: str) -> Decimal:
    value = Decimal(getattr(payload, name)).normalize()  # 0.0050000 is 0.005
    if not 0 < value <= APPROVED_CEILINGS[name] or value != round(value, PLACES):
        raise INVALID_PAYLOAD
    return value


async def _ask(conn: AsyncConnection, sql: str, params: dict[str, object]) -> tuple[object, ...]:
    try:
        await conn.execute(text("SET LOCAL lock_timeout = '2s'"))
        return tuple((await conn.execute(text(sql), params)).one())
    except DBAPIError as exc:
        state = getattr(exc.orig, "sqlstate", None)
        if state == LOCK_NOT_AVAILABLE:
            raise AUDIT_BUSY from None
        if state == INSUFFICIENT_PRIVILEGE:
            raise FORBIDDEN from None
        raise


@router.post("/{account_id}/risk-limits", response_model=LimitsChangedOut, dependencies=OWNER_WRITE)
async def change(account_id: UUID, body: StepUpBody, request: Request) -> JSONResponse:
    account_id = session_account(request, account_id)
    try:
        payload = LimitsPayload.model_validate(body.payload)
    except ValidationError:
        raise INVALID_PAYLOAD from None
    if payload.account_id != account_id:
        raise INVALID_PAYLOAD
    values = {
        "r": _value(payload, "risk_per_trade"),
        "d": _value(payload, "daily_loss_limit"),
        "m": _value(payload, "max_drawdown"),
    }
    step = await verify_step_up(request, ACTION, body.payload, body.step_up)
    authz = authz_of(request)
    actor = user_of(authz)
    async with account_tx(auth_service(request).engine, authz) as conn:
        result, effective_at = await _ask(
            conn,
            "SELECT result, effective_at FROM account_risk_limits_set(:u, :a, :r, :d, :m, :h)",
            {"u": actor, "a": account_id, "h": step.payload_hash.hex(), **values},
        )
        if result == "halted":
            await record_admin(
                conn, "account.risk_limits.refused", actor, account_id, reason="halted"
            )
    if result == "halted":
        raise HALTED
    out = LimitsChangedOut.model_validate({"result": result, "effective_at": effective_at})
    return JSONResponse(out.model_dump(mode="json"), headers=NO_STORE)


@router.post(
    "/{account_id}/risk-limits/{change_id}/cancel",
    response_model=LimitsCancelledOut,
    dependencies=OWNER_WRITE,
)
async def cancel(account_id: UUID, change_id: UUID, request: Request) -> JSONResponse:
    account_id = session_account(request, account_id)
    authz = authz_of(request)
    async with account_tx(auth_service(request).engine, authz) as conn:
        (result,) = await _ask(
            conn,
            "SELECT account_risk_limits_cancel(:u, :a, :c)",
            {"u": user_of(authz), "a": account_id, "c": change_id},
        )
    if result == "not_found":
        raise NOT_FOUND
    if result != "cancelled":
        raise NOT_WAITING
    out = LimitsCancelledOut(result="cancelled")
    return JSONResponse(out.model_dump(mode="json"), headers=NO_STORE)
