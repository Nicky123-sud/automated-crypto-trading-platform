"""A forgotten password: a one-time link from the platform owner (TD-54, #381), and the route that
uses it. A link the person asked for by email (S6-18, ``tradeapi.auth.forgot``) is used here too.

Owner decision, 25 Dec 2026:

- ``POST platform/users/{user_id}/password-reset`` (``platform_owner``, step-up
  ``platform.user.password_reset``, bound to the user id): answers the link once. The token has 256
  bits and is stored only as its HMAC; it works once and for 24 hours, and a new link replaces the
  earlier one. Refused for a platform owner, who has ``bootstrap_owner --reset``.
- ``POST auth/reset-password`` (``public``): token, email, new password and a fresh authenticator
  code. Every refusal (unknown, used, replaced or expired link, another email, a disabled user, a
  wrong code) is the same 400, under the same throttle as a sign-in. Five wrong codes end the link.
  A success ends every session and remembered device of the user and does not sign them in.

The platform owner never learns the new password. Tokens, emails, codes and passwords are never
logged or audited; audit rows carry ids and reasons only.
"""

from __future__ import annotations

import asyncio
import secrets
from dataclasses import dataclass
from datetime import datetime
from http import HTTPStatus
from typing import Final, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.ext.asyncio import AsyncConnection

from tradeapi.admin import store
from tradeapi.admin.routes import (
    NOT_FOUND,
    PLATFORM_OWNER_WRITE,
    TOKEN_BYTES,
    Email,
    payload_of,
)
from tradeapi.auth import audit, audit_cap
from tradeapi.auth import sessions as auth_store
from tradeapi.auth.crypto import normalise_email, reset_token_hash
from tradeapi.auth.passwords import MAX_PASSWORD_LENGTH, MIN_PASSWORD_LENGTH
from tradeapi.auth.routes import (
    CSRF,
    NO_STORE,
    PASSWORD_LEAKED,
    AuthService,
    Client,
    Service,
    audit_leaked,
    auth_service,
    check_throttle,
    check_totp,
    client_of,
    rate_limit,
    record_attempt,
    reuse,
)
from tradeapi.db import platform_tx
from tradeapi.errors import ApiError
from tradeapi.owner.stepup import INVALID_PAYLOAD, StepUpBody, authz_of, user_of, verify_step_up
from tradeapi.rbac import Declaration, requires

__all__ = ["RESET_REFUSED", "router"]

ACTION: Final = "platform.user.password_reset"
RESET_REFUSED: Final = ApiError(
    HTTPStatus.BAD_REQUEST, "invalid_reset", "This link cannot be used with these details"
)
OWNER_RESET: Final = ApiError(
    HTTPStatus.CONFLICT, "cannot_reset_owner", "A platform owner's password is not reset here"
)
# TD-70: otherwise two links in the same hands would replace a whole login within a day.
TOO_SOON: Final = ApiError(
    HTTPStatus.CONFLICT,
    "other_link_just_used",
    "This user used the other kind of link in the last 24 hours",
)
USER_NOT_ACTIVE: Final = ApiError(
    HTTPStatus.CONFLICT, "user_not_active", "The user is disabled or erased"
)


router = APIRouter(prefix="/api/v1", dependencies=[Depends(rate_limit)])


class _Body(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class ResetLinkPayload(_Body):
    user_id: UUID


class ResetLinkOut(BaseModel):
    user_id: UUID
    token: str
    reset_path: str
    expires_at: datetime


class ResetIn(_Body):
    token: str = Field(min_length=20, max_length=100)
    email: Email
    new_password: str = Field(min_length=MIN_PASSWORD_LENGTH, max_length=MAX_PASSWORD_LENGTH)
    code: str = Field(pattern=r"^[0-9]{6}$")


class ResetOut(BaseModel):
    status: Literal["changed"]
    next: Literal["login"]


@router.post(
    "/platform/users/{user_id}/password-reset",
    tags=["platform"],
    response_model=ResetLinkOut,
    status_code=HTTPStatus.CREATED,
    dependencies=PLATFORM_OWNER_WRITE,
)
async def create_reset_link(user_id: UUID, body: StepUpBody, request: Request) -> JSONResponse:
    if payload_of(ResetLinkPayload, body.payload).user_id != user_id:
        raise INVALID_PAYLOAD  # the step-up is bound to the payload, which must name this user
    await verify_step_up(request, ACTION, body.payload, body.step_up)
    service = auth_service(request)
    authz = authz_of(request)
    actor = user_of(authz)
    token = secrets.token_urlsafe(TOKEN_BYTES)
    hashed = reset_token_hash(service.secrets.auth_hmac_key_bytes, token)
    async with platform_tx(service.engine, authz) as conn:
        result, expires_at = await store.create_password_reset(conn, actor, user_id, hashed)
        if expires_at is not None:
            await store.record_admin(
                conn,
                "admin.user.password_reset_link",
                actor,
                None,
                target=str(user_id),
                expires_at=expires_at.isoformat(),
            )
    if result == "not_found":
        raise NOT_FOUND
    if result == "platform_owner":
        raise OWNER_RESET
    if result == "too_soon":
        raise TOO_SOON
    if expires_at is None:
        raise USER_NOT_ACTIVE
    out = ResetLinkOut(
        user_id=user_id,
        token=token,
        reset_path=f"/reset#token={token}",  # a fragment never reaches a server log
        expires_at=expires_at,
    )
    return JSONResponse(
        out.model_dump(mode="json"), status_code=HTTPStatus.CREATED, headers=NO_STORE
    )


@router.post(
    "/auth/reset-password",
    tags=["auth"],
    response_model=ResetOut,
    dependencies=[*CSRF, requires(Declaration.PUBLIC)],
)
async def reset_password(body: ResetIn, request: Request, service: Service) -> JSONResponse:
    email_h = service.email_hash(normalise_email(body.email))
    token_h = reset_token_hash(service.secrets.auth_hmac_key_bytes, body.token)

    async with service.engine.begin() as conn:
        known = await auth_store.user_by_email_hash(conn, email_h)
        known_id = known.id if known else None
        client = await client_of(conn, service, request, email_h, known_id)
        slowed = await check_throttle(conn, service.redis, client, known_id, "password_reset")
    if slowed is not None:
        raise slowed  # before Argon2, whatever the link and the email

    # Outside the transaction, and for every request: Argon2 needs no connection, and the time
    # taken does not tell a good link from a bad one.
    new_hash = await asyncio.to_thread(service.passwords.hash, body.new_password)

    async with service.engine.begin() as conn:
        link = await auth_store.password_reset_user(conn, token_h, email_h)
        reason, code = link.result, None
        if link.user_id is not None:
            await auth_store.act_as(conn, link.user_id)
            allowed = await auth_store.lock_user(conn, link.user_id)  # before any other lock
            user = await auth_store.user_by_id(conn, link.user_id) if allowed else None
            code = await check_totp(conn, service, user, body.code) if user else None
            if code != "ok":
                reason = "code"
        leaked = reason == "ok" and body.new_password in service.leaked
        if leaked:
            await conn.rollback()  # as if it had not been asked: the link and the code stay good
        elif link.user_id is not None and reason == "ok":
            ended = await auth_store.reset_password(conn, token_h, email_h, new_hash)
            if ended is None:  # another use came first: this one is rolled back whole
                raise RESET_REFUSED
            await record_attempt(conn, client, success=True)
            await audit.record(conn, "auth.password.reset", link.user_id, sessions_ended=ended)
        else:
            # Counted like a failed sign-in, and against the link if that was a good one.
            await record_attempt(conn, client, success=False)
            spent = link.user_id is not None and await auth_store.password_reset_failed(
                conn, token_h
            )
            await _audit_refusal(
                conn, service, client, _Refusal(link.user_id, reason, spent, reuse(code))
            )
    if leaked:
        await audit_leaked(service, link.user_id, "reset", str(link.user_id))
        raise PASSWORD_LEAKED
    if reason != "ok" or link.user_id is None:
        raise RESET_REFUSED
    service.password_changed(link.user_id)
    out = ResetOut(status="changed", next="login")
    return JSONResponse(out.model_dump(), headers=NO_STORE)


@dataclass(frozen=True)
class _Refusal:
    user_id: UUID | None  # only when the link and the email were right
    reason: str
    link_ended: bool
    reuse: dict[str, bool]


async def _audit_refusal(
    conn: AsyncConnection, service: AuthService, client: Client, refusal: _Refusal
) -> None:
    """The reason goes to the audit log only. TD-12: a refusal that names no user is written once
    per address per 15 minutes, for every reason alike; one with a good link is always written,
    because the link ends after five."""
    suppressed: int | None = 0
    if refusal.user_id is None:
        suppressed = await audit_cap.admit(
            service.redis, "auth.password.reset_refused", "refused", client.ip_h
        )
    if suppressed is None:
        return
    await audit.record(
        conn,
        "auth.password.reset_refused",
        refusal.user_id,
        reason=refusal.reason,
        **({"link_ended": True} if refusal.link_ended else {}),
        **refusal.reuse,
        **({"suppressed": suppressed} if suppressed else {}),
    )
