"""Strategy configuration routes, API only (S3-09a, #55; FR-11, FR-32; the form is S3-09b).

Under ``/api/v1``, per account (ADR-012: the account comes from the session), with the per-client
rate limit and, on every write, the CSRF check:

- ``GET strategies`` (``account_viewer``): every configuration of the account with its approval
  state, and the one in force per strategy. States: ``proposed``, ``pending`` (approved, not yet in
  force), ``effective`` (in force), ``superseded`` (a newer approval was made while it was pending;
  it never takes effect), ``cancelled``, ``withdrawn``, ``inactive`` (no longer, or
  never, in force: replaced, or void at expiry because what it was compared with is no longer in
  force) and ``invalid`` (in force by the database but failing today's validation: treated
  as cash, fail closed).
- ``POST strategies/{strategy}/configs`` (``account_owner``): propose ``{pairs, allocation,
  params, timeframe}``. The server validates it (A30 pairs only, Decimal strings, no risk limits,
  one of the five candle sizes), computes
  ``risk_increasing`` against the configuration in force (a client flag is refused) and the
  canonical ``config_hash``.
- ``POST configs/{config_id}/approve`` (``account_owner``, step-up ``strategy_config.approve``
  bound to ``{config_id, config_hash}``): the hash must be the stored one. The stored
  configuration is validated again under today's rules, and the database decides again whether
  it increases risk, against the configuration in force at approval (never only the proposal's
  flag), so a stale proposal cannot skip the delay. A risk increase takes effect 24 hours after
  approval (UTC, database clock) and is refused while the account or the platform is halted; a
  decrease takes effect at once. Approving supersedes every other pending approval of the strategy
  (an audit row each, ``account.strategy_config.superseded``); a superseded configuration cannot
  be approved again (409 ``config_superseded``): propose it again, with the full delay if it is an
  increase. "In force" has one definition, the database's ``strategy_config_in_force``.
  ``tests`` names the passed strategy tests (record id and hash) that this approval makes count
  (S4-28, ADR-019): the same security-key press covers them, and the database checks that each is a
  pass of exactly this strategy, candle size, settings and pair that no later test ended. If one is
  not, nothing is approved (409 ``test_does_not_count``). Without one the configuration can still
  be approved, and the permission gate refuses its entries.
- ``POST configs/{config_id}/cancel`` (``account_owner``): cancels an approval that is not yet in
  force; once in force, a new decreasing configuration replaces it at once.
- ``POST configs/{config_id}/withdraw`` (``account_owner``, step-up ``strategy_config.withdraw``
  bound to ``{config_id}``; TD-48): ends the configuration in force at once, also while halted,
  because it only lowers risk. The strategy is then in cash: no earlier configuration comes back,
  and an approval still pending is cancelled with it.

Every action and every refusal is audited (``account.strategy_config.*``, the audit row last,
TD-06). Nothing here starts trading: the engine loader runs only configurations in force, and
every entry still needs a risk approval.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from datetime import datetime
from http import HTTPStatus
from typing import Any, Final, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field, ValidationError
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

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
HALTED: Final = ApiError(
    HTTPStatus.CONFLICT,
    "halted",
    "A risk-increasing configuration cannot be approved while the account or platform is halted",
)
CONFIG_INVALID: Final = ApiError(
    HTTPStatus.CONFLICT, "config_invalid", "The stored configuration no longer passes validation"
)
SUPERSEDED: Final = ApiError(
    HTTPStatus.CONFLICT,
    "config_superseded",
    "A newer approval superseded this configuration; propose it again",
)
TEST_DOES_NOT_COUNT: Final = ApiError(
    HTTPStatus.CONFLICT,
    "test_does_not_count",
    "A strategy test named here does not count for this configuration; nothing was approved",
)
# The answers of ``strategy_config_approve`` that approve nothing.
REFUSALS: Final = {
    "not_found": NOT_FOUND,
    "hash_mismatch": HASH_MISMATCH,
    "halted": HALTED,
    "superseded": SUPERSEDED,
}
NO_ACCOUNT: Final = ApiError(
    HTTPStatus.FORBIDDEN, "no_active_account", "This session has no active account"
)
NOT_CANCELLABLE: Final = ApiError(
    HTTPStatus.CONFLICT,
    "not_cancellable",
    "Only an approval that is not yet in force can be cancelled",
)

NOT_IN_FORCE: Final = ApiError(
    HTTPStatus.CONFLICT, "not_in_force", "Only the configuration in force can be withdrawn"
)


class _Body(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class ProposeIn(_Body):
    """No ``risk_increasing`` field: the server computes it (an extra field is refused)."""

    pairs: list[str] = Field(min_length=1, max_length=3)
    allocation: str = Field(max_length=40)
    params: dict[str, str] = Field(default_factory=dict)
    timeframe: str = Field(max_length=10)


class WithdrawPayload(_Body):
    config_id: UUID


class ApprovePayload(_Body):
    config_id: UUID
    config_hash: str = Field(pattern=r"^[0-9a-f]{64}$")
    tests: list[TestIn] = Field(default_factory=list, max_length=3)


class TestIn(_Body):
    __test__ = False

    record_id: UUID
    record_hash: str = Field(pattern=r"^[0-9a-f]{64}$")


class TestOut(BaseModel):
    """The newest strategy test of these settings for one pair, or the one the approval names."""

    __test__ = False

    record_id: UUID
    record_hash: str
    pair: str
    verdict: Literal["pass", "fail"]
    trades: int
    expected_edge: str | None  # the average result per test trade before costs, as a fraction
    created_at: datetime
    stands: bool  # a pass that no later test of the same strategy ended
    approved: bool  # the approval names it, so it counts for the permission gate


class ConfigOut(BaseModel):
    config_id: UUID
    strategy: str
    version: int
    pairs: list[str]
    allocation: str
    params: dict[str, str]
    timeframe: str  # read as 5m when proposed before TD-49
    risk_increasing: bool
    config_hash: str
    state: Literal[
        "proposed",
        "pending",
        "effective",
        "superseded",
        "cancelled",
        "withdrawn",
        "inactive",
        "invalid",
    ]
    created_at: datetime
    approved_at: datetime | None
    effective_at: datetime | None
    cancelled_at: datetime | None
    superseded_at: datetime | None
    superseded_by: UUID | None
    withdrawn_at: datetime | None
    tests: list[TestOut]  # one per pair that has one, in the order of the pairs' names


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
    risk_increasing: bool  # decided at approval, against the configuration in force then


class CancelledOut(BaseModel):
    config_id: UUID
    result: Literal["cancelled"]


class WithdrawnOut(BaseModel):
    config_id: UUID
    withdrawn_at: datetime
    cancelled: list[UUID]  # approvals that were still pending


def _text(value: Any) -> str:
    return format(value.normalize(), "f")


def _account_of(authz: Any) -> UUID:
    """The session's active account; refuse (403) rather than assume one exists."""
    account = authz.active_account_id
    if not isinstance(account, UUID):
        raise NO_ACCOUNT
    return account


def _revalidate(row: store.ConfigRow) -> None:
    """Run today's validation on the stored configuration; ConfigError if it no longer passes."""
    content(
        list(row.pairs),
        format(row.allocation, "f"),
        {key: format(value, "f") for key, value in row.params.items()},
        row.timeframe,
    )


def _valid(row: store.ConfigRow) -> bool:
    try:
        _revalidate(row)
    except ConfigError:
        return False
    return True


async def _in_force(conn: Any, strategy: str) -> store.ConfigRow | None:
    """The configuration in force, or None (cash) if there is none or it no longer validates.

    Fail closed: an invalid configuration in force is never used as the comparison baseline
    (every proposal is then an increase) and is never reported as in force.
    """
    current = await store.effective(conn, strategy)
    return current if current is not None and _valid(current) else None


def _state(  # noqa: PLR0911 - one return per state
    row: store.ConfigRow, in_force: dict[str, UUID], db_in_force: set[UUID], now: datetime
) -> str:
    if row.approved_at is None:
        return "proposed"
    if row.cancelled_at is not None:
        return "cancelled"
    if row.superseded_at is not None:
        return "superseded"
    if row.withdrawn_at is not None:
        return "withdrawn"
    if in_force.get(row.strategy) == row.id:
        return "effective"
    if row.id in db_in_force:
        return "invalid"
    if row.effective_at is not None and row.effective_at > now:
        return "pending"
    return "inactive"


def _out(row: store.ConfigRow, state: str, tests: Sequence[store.TestRow]) -> ConfigOut:
    return ConfigOut(
        config_id=row.id,
        strategy=row.strategy,
        version=row.version,
        pairs=list(row.pairs),
        allocation=_text(row.allocation),
        params={k: _text(v) for k, v in row.params.items()},
        timeframe=row.content.candle_size,
        risk_increasing=row.risk_increasing,
        config_hash=row.config_hash,
        state=state,  # type: ignore[arg-type]
        created_at=row.created_at,
        approved_at=row.approved_at,
        effective_at=row.effective_at,
        cancelled_at=row.cancelled_at,
        superseded_at=row.superseded_at,
        superseded_by=row.superseded_by,
        withdrawn_at=row.withdrawn_at,
        tests=[
            TestOut(
                record_id=t.record_id,
                record_hash=t.record_hash,
                pair=t.pair,
                verdict=t.verdict,  # type: ignore[arg-type]
                trades=t.trades,
                expected_edge=None if t.expected_edge is None else _text(t.expected_edge),
                created_at=t.created_at,
                stands=t.stands,
                approved=t.approved,
            )
            for t in tests
        ],
    )


@router.get(
    "/strategies", response_model=ListOut, dependencies=[requires(Declaration.ACCOUNT_VIEWER)]
)
async def list_strategies(request: Request) -> JSONResponse:
    authz = authz_of(request)
    async with account_tx(auth_service(request).engine, authz) as conn:
        rows = await store.list_configs(conn)
        tests = await store.tests(conn)
        now = (await conn.execute(_NOW)).scalar_one()
        in_force: dict[str, UUID] = {}
        db_in_force: set[UUID] = set()
        for strategy in sorted({r.strategy for r in rows}):
            current = await store.effective(conn, strategy)
            if current is None:
                continue
            db_in_force.add(current.id)
            if _valid(current):
                in_force[strategy] = current.id
    out = ListOut(
        configs=[_out(r, _state(r, in_force, db_in_force, now), tests.get(r.id, ())) for r in rows],
        in_force=in_force,
    )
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
    account = _account_of(authz)
    try:
        if not _STRATEGY_RE.match(strategy):
            raise ConfigError("strategy must be snake_case")
        body = ProposeIn.model_validate(await request.json())
        proposed = content(body.pairs, body.allocation, body.params, body.timeframe)
    except (ConfigError, ValidationError, ValueError) as exc:
        reason = str(exc) if isinstance(exc, ConfigError) else "invalid_payload"
        async with account_tx(auth_service(request).engine, authz) as conn:
            await admin_store.record_admin(
                conn, "account.strategy_config.refused", actor, account, reason=reason[:200]
            )
        raise ApiError(HTTPStatus.UNPROCESSABLE_ENTITY, "invalid_config", reason[:200]) from None
    digest = config_hash(strategy, proposed)
    async with account_tx(auth_service(request).engine, authz) as conn:
        current = await _in_force(conn, strategy)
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


async def _refused(engine: AsyncEngine, authz: Any, config: UUID, **details: str) -> None:
    """Audit a refusal in a transaction of its own, so that it stays when the other rolls back."""
    async with account_tx(engine, authz) as conn:
        await admin_store.record_admin(
            conn,
            "account.strategy_config.refused",
            user_of(authz),
            _account_of(authz),
            config=str(config),
            **details,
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
    account = _account_of(authz)
    engine = auth_service(request).engine
    async with account_tx(engine, authz) as conn:
        stored = await store.by_id(conn, config_id)
    invalid = None
    try:
        if stored is not None:
            _revalidate(stored)
    except ConfigError as exc:
        invalid = str(exc)[:200]
    if invalid is not None:
        # The content never changes: no role can UPDATE strategy_configs, and the approval re-checks
        # the hash.
        await _refused(engine, authz, config_id, result="config_invalid", reason=invalid)
        raise CONFIG_INVALID
    try:
        async with account_tx(engine, authz) as conn:
            decided = await store.approve(
                conn,
                actor,
                account,
                config_id,
                digest=payload.config_hash,
                assertion=step.payload_hash.hex(),
            )
            if (
                decided.result == "approved"
                and payload.tests
                and not await store.bind_tests(
                    conn,
                    actor,
                    account,
                    config_id,
                    [(t.record_id, t.record_hash) for t in payload.tests],
                    assertion=step.payload_hash.hex(),
                )
            ):
                raise TEST_DOES_NOT_COUNT  # rolls the approval back
            for replaced in decided.superseded:
                await admin_store.record_admin(
                    conn,
                    "account.strategy_config.superseded",
                    actor,
                    account,
                    config=str(replaced),
                    superseded_by=str(config_id),
                )
            await admin_store.record_admin(
                conn,
                "account.strategy_config.approved"
                if decided.result == "approved"
                else "account.strategy_config.refused",
                actor,
                account,
                config=str(config_id),
                result=decided.result,
                risk_increasing=decided.risk_increasing,
                effective_at=None
                if decided.effective_at is None
                else decided.effective_at.isoformat(),
                strategy_tests=",".join(str(t.record_id) for t in payload.tests) or None,
            )
    except ApiError as error:
        if error is TEST_DOES_NOT_COUNT:
            await _refused(engine, authz, config_id, result=error.code)
        raise
    if decided.result in REFUSALS:
        raise REFUSALS[decided.result]
    if (
        decided.result != "approved"
        or decided.approved_at is None
        or decided.effective_at is None
        or decided.risk_increasing is None
    ):
        raise ALREADY_APPROVED
    out = ApprovedOut(
        config_id=config_id,
        approved_at=decided.approved_at,
        effective_at=decided.effective_at,
        risk_increasing=decided.risk_increasing,
    )
    return JSONResponse(out.model_dump(mode="json"), headers=NO_STORE)


@router.post("/configs/{config_id}/cancel", response_model=CancelledOut, dependencies=OWNER_WRITE)
async def cancel(config_id: UUID, request: Request) -> JSONResponse:
    authz = authz_of(request)
    actor = user_of(authz)
    account = _account_of(authz)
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


@router.post("/configs/{config_id}/withdraw", response_model=WithdrawnOut, dependencies=OWNER_WRITE)
async def withdraw(config_id: UUID, body: StepUpBody, request: Request) -> JSONResponse:
    try:
        payload = WithdrawPayload.model_validate(body.payload)
    except ValidationError:
        raise INVALID_PAYLOAD from None
    if payload.config_id != config_id:
        raise INVALID_PAYLOAD
    step = await verify_step_up(request, "strategy_config.withdraw", body.payload, body.step_up)
    authz = authz_of(request)
    actor = user_of(authz)
    account = _account_of(authz)
    async with account_tx(auth_service(request).engine, authz) as conn:
        done = await store.withdraw(
            conn, actor, account, config_id, assertion=step.payload_hash.hex()
        )
        for pending in done.cancelled:
            await admin_store.record_admin(
                conn,
                "account.strategy_config.cancelled",
                actor,
                account,
                config=str(pending),
                result="withdrawn_with",
                withdrawn=str(config_id),
            )
        await admin_store.record_admin(
            conn,
            "account.strategy_config.withdrawn"
            if done.result == "withdrawn"
            else "account.strategy_config.refused",
            actor,
            account,
            config=str(config_id),
            result=done.result,
        )
    if done.result == "not_found":
        raise NOT_FOUND
    if done.result != "withdrawn" or done.withdrawn_at is None:
        raise NOT_IN_FORCE
    out = WithdrawnOut(
        config_id=config_id, withdrawn_at=done.withdrawn_at, cancelled=list(done.cancelled)
    )
    return JSONResponse(out.model_dump(mode="json"), headers=NO_STORE)
