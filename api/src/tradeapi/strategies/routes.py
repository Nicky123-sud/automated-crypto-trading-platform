"""Strategy configuration routes, API only (S3-09a, #55; FR-11, FR-32; the form is S3-09b).

Under ``/api/v1``, per account (ADR-012: the account comes from the session), with the per-client
rate limit and, on every write, the CSRF check:

- ``GET strategies`` (``account_viewer``): every configuration of the account with its approval
  state, and the one in force per strategy.
- ``POST strategies/{strategy}/configs`` (``account_owner``): propose ``{pairs, allocation,
  params}``. The server validates it (A30 pairs only, Decimal strings, no risk limits), computes
  ``risk_increasing`` against the configuration in force (a client flag is refused) and the
  canonical ``config_hash``.
- ``POST configs/{config_id}/approve`` (``account_owner``, step-up ``strategy_config.approve``
  bound to ``{config_id, config_hash}``): the hash must be the stored one. A risk increase takes
  effect 24 hours after approval (UTC, database clock); a decrease at once.
- ``POST configs/{config_id}/cancel`` (``account_owner``): cancels an approval that is not yet in
  force; once in force, a new decreasing configuration replaces it at once.

Every action and every refusal is audited (``account.strategy_config.*``, the audit row last,
TD-06). Nothing here starts trading: the engine loader runs only configurations in force, and
every entry still needs a risk approval.
"""

from __future__ import annotations

import re
from datetime import datetime
from http import HTTPStatus
from typing import Any, Final, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field, ValidationError
from sqlalchemy import text

from tradeapi.admin import store as admin_store
from tradeapi.auth.routes import CSRF, NO_STORE, auth_service, rate_limit
from tradeapi.db import account_tx
from tradeapi.errors import ApiError
from tradeapi.owner.stepup import INVALID_PAYLOAD, StepUpBody, authz_of, user_of, verify_step_up
from tradeapi.rbac import Declaration, requires
from tradeapi.strategies import store
from tradeapi.strategies.classify import ConfigError, config_hash, content, risk_increasing

__all__ = ["DELAY_HOURS", "router"]

DELAY_HOURS: Final = 24  # computed by the database function; stated here for the docs
STRATEGY: Final = r"^[a-z][a-z0-9_]{0,63}$"
_STRATEGY_RE: Final = re.compile(STRATEGY)
_NOW: Final = text("SELECT now()")

router = APIRouter(prefix="/api/v1", tags=["strategies"], dependencies=[Depends(rate_limit)])
OWNER_WRITE = [*CSRF, requires(Declaration.ACCOUNT_OWNER)]

NOT_FOUND: Final = ApiError(HTTPStatus.NOT_FOUND, "not_found", "Not found")
HASH_MISMATCH: Final = ApiError(
    HTTPStatus.CONFLICT, "config_changed", "The configuration is not the one confirmed"
)
ALREADY_APPROVED: Final = ApiError(
    HTTPStatus.CONFLICT, "already_approved", "This configuration is already approved"
)
NOT_CANCELLABLE: Final = ApiError(
    HTTPStatus.CONFLICT,
    "not_cancellable",
    "Only an approval that is not yet in force can be cancelled",
)


class _Body(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class ProposeIn(_Body):
    """No ``risk_increasing`` field: the server computes it (an extra field is refused)."""

    pairs: list[str] = Field(min_length=1, max_length=3)
    allocation: str = Field(max_length=40)
    params: dict[str, str] = Field(default_factory=dict)


class ApprovePayload(_Body):
    config_id: UUID
    config_hash: str = Field(pattern=r"^[0-9a-f]{64}$")


class ConfigOut(BaseModel):
    config_id: UUID
    strategy: str
    version: int
    pairs: list[str]
    allocation: str
    params: dict[str, str]
    risk_increasing: bool
    config_hash: str
    state: Literal["proposed", "pending", "effective", "superseded", "cancelled"]
    created_at: datetime
    approved_at: datetime | None
    effective_at: datetime | None
    cancelled_at: datetime | None


class ListOut(BaseModel):
    configs: list[ConfigOut]
    in_force: dict[str, UUID]  # strategy -> configuration in force; absent means cash


class ProposedOut(BaseModel):
    config_id: UUID
    version: int
    risk_increasing: bool
    config_hash: str
    takes_effect: Literal["24 hours after approval", "on approval"]


class ApprovedOut(BaseModel):
    config_id: UUID
    approved_at: datetime
    effective_at: datetime


class CancelledOut(BaseModel):
    config_id: UUID
    result: Literal["cancelled"]


def _text(value: Any) -> str:
    return format(value.normalize(), "f")


def _state(row: store.ConfigRow, in_force: dict[str, UUID], now: datetime) -> str:
    if row.approved_at is None:
        return "proposed"
    if row.cancelled_at is not None:
        return "cancelled"
    if in_force.get(row.strategy) == row.id:
        return "effective"
    if row.effective_at is not None and row.effective_at > now:
        return "pending"
    return "superseded"


def _out(row: store.ConfigRow, state: str) -> ConfigOut:
    return ConfigOut(
        config_id=row.id,
        strategy=row.strategy,
        version=row.version,
        pairs=list(row.pairs),
        allocation=_text(row.allocation),
        params={k: _text(v) for k, v in row.params.items()},
        risk_increasing=row.risk_increasing,
        config_hash=row.config_hash,
        state=state,  # type: ignore[arg-type]
        created_at=row.created_at,
        approved_at=row.approved_at,
        effective_at=row.effective_at,
        cancelled_at=row.cancelled_at,
    )


@router.get(
    "/strategies", response_model=ListOut, dependencies=[requires(Declaration.ACCOUNT_VIEWER)]
)
async def list_strategies(request: Request) -> JSONResponse:
    authz = authz_of(request)
    async with account_tx(auth_service(request).engine, authz) as conn:
        rows = await store.list_configs(conn)
        now = (await conn.execute(_NOW)).scalar_one()
        in_force: dict[str, UUID] = {}
        for strategy in sorted({r.strategy for r in rows}):
            current = await store.effective(conn, strategy)
            if current is not None:
                in_force[strategy] = current.id
    out = ListOut(configs=[_out(r, _state(r, in_force, now)) for r in rows], in_force=in_force)
    return JSONResponse(out.model_dump(mode="json"), headers=NO_STORE)


@router.post(
    "/strategies/{strategy}/configs",
    response_model=ProposedOut,
    status_code=HTTPStatus.CREATED,
    dependencies=OWNER_WRITE,
)
async def propose(strategy: str, request: Request) -> JSONResponse:
    authz = authz_of(request)
    actor = user_of(authz)
    account = authz.active_account_id
    assert account is not None  # noqa: S101 - account_owner always has an active account
    try:
        if not _STRATEGY_RE.match(strategy):
            raise ConfigError("strategy must be snake_case")
        body = ProposeIn.model_validate(await request.json())
        proposed = content(body.pairs, body.allocation, body.params)
    except (ConfigError, ValidationError, ValueError) as exc:
        reason = str(exc) if isinstance(exc, ConfigError) else "invalid_payload"
        async with account_tx(auth_service(request).engine, authz) as conn:
            await admin_store.record_admin(
                conn, "account.strategy_config.refused", actor, account, reason=reason[:200]
            )
        raise ApiError(HTTPStatus.UNPROCESSABLE_ENTITY, "invalid_config", reason[:200]) from None
    digest = config_hash(strategy, proposed)
    async with account_tx(auth_service(request).engine, authz) as conn:
        current = await store.effective(conn, strategy)
        increasing = risk_increasing(proposed, None if current is None else current.content)
        config_id, version = await store.propose(
            conn, actor, account, strategy, proposed, increasing=increasing, digest=digest
        )
        await admin_store.record_admin(
            conn,
            "account.strategy_config.proposed",
            actor,
            account,
            config=str(config_id),
            strategy=strategy,
            version=version,
            risk_increasing=increasing,
            config_hash=digest,
        )
    out = ProposedOut(
        config_id=config_id,
        version=version,
        risk_increasing=increasing,
        config_hash=digest,
        takes_effect="24 hours after approval" if increasing else "on approval",
    )
    return JSONResponse(
        out.model_dump(mode="json"), status_code=HTTPStatus.CREATED, headers=NO_STORE
    )


@router.post("/configs/{config_id}/approve", response_model=ApprovedOut, dependencies=OWNER_WRITE)
async def approve(config_id: UUID, body: StepUpBody, request: Request) -> JSONResponse:
    try:
        payload = ApprovePayload.model_validate(body.payload)
    except ValidationError:
        raise INVALID_PAYLOAD from None
    if payload.config_id != config_id:
        raise INVALID_PAYLOAD  # the step-up is bound to the payload, which must name this config
    step = await verify_step_up(request, "strategy_config.approve", body.payload, body.step_up)
    authz = authz_of(request)
    actor = user_of(authz)
    account = authz.active_account_id
    assert account is not None  # noqa: S101
    async with account_tx(auth_service(request).engine, authz) as conn:
        result, approved_at, effective_at = await store.approve(
            conn,
            actor,
            account,
            config_id,
            digest=payload.config_hash,
            assertion=step.payload_hash.hex(),
        )
        await admin_store.record_admin(
            conn,
            "account.strategy_config.approved"
            if result == "approved"
            else "account.strategy_config.refused",
            actor,
            account,
            config=str(config_id),
            result=result,
            effective_at=None if effective_at is None else effective_at.isoformat(),
        )
    if result == "not_found":
        raise NOT_FOUND
    if result == "hash_mismatch":
        raise HASH_MISMATCH
    if result != "approved" or approved_at is None or effective_at is None:
        raise ALREADY_APPROVED
    out = ApprovedOut(config_id=config_id, approved_at=approved_at, effective_at=effective_at)
    return JSONResponse(out.model_dump(mode="json"), headers=NO_STORE)


@router.post("/configs/{config_id}/cancel", response_model=CancelledOut, dependencies=OWNER_WRITE)
async def cancel(config_id: UUID, request: Request) -> JSONResponse:
    authz = authz_of(request)
    actor = user_of(authz)
    account = authz.active_account_id
    assert account is not None  # noqa: S101
    async with account_tx(auth_service(request).engine, authz) as conn:
        result = await store.cancel(conn, actor, account, config_id)
        await admin_store.record_admin(
            conn,
            "account.strategy_config.cancelled"
            if result == "cancelled"
            else "account.strategy_config.refused",
            actor,
            account,
            config=str(config_id),
            result=result,
        )
    if result == "not_found":
        raise NOT_FOUND
    if result != "cancelled":
        raise NOT_CANCELLABLE
    out = CancelledOut(config_id=config_id, result="cancelled")
    return JSONResponse(out.model_dump(mode="json"), headers=NO_STORE)
