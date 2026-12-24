"""Starting capital, the floor ratchet and sweep confirmations (S4-03, #61; S4-13, #71).

Under ``/api/v1/capital``, with the per-client rate limit, the CSRF check and a hardware-key step-up
bound to the payload (S2-05):

- ``POST starting`` (``platform_owner``, step-up ``capital.starting.set``): sets an account's
  starting capital C0 **once**, with its label (``testnet`` or ``simulated``; never live). The floor
  starts at C0 x 0.90. A second attempt is refused (409 ``already_set``) and audited: changing C0
  is the capital-change procedure (S9-01).
- ``POST ratchet`` (``platform_owner``, step-up ``capital.ratchet.set``): enables or disables the
  upward-only floor ratchet (A45, off by default) with a fraction above 0 and at most 0.10. The
  floor already reached is never lowered, whatever the setting.
- ``GET sweeps`` (``account_viewer``, S4-13): the active account's latest sweep instructions, what
  the owner confirmed and the difference. Empty while the split ratio (O1) is undecided.
- ``POST sweeps/confirm`` (``account_owner``, step-up ``capital.sweep.confirm``): the owner states
  the USDT they moved **by hand** for the latest instruction, once. It records; it moves nothing,
  and no key that could move funds exists (A8, ADR-002).

Without C0 the risk service refuses every entry for the account. Nothing here places an order or
changes a risk limit (0.5%, 2%, 10% stay as approved).
"""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from http import HTTPStatus
from typing import Annotated, Final, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse
from pydantic import AfterValidator, BaseModel, ConfigDict, Field, StringConstraints

from tradeapi.admin import store as admin_store
from tradeapi.auth.routes import CSRF, NO_STORE, auth_service, rate_limit
from tradeapi.capital import store
from tradeapi.db import account_tx, platform_tx
from tradeapi.errors import ApiError
from tradeapi.owner.stepup import INVALID_PAYLOAD, StepUpBody, authz_of, user_of, verify_step_up
from tradeapi.rbac import Declaration, requires

__all__ = ["RATCHET_MAX", "router"]

RATCHET_MAX: Final = Decimal("0.10")  # A45
router = APIRouter(prefix="/api/v1/capital", tags=["capital"], dependencies=[Depends(rate_limit)])
OWNER_WRITE = [*CSRF, requires(Declaration.PLATFORM_OWNER)]

ALREADY_SET: Final = ApiError(
    HTTPStatus.CONFLICT,
    "already_set",
    "Starting capital is set once; changing it is the capital-change procedure",
)
NO_STARTING_CAPITAL: Final = ApiError(
    HTTPStatus.CONFLICT, "no_starting_capital", "Set the account's starting capital first"
)
NOT_FOUND: Final = ApiError(HTTPStatus.NOT_FOUND, "not_found", "Not found")


def _positive(value: str) -> str:
    if Decimal(value) <= 0:
        raise ValueError("must be above zero")
    return value


def _fraction(value: str) -> str:
    if not Decimal(0) < Decimal(value) <= RATCHET_MAX:
        raise ValueError("must be above 0 and at most 0.10")
    return value


# Plain decimal strings only (NEW-6): a JSON number is refused.
Amount = Annotated[
    str, StringConstraints(pattern=r"^\d{1,20}(\.\d{1,18})?$"), AfterValidator(_positive)
]
Fraction = Annotated[str, StringConstraints(pattern=r"^0(\.\d{1,18})?$"), AfterValidator(_fraction)]


class _Body(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class StartingPayload(_Body):
    account_id: UUID
    starting_capital: Amount
    label: Literal["testnet", "simulated"]


class RatchetPayload(_Body):
    account_id: UUID
    enabled: bool
    fraction: Fraction | None = None


class StartingOut(BaseModel):
    account_id: UUID
    starting_capital: str
    floor: str
    label: Literal["testnet", "simulated"]


class RatchetOut(BaseModel):
    account_id: UUID
    enabled: bool
    fraction: str | None


async def _refused(request: Request, account: UUID | None, reason: str) -> None:
    authz = authz_of(request)
    async with platform_tx(auth_service(request).engine, authz) as conn:
        await admin_store.record_admin(
            conn, "admin.capital.refused", user_of(authz), account, reason=reason
        )


@router.post("/starting", response_model=StartingOut, dependencies=OWNER_WRITE)
async def set_starting(body: StepUpBody, request: Request) -> JSONResponse:
    try:
        payload = StartingPayload.model_validate(body.payload)
    except ValueError:
        await _refused(request, None, "invalid_payload")
        raise INVALID_PAYLOAD from None
    await verify_step_up(request, "capital.starting.set", body.payload, body.step_up)
    authz = authz_of(request)
    amount = Decimal(payload.starting_capital)
    async with platform_tx(auth_service(request).engine, authz) as conn:
        result = await store.set_starting(
            conn, user_of(authz), payload.account_id, amount, payload.label
        )
    if result == store.NO_SUCH_ACCOUNT:
        raise NOT_FOUND
    if result != "set":
        await _refused(request, payload.account_id, "already_set")
        raise ALREADY_SET
    out = StartingOut(
        account_id=payload.account_id,
        starting_capital=format(amount, "f"),
        floor=format(amount * Decimal("0.90"), "f"),
        label=payload.label,
    )
    return JSONResponse(out.model_dump(mode="json"), headers=NO_STORE)


@router.post("/ratchet", response_model=RatchetOut, dependencies=OWNER_WRITE)
async def set_ratchet(body: StepUpBody, request: Request) -> JSONResponse:
    try:
        payload = RatchetPayload.model_validate(body.payload)
        if payload.enabled and payload.fraction is None:
            raise ValueError("an enabled ratchet needs a fraction")
    except ValueError:
        await _refused(request, None, "invalid_payload")
        raise INVALID_PAYLOAD from None
    await verify_step_up(request, "capital.ratchet.set", body.payload, body.step_up)
    authz = authz_of(request)
    fraction = None if payload.fraction is None else Decimal(payload.fraction)
    async with platform_tx(auth_service(request).engine, authz) as conn:
        result = await store.set_ratchet(
            conn, user_of(authz), payload.account_id, enabled=payload.enabled, fraction=fraction
        )
    if result != "set":
        await _refused(request, payload.account_id, "no_starting_capital")
        raise NO_STARTING_CAPITAL
    out = RatchetOut(
        account_id=payload.account_id, enabled=payload.enabled, fraction=payload.fraction
    )
    return JSONResponse(out.model_dump(mode="json"), headers=NO_STORE)


# S4-13 Part A: the sweep instruction and the owner's confirmation -------------------------------

SUPERSEDED: Final = ApiError(
    HTTPStatus.CONFLICT, "sweep_superseded", "A newer sweep instruction replaced this one"
)
ALREADY_CONFIRMED: Final = ApiError(
    HTTPStatus.CONFLICT, "sweep_already_confirmed", "This sweep instruction is already confirmed"
)
Moved = Annotated[
    str, StringConstraints(pattern=r"^\d{1,18}(\.\d{1,8})?$"), AfterValidator(_positive)
]


class SweepConfirmPayload(_Body):
    account_id: UUID
    instruction_id: Annotated[int, Field(strict=True, gt=0, lt=2**63)]
    amount_moved: Moved


class SweepConfirmOut(BaseModel):
    instruction_id: int
    instructed: str
    moved: str
    difference: str  # moved less instructed


class Sweep(BaseModel):
    instruction_id: int
    instructed_at: datetime
    period: str
    source: Literal["testnet", "simulated"]
    instructed: str
    confirmed_at: datetime | None
    moved: str | None
    difference: str | None


class SweepsOut(BaseModel):
    items: list[Sweep]


@router.get(
    "/sweeps", response_model=SweepsOut, dependencies=[requires(Declaration.ACCOUNT_VIEWER)]
)
async def sweeps(request: Request) -> JSONResponse:
    async with account_tx(auth_service(request).engine, authz_of(request)) as conn:
        rows = await store.sweeps(conn)
    out = SweepsOut(
        items=[
            Sweep(
                instruction_id=r.id,
                instructed_at=r.instructed_at,
                period=r.period,
                source=r.source,
                instructed=_plain(r.instructed),
                confirmed_at=r.confirmed_at,
                moved=None if r.moved is None else _plain(r.moved),
                difference=None if r.moved is None else _plain(r.moved - r.instructed),
            )
            for r in rows
        ]
    )
    return JSONResponse(out.model_dump(mode="json"), headers=NO_STORE)


@router.post(
    "/sweeps/confirm",
    response_model=SweepConfirmOut,
    dependencies=[*CSRF, requires(Declaration.ACCOUNT_OWNER)],
)
async def confirm_sweep(body: StepUpBody, request: Request) -> JSONResponse:
    try:
        payload = SweepConfirmPayload.model_validate(body.payload)
    except ValueError:
        raise INVALID_PAYLOAD from None
    authz = authz_of(request)
    if payload.account_id != authz.active_account_id:
        raise INVALID_PAYLOAD  # the account comes from the session; the payload must name it
    await verify_step_up(request, "capital.sweep.confirm", body.payload, body.step_up)
    moved = Decimal(payload.amount_moved)
    async with account_tx(auth_service(request).engine, authz) as conn:
        done = await store.confirm_sweep(
            conn, user_of(authz), payload.account_id, payload.instruction_id, moved
        )
    if done is None or done.result == "not_found":
        raise NOT_FOUND
    if done.result == "superseded":
        raise SUPERSEDED
    if done.result != "confirmed":
        raise ALREADY_CONFIRMED
    out = SweepConfirmOut(
        instruction_id=payload.instruction_id,
        instructed=_plain(done.instructed),
        moved=_plain(moved),
        difference=_plain(done.difference),
    )
    return JSONResponse(out.model_dump(mode="json"), headers=NO_STORE)


def _plain(value: Decimal) -> str:
    """A plain decimal string with at least two places and no trailing zeros after them."""
    text = format(value, "f")
    whole, _, fraction = text.partition(".")
    return f"{whole}.{fraction.rstrip('0').ljust(2, '0')}"
