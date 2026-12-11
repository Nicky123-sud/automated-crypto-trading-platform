"""Exchange key routes: the account owner submits, views the status of, or deletes their account's
**testnet** key (S2-14a, #111; A46 testnet only, A48 sealing under the owner's data key).

- ``PUT /api/v1/accounts/{account_id}/exchange-key`` (account owner, CSRF, hardware-key step-up
  ``account.exchange_key.put``). TD-15 item 1 (#184): an attempt counts against **5 per account
  per hour** only once its hardware-key step-up has succeeded, and before the exchange call
  (database counter; the sixth counted attempt in an hour is audited once, later ones are
  refused silently with the same 429). A failed step-up is not counted (the step-up rules
  throttle it), so a session without the hardware key cannot use up the owner's submissions.
  The step-up payload is ``{"account_id", "api_key_hint"}``: the
  account and the last 4 characters of the API key, which the owner sees and confirms. It never
  carries the secret (or any digest of the key), because step-up payload hashes are stored and
  audited. The key is checked on the Binance Spot Testnet only (``keys.check``); a refused key
  stores nothing and the refusal is audited with its reasons, never key material.
- ``GET`` (account owner): status only (present, venue, permissions as checked, when, and the last
  4 characters of the API key). Never the secret.
- ``DELETE`` (account owner, CSRF, step-up ``account.exchange_key.delete``): removes the key and
  halts the account (L2, persistent).

The account comes from the session; a path naming another account answers 404. Request bodies
of these routes are never logged, and no error echoes them. ``keys.execution`` (the only clear-text
read) is not imported here.
"""

from __future__ import annotations

import hmac
from datetime import UTC, datetime
from http import HTTPStatus
from typing import Any, Final, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from tradeapi.admin import store as admin_store
from tradeapi.auth import pii
from tradeapi.auth.routes import CSRF, NO_STORE, auth_service, rate_limit
from tradeapi.db import account_tx
from tradeapi.errors import ApiError
from tradeapi.keys import store
from tradeapi.keys.check import Checker, CheckResult, check_on_testnet
from tradeapi.keys.seal import ExchangeKey, key_hint, seal_key
from tradeapi.owner.stepup import INVALID_PAYLOAD, StepUpIn, authz_of, user_of, verify_step_up
from tradeapi.rbac import Declaration, requires

__all__ = ["SUBMISSION_LIMIT", "router"]

SUBMISSION_LIMIT: Final = 5  # per account per hour (ticket S2-14a)
KEY_PATTERN: Final = r"^[A-Za-z0-9]{16,128}$"

router = APIRouter(
    prefix="/api/v1/accounts", tags=["exchange keys"], dependencies=[Depends(rate_limit)]
)

NOT_FOUND: Final = ApiError(HTTPStatus.NOT_FOUND, "not_found", "Not found")
TOO_MANY_SUBMISSIONS: Final = ApiError(
    HTTPStatus.TOO_MANY_REQUESTS,
    "too_many_submissions",
    "Too many key submissions for this account; try again later",
    headers={"Retry-After": "3600"},
)
KEY_REFUSED_CODE: Final = "key_refused"
EXCHANGE_UNREACHABLE: Final = ApiError(
    HTTPStatus.BAD_GATEWAY, "exchange_unreachable", "The exchange could not check the key"
)
KEY_UNAVAILABLE: Final = ApiError(
    HTTPStatus.SERVICE_UNAVAILABLE, "key_unavailable", "The key could not be stored"
)


class _Body(BaseModel):
    model_config = ConfigDict(extra="forbid")


class PutPayload(_Body):
    """What the step-up binds: the account and the API key's last 4 characters (shown to the
    owner when confirming), never the secret or a digest of the key."""

    account_id: UUID
    api_key_hint: str = Field(pattern=r"^[A-Za-z0-9]{4}$")


class DeletePayload(_Body):
    account_id: UUID


class PutKeyIn(_Body):
    payload: dict[str, Any]
    step_up: StepUpIn | None = None
    api_key: str = Field(pattern=KEY_PATTERN, repr=False)
    secret: str = Field(pattern=KEY_PATTERN, repr=False)


class DeleteKeyIn(_Body):
    payload: dict[str, Any]
    step_up: StepUpIn | None = None


class KeyStatusOut(BaseModel):
    account_id: UUID
    present: bool
    source: Literal["testnet", "unavailable"]
    venue: str | None = None
    key_hint: str | None = None  # the last 4 characters of the API key
    permissions: dict[str, Any] | None = None
    checked_at: datetime | None = None


class KeyStoredOut(BaseModel):
    account_id: UUID
    result: Literal["created", "replaced"]
    key_hint: str
    checked_at: datetime


class KeyDeletedOut(BaseModel):
    account_id: UUID
    result: Literal["deleted", "absent"]
    halted: Literal[True] = True


def checker_of(request: Request) -> Checker:
    """The key checker: the testnet by default; tests replace it (``app.state.key_checker``)."""
    checker = getattr(request.app.state, "key_checker", None)
    return checker if checker is not None else check_on_testnet


def _session_account(request: Request, account_id: UUID) -> UUID:
    authz = authz_of(request)
    if account_id != authz.active_account_id:
        raise NOT_FOUND  # the account comes from the session; another account's key is not found
    return account_id


def _refused(reasons: tuple[str, ...]) -> ApiError:
    return ApiError(
        HTTPStatus.UNPROCESSABLE_ENTITY,
        KEY_REFUSED_CODE,
        "The key was refused: " + "; ".join(reasons),
    )


async def _count_submission(request: Request, account_id: UUID) -> None:
    """Count this attempt (committed on its own), and refuse past the hourly limit."""
    authz = authz_of(request)
    actor = user_of(authz)
    async with account_tx(auth_service(request).engine, authz) as conn:
        total = await store.note_submission(conn, actor, account_id)
        if total == SUBMISSION_LIMIT + 1:  # audited once per window
            await admin_store.record_admin(
                conn, "account.exchange_key.limited", actor, account_id, limit=SUBMISSION_LIMIT
            )
    if total > SUBMISSION_LIMIT:
        raise TOO_MANY_SUBMISSIONS


@router.get(
    "/{account_id}/exchange-key",
    response_model=KeyStatusOut,
    dependencies=[requires(Declaration.ACCOUNT_OWNER)],
)
async def key_status(account_id: UUID, request: Request) -> JSONResponse:
    account_id = _session_account(request, account_id)
    authz = authz_of(request)
    async with account_tx(auth_service(request).engine, authz) as conn:
        status = await store.key_status(conn, user_of(authz), account_id)
    if status is None or not status.readable:
        out = KeyStatusOut(account_id=account_id, present=False, source="unavailable")
    else:
        out = KeyStatusOut(
            account_id=account_id,
            present=True,
            source="testnet",
            venue=status.venue,
            key_hint=status.key_hint,
            permissions=dict(status.permissions),
            checked_at=status.checked_at,
        )
    return JSONResponse(out.model_dump(mode="json"), headers=NO_STORE)


@router.put(
    "/{account_id}/exchange-key",
    response_model=KeyStoredOut,
    dependencies=[*CSRF, requires(Declaration.ACCOUNT_OWNER)],
)
async def put_key(account_id: UUID, body: PutKeyIn, request: Request) -> JSONResponse:
    account_id = _session_account(request, account_id)
    try:
        payload = PutPayload.model_validate(body.payload)
    except ValidationError:
        raise INVALID_PAYLOAD from None
    hint = key_hint(body.api_key)
    if payload.account_id != account_id or not hmac.compare_digest(payload.api_key_hint, hint):
        raise INVALID_PAYLOAD
    await verify_step_up(request, "account.exchange_key.put", body.payload, body.step_up)
    await _count_submission(request, account_id)  # TD-15: after the step-up, before the exchange

    key = ExchangeKey(body.api_key, body.secret)
    result: CheckResult = await checker_of(request)(key)
    authz = authz_of(request)
    actor = user_of(authz)
    service = auth_service(request)
    if result.outcome != "accepted":
        async with account_tx(service.engine, authz) as conn:
            await admin_store.record_admin(
                conn,
                "account.exchange_key.refused",
                actor,
                account_id,
                outcome=result.outcome,
                reasons="; ".join(result.reasons) or None,
            )
        if result.outcome == "unreachable":
            raise EXCHANGE_UNREACHABLE
        raise _refused(result.reasons)

    checked_at = datetime.now(UTC)
    async with account_tx(service.engine, authz) as conn:
        wrapped = await store.owner_data_key(conn, actor)
        try:
            dek = pii.unwrap(service.secrets.pii_kek_bytes, actor, wrapped)
        except pii.PiiError:
            raise KEY_UNAVAILABLE from None
        sealed = seal_key(dek, account_id, actor, key)
        outcome = await store.put_key(
            conn,
            actor,
            account_id,
            key_hint=key_hint(key.api_key),
            sealed=sealed,
            permissions=result.permissions or {},
            checked_at=checked_at,
        )
        await admin_store.record_admin(
            conn, "account.exchange_key.stored", actor, account_id, result=outcome
        )
    out = KeyStoredOut(
        account_id=account_id,
        result="created" if outcome == "created" else "replaced",
        key_hint=key_hint(key.api_key),
        checked_at=checked_at,
    )
    return JSONResponse(out.model_dump(mode="json"), headers=NO_STORE)


@router.delete(
    "/{account_id}/exchange-key",
    response_model=KeyDeletedOut,
    dependencies=[*CSRF, requires(Declaration.ACCOUNT_OWNER)],
)
async def delete_key(account_id: UUID, body: DeleteKeyIn, request: Request) -> JSONResponse:
    account_id = _session_account(request, account_id)
    try:
        payload = DeletePayload.model_validate(body.payload)
    except ValidationError:
        raise INVALID_PAYLOAD from None
    if payload.account_id != account_id:
        raise INVALID_PAYLOAD
    await verify_step_up(request, "account.exchange_key.delete", body.payload, body.step_up)
    authz = authz_of(request)
    actor = user_of(authz)
    async with account_tx(auth_service(request).engine, authz) as conn:
        outcome = await store.delete_key(conn, actor, account_id)
        await admin_store.record_admin(
            conn, "account.exchange_key.deleted", actor, account_id, result=outcome
        )
    out = KeyDeletedOut(
        account_id=account_id, result="deleted" if outcome == "deleted" else "absent"
    )
    return JSONResponse(out.model_dump(mode="json"), headers=NO_STORE)
