"""A lost authenticator: a one-time link from the platform owner (TD-70, #450, A77).

Owner decisions, 28 Dec 2026:

- ``POST platform/users/{user_id}/authenticator-reset`` (``platform_owner``, step-up
  ``platform.user.totp_reset``, bound to the user id): answers the link once. The token has 256
  bits and is stored only as its HMAC; it works once and for one hour, and a new link replaces the
  earlier one. Refused for a platform owner, who has ``bootstrap_owner --reset``.
- ``POST auth/authenticator-reset/start`` (``public``): token, email and current password. If the
  login has an active security key the first answer is a challenge for it, and the same request
  with the key's answer follows. Only then does the answer carry the new authenticator secret.
- ``POST auth/authenticator-reset/confirm`` (``public``): token, email, password and a code from
  the new app. Until this succeeds the old authenticator keeps working and nothing is replaced. A
  success ends every session and remembered device of the user and does not sign them in.

Every refusal of the two public routes (unknown, used, replaced or expired link, another email, a
wrong password, key or code, a disabled user) is the same 400 after the same Argon2 work, under
the same throttle as a sign-in. The fifth wrong try ends the link.

The challenge lives in the link's own row, never in ``webauthn_challenges``: nothing else can use
it, and no other challenge is good here. The key rule is checked by the database as well (0046).
A password link (TD-54) and this one never exist together, nor within 24 hours of a use.

Tokens, emails, codes, passwords and secrets are never logged or audited.
"""

from __future__ import annotations

import asyncio
import secrets
from dataclasses import dataclass
from datetime import datetime
from http import HTTPStatus
from typing import Any, Final, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.ext.asyncio import AsyncConnection

from tradeapi.admin import store
from tradeapi.admin.password_reset import TOO_SOON
from tradeapi.admin.routes import (
    NOT_FOUND,
    PLATFORM_OWNER_WRITE,
    TOKEN_BYTES,
    Email,
    payload_of,
)
from tradeapi.auth import audit, audit_cap, authenticator_links
from tradeapi.auth import sessions as auth_store
from tradeapi.auth.crypto import (
    DecryptionError,
    authenticator_token_hash,
    normalise_email,
    open_totp_secret,
    seal_totp_secret,
)
from tradeapi.auth.passwords import MAX_PASSWORD_LENGTH
from tradeapi.auth.routes import (
    CSRF,
    NO_STORE,
    AuthService,
    Client,
    Service,
    auth_service,
    check_throttle,
    client_of,
    rate_limit,
    record_attempt,
)
from tradeapi.auth.totp import matching_step, new_secret, provisioning_uri
from tradeapi.db import platform_tx
from tradeapi.errors import ApiError
from tradeapi.owner.ceremony import CHALLENGE_BYTES, assertion_options
from tradeapi.owner.stepup import (
    INVALID_PAYLOAD,
    StepUpBody,
    authz_of,
    check_key,
    config_of,
    user_of,
    verify_step_up,
)
from tradeapi.owner.store import active_keys
from tradeapi.rbac import Declaration, requires
from tradeapi.settings import WebAuthnConfig

__all__ = ["RESET_REFUSED", "router"]

ACTION: Final = "platform.user.totp_reset"
RESET_REFUSED: Final = ApiError(
    HTTPStatus.BAD_REQUEST, "invalid_reset", "This link cannot be used with these details"
)
OWNER_RESET: Final = ApiError(
    HTTPStatus.CONFLICT, "cannot_reset_owner", "A platform owner's authenticator is not reset here"
)
USER_NOT_ACTIVE: Final = ApiError(
    HTTPStatus.CONFLICT, "user_not_active", "The user is disabled or erased"
)

router = APIRouter(prefix="/api/v1", dependencies=[Depends(rate_limit)])


class _Body(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class ResetLinkPayload(_Body):
    user_id: UUID


class AuthenticatorLinkOut(BaseModel):
    user_id: UUID
    token: str
    reset_path: str
    expires_at: datetime


class _LinkIn(_Body):
    token: str = Field(min_length=20, max_length=100)
    email: Email
    password: str = Field(min_length=1, max_length=MAX_PASSWORD_LENGTH)


class AuthenticatorStartIn(_LinkIn):
    credential: dict[str, Any] | None = None  # the security key's answer, the second time


class AuthenticatorStartOut(BaseModel):
    """``key``: confirm ``options`` with the security key and ask again. ``code``: the new
    secret, shown once, to be confirmed with a code from it."""

    next: Literal["key", "code"]
    options: dict[str, Any] | None = None
    totp_uri: str | None = None


class AuthenticatorConfirmIn(_LinkIn):
    code: str = Field(pattern=r"^[0-9]{6}$")


class AuthenticatorChangedOut(BaseModel):
    status: Literal["changed"]
    next: Literal["login"]


@router.post(
    "/platform/users/{user_id}/authenticator-reset",
    tags=["platform"],
    response_model=AuthenticatorLinkOut,
    status_code=HTTPStatus.CREATED,
    dependencies=PLATFORM_OWNER_WRITE,
)
async def create_authenticator_link(
    user_id: UUID, body: StepUpBody, request: Request
) -> JSONResponse:
    if payload_of(ResetLinkPayload, body.payload).user_id != user_id:
        raise INVALID_PAYLOAD  # the step-up is bound to the payload, which must name this user
    await verify_step_up(request, ACTION, body.payload, body.step_up)
    service = auth_service(request)
    authz = authz_of(request)
    actor = user_of(authz)
    token = secrets.token_urlsafe(TOKEN_BYTES)
    hashed = authenticator_token_hash(service.secrets.auth_hmac_key_bytes, token)
    async with platform_tx(service.engine, authz) as conn:
        result, expires_at = await store.create_authenticator_reset(conn, actor, user_id, hashed)
        if expires_at is not None:
            await store.record_admin(
                conn,
                "admin.user.authenticator_reset_link",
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
    out = AuthenticatorLinkOut(
        user_id=user_id,
        token=token,
        reset_path=f"/reset#authenticator={token}",  # a fragment never reaches a server log
        expires_at=expires_at,
    )
    return JSONResponse(
        out.model_dump(mode="json"), status_code=HTTPStatus.CREATED, headers=NO_STORE
    )


# The two public steps ----------------------------------------------------------------------------


@dataclass(frozen=True)
class _Try:
    """One request with a link, after the throttle and the password check."""

    service: AuthService
    client: Client
    link: authenticator_links.Link
    email: str
    stored: str | None  # the password hash that was checked
    verified: bool


async def _checked(request: Request, service: AuthService, body: _LinkIn) -> _Try:
    email = normalise_email(body.email)
    email_h = service.email_hash(email)
    token_h = authenticator_token_hash(service.secrets.auth_hmac_key_bytes, body.token)
    async with service.engine.begin() as conn:
        known = await auth_store.user_by_email_hash(conn, email_h)
        known_id = known.id if known else None
        client = await client_of(conn, service, request, email_h, known_id)
        slowed = await check_throttle(conn, service.redis, client, known_id, "authenticator_reset")
    if slowed is not None:
        raise slowed  # before Argon2, whatever the link and the email
    # Outside the transaction, and for every request, whether or not the email and the link exist.
    stored = known.password_hash if known else None
    verified = await asyncio.to_thread(service.passwords.verify, stored, body.password)
    link = authenticator_links.Link(token_h, email_h)
    return _Try(service, client, link, email, stored, verified)


async def _user_of(conn: AsyncConnection, attempt: _Try) -> tuple[str, UUID | None]:
    """("ok", the user) for an open link, the right email and the right password; else why not.
    Holds the user's sign-in lock from here on."""
    result, user_id = await authenticator_links.user(conn, attempt.link)
    if user_id is None:
        return result, None
    await auth_store.act_as(conn, user_id)
    # Locked before anything else, and the password may have changed while it was being checked.
    current = await auth_store.lock_user(conn, user_id, attempt.stored)
    if attempt.stored is None or not attempt.verified or not current:
        return "password", user_id
    return "ok", user_id


async def _refuse(conn: AsyncConnection, attempt: _Try, reason: str, user_id: UUID | None) -> None:
    """Counted like a failed sign-in, and against the link. The reason goes to the audit log only.

    TD-12: a refusal that names no user is written once per address per 15 minutes, for every
    reason alike; one with a good link is always written, because the link ends after five."""
    await record_attempt(conn, attempt.client, success=False)
    ended = await authenticator_links.failed(conn, attempt.link)
    suppressed: int | None = 0
    if user_id is None:
        suppressed = await audit_cap.admit(
            attempt.service.redis,
            "auth.authenticator.reset_refused",
            "refused",
            attempt.client.ip_h,
        )
    if suppressed is None:
        return
    await audit.record(
        conn,
        "auth.authenticator.reset_refused",
        user_id,
        reason=reason,
        **({"link_ended": True} if ended else {}),
        **({"suppressed": suppressed} if suppressed else {}),
    )


@router.post(
    "/auth/authenticator-reset/start",
    tags=["auth"],
    response_model=AuthenticatorStartOut,
    dependencies=[*CSRF, requires(Declaration.PUBLIC)],
)
async def start(body: AuthenticatorStartIn, request: Request, service: Service) -> JSONResponse:
    config = config_of(request)
    attempt = await _checked(request, service, body)
    out: AuthenticatorStartOut | None = None
    async with service.engine.begin() as conn:
        reason, user_id = await _user_of(conn, attempt)
        if reason == "ok" and user_id is not None:
            keys = [key.credential_id for key in await active_keys(conn)]
            if keys and body.credential is None:
                out = await _ask_for_key(conn, config, attempt, keys)
            else:
                proved_by = None  # a login without a key has none to confirm with
                if keys:
                    reason, proved_by = await _key(conn, config, attempt, user_id, body.credential)
                if reason == "ok":
                    out = await _new_secret(conn, attempt, user_id, proved_by)
        if out is None:
            # "ok" here: the link ended while this request was being answered.
            await _refuse(conn, attempt, "link" if reason == "ok" else reason, user_id)
        elif out.next == "code":
            await audit.record(conn, "auth.authenticator.reset_started", user_id, key=bool(keys))
    if out is None:
        raise RESET_REFUSED
    return JSONResponse(out.model_dump(mode="json"), headers=NO_STORE)


async def _ask_for_key(
    conn: AsyncConnection, config: WebAuthnConfig, attempt: _Try, keys: list[bytes]
) -> AuthenticatorStartOut | None:
    challenge = secrets.token_bytes(CHALLENGE_BYTES)
    if not await authenticator_links.set_challenge(conn, attempt.link, challenge):
        return None
    options = assertion_options(config, challenge=challenge, allow=keys)
    return AuthenticatorStartOut(next="key", options=options)


async def _key(
    conn: AsyncConnection,
    config: WebAuthnConfig,
    attempt: _Try,
    user_id: UUID,
    credential: dict[str, Any] | None,
) -> tuple[str, bytes | None]:
    """("ok", which of the login's keys proved this), or why not."""
    challenge = await authenticator_links.take_challenge(conn, attempt.link)
    if challenge is None or credential is None:
        return "challenge", None
    checked = await check_key(conn, config, user_id, credential, challenge)
    return ("ok", checked.credential_id) if checked.reason == "ok" else ("key", None)


async def _new_secret(
    conn: AsyncConnection, attempt: _Try, user_id: UUID, proved_by: bytes | None
) -> AuthenticatorStartOut | None:
    secret = new_secret()
    sealed = seal_totp_secret(attempt.service.secrets.totp_kek_bytes, user_id, secret)
    if not await authenticator_links.prepare(conn, attempt.link, sealed, proved_by):
        return None
    return AuthenticatorStartOut(next="code", totp_uri=provisioning_uri(secret, attempt.email))


@router.post(
    "/auth/authenticator-reset/confirm",
    tags=["auth"],
    response_model=AuthenticatorChangedOut,
    dependencies=[*CSRF, requires(Declaration.PUBLIC)],
)
async def confirm(body: AuthenticatorConfirmIn, request: Request, service: Service) -> JSONResponse:
    attempt = await _checked(request, service, body)
    async with service.engine.begin() as conn:
        reason, user_id = await _user_of(conn, attempt)
        step = None
        if reason == "ok" and user_id is not None:
            step = await _matching(conn, attempt, user_id, body.code)
            reason = "ok" if step is not None else "code"
        if step is None:
            await _refuse(conn, attempt, reason, user_id)
        else:
            ended = await authenticator_links.replace(conn, attempt.link, step)
            if ended is None:  # another use came first: this one is rolled back whole
                raise RESET_REFUSED
            await record_attempt(conn, attempt.client, success=True)
            await audit.record(conn, "auth.authenticator.reset", user_id, sessions_ended=ended)
    if step is None:
        raise RESET_REFUSED
    out = AuthenticatorChangedOut(status="changed", next="login")
    return JSONResponse(out.model_dump(), headers=NO_STORE)


async def _matching(conn: AsyncConnection, attempt: _Try, user_id: UUID, code: str) -> int | None:
    """The time step of a code from the new app, or None (also when no secret was prepared)."""
    sealed = await authenticator_links.pending(conn, attempt.link)
    if sealed is None:
        return None
    try:
        secret = open_totp_secret(attempt.service.secrets.totp_kek_bytes, user_id, sealed)
    except DecryptionError:
        return None
    return matching_step(secret, code, attempt.service.clock(), None)
