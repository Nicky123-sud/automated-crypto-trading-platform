"""Invitations and user administration, API only (S2-13a; the screens are S2-13b).

Under ``/api/v1``, with the CSRF check on every write, and the per-client rate limit on everything
but the platform owner's own reads (S2-26):

- ``POST auth/accept-invitation`` (``public``; decision 3): token, email and password. Creates the
  user, their own new account (halted, like every new account), the ``account_owner`` membership and
  a TOTP secret, and consumes the token, in one transaction. Answers the TOTP provisioning URI once.
  The new user then signs in with password and TOTP (which proves the enrolment) and registers a
  hardware key with ``POST webauthn/register/options`` (the first key needs only a TOTP code).
  Every refusal (unknown, used, expired, tampered token, wrong email, email in use) is the same
  400 and is audited with its reason.
- ``POST platform/invitations`` (``platform_owner``, step-up ``platform.invite``): email and the new
  account's display name; answers the token once (256-bit, stored only as its HMAC, 72 hours).
- ``GET platform/invitations`` (``platform_owner``; S2-25): the open ones, never a token, a link or
  an address (only a keyed hash of the address is stored).
- ``POST platform/invitations/{invitation_id}/withdraw`` (``platform_owner``, step-up
  ``platform.invitation.withdraw``): its link is then refused like an unknown one.
- ``GET platform/users`` (``platform_owner``): status only, no balances.
- ``PATCH platform/users/{user_id}`` (``platform_owner``, step-up ``platform.user.disable`` or
  ``.enable``): disabling revokes every session of that user in the same transaction.
- ``GET platform/accounts`` (``platform_owner``; S2-24): every account's name, owner's email,
  status and halt; no balance, order, position or key.
- ``PATCH platform/accounts/{account_id}`` (``platform_owner``, step-up
  ``platform.account.disable`` or ``.enable``): disabling also sets the account's halt; enabling
  never clears it.
- ``POST accounts/{account_id}/viewers`` (``account_owner``, step-up ``account.viewer.grant`` or
  ``.revoke``): the account is the session's active account; the path must name it. Always 202
  ``request_recorded``, whether or not the email is a registered user's (owner decision, 8 Dec
  2026: no account-existence disclosure); at most 10 attempts per account owner per hour.
- ``GET accounts/{account_id}/viewers`` (``account_owner``; TD-68): the account owner's own list of
  the addresses they gave access to. An address without a login is listed like any other, and the
  page says so, so the list does not say who has a login either.

Tokens, emails and passwords are never logged or audited; audit rows carry ids and reasons only.
O22 (decision 6): nothing here enables live trading; a new account starts halted.
"""

from __future__ import annotations

import asyncio
import secrets
import uuid
from datetime import datetime
from http import HTTPStatus
from typing import Annotated, Any, Final, Literal, Self
from uuid import UUID

from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator
from redis.exceptions import RedisError

from tradeapi.admin import store
from tradeapi.auth import audit, audit_cap, pii
from tradeapi.auth.crypto import invitation_token_hash, normalise_email, seal_totp_secret
from tradeapi.auth.passwords import MAX_PASSWORD_LENGTH, MIN_PASSWORD_LENGTH
from tradeapi.auth.ratelimit import RateLimiter
from tradeapi.auth.routes import (
    CSRF,
    NO_STORE,
    PASSWORD_LEAKED,
    UNAVAILABLE,
    Service,
    audit_leaked,
    auth_service,
    rate_limit,
)
from tradeapi.auth.totp import new_secret, provisioning_uri
from tradeapi.db import account_tx, platform_tx
from tradeapi.errors import ApiError
from tradeapi.owner.stepup import INVALID_PAYLOAD, StepUpBody, authz_of, user_of, verify_step_up
from tradeapi.rbac import Declaration, requires
from tradeapi.rbac.roles import FORBIDDEN

__all__ = [
    "INVITATION_TTL_HOURS",
    "accounts_router",
    "invite_router",
    "platform_read_router",
    "platform_router",
]

INVITATION_TTL_HOURS: Final = 72  # computed by the database function; stated here for the docs
VIEWER_LIMIT: Final = 10  # grant or revoke attempts per account owner per hour (owner, 8 Dec 2026)
VIEWER_WINDOW_SECONDS: Final = 3600
VIEWER_KEY_PREFIX: Final = "tradeapi:rl:viewer-change:"
TOKEN_BYTES: Final = 32  # 256 bits (decision 3)

INVALID_INVITATION: Final = ApiError(
    HTTPStatus.BAD_REQUEST, "invalid_invitation", "This invitation cannot be used"
)
NOT_FOUND: Final = ApiError(HTTPStatus.NOT_FOUND, "not_found", "Not found")
VIEWER_RATE_LIMITED: Final = ApiError(
    HTTPStatus.TOO_MANY_REQUESTS,
    "rate_limited",
    "Too many requests",
    headers={"Retry-After": "3600"},
)
INVITATION_USED: Final = ApiError(
    HTTPStatus.CONFLICT, "invitation_used", "This invitation was already used"
)
CANNOT_CHANGE_SELF: Final = ApiError(
    HTTPStatus.CONFLICT, "cannot_change_self", "You cannot change your own access here"
)
CANNOT_CHANGE_OWNER: Final = ApiError(
    HTTPStatus.CONFLICT, "cannot_change_owner", "The platform owner cannot be disabled here"
)

invite_router = APIRouter(prefix="/api/v1/auth", tags=["auth"], dependencies=[Depends(rate_limit)])
platform_router = APIRouter(
    prefix="/api/v1/platform", tags=["platform"], dependencies=[Depends(rate_limit)]
)
# Signed-in reads of the platform owner, without the login limiter (as in TD-10): the platform home
# reads them all at once, and must not spend the budget of the sign-in (S2-26).
platform_read_router = APIRouter(prefix="/api/v1/platform", tags=["platform"])
accounts_router = APIRouter(
    prefix="/api/v1/accounts", tags=["accounts"], dependencies=[Depends(rate_limit)]
)
PLATFORM_OWNER_WRITE = [*CSRF, requires(Declaration.PLATFORM_OWNER)]


class _Body(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


Email = Annotated[str, Field(min_length=3, max_length=320, pattern=r"^[^@\s]+@[^@\s]+$")]
DisplayName = Annotated[str, Field(min_length=1, max_length=100, pattern=r"^[^\x00-\x1f\x7f]+$")]


class AcceptIn(_Body):
    token: str = Field(min_length=20, max_length=100)
    email: Email
    password: str = Field(min_length=MIN_PASSWORD_LENGTH, max_length=MAX_PASSWORD_LENGTH)


class AcceptedOut(BaseModel):
    user_id: UUID
    account_id: UUID
    totp_uri: str
    next: Literal["login"]


class InvitePayload(_Body):
    email: Email
    account_display_name: DisplayName


class InvitationOut(BaseModel):
    invitation_id: UUID
    token: str
    accept_path: str
    expires_at: datetime


class OpenInvitationOut(BaseModel):
    id: UUID
    account_name: str | None
    created_at: datetime
    expires_at: datetime


class WithdrawPayload(_Body):
    invitation_id: UUID


class WithdrawnInvitationOut(BaseModel):
    invitation_id: UUID
    result: Literal["withdrawn", "unchanged"]  # unchanged: it could not be used any more


class UserOut(BaseModel):
    id: UUID
    email: str | None  # opened under the user's data key; None once erased (TD-07)
    platform_role: str
    disabled: bool
    erased: bool
    created_at: datetime


class UserStatusPayload(_Body):
    user_id: UUID
    disabled: bool


class UserStatusOut(BaseModel):
    user_id: UUID
    disabled: bool
    result: Literal["ok", "unchanged"]
    sessions_revoked: int


class PlatformAccountOut(BaseModel):
    """What the platform owner sees of an account: never money, orders, positions or keys."""

    id: UUID
    name: str | None  # None: it could not be opened
    owner_email: str | None  # None once the owner is erased, or when it could not be opened
    status: Literal["active", "disabled"]
    halted: bool | None  # None: the halt row is missing, so the state is unknown
    halt_level: str | None
    created_at: datetime


class AccountStatusPayload(_Body):
    account_id: UUID
    status: Literal["active", "disabled"]


class AccountStatusOut(BaseModel):
    account_id: UUID
    status: Literal["active", "disabled"]
    result: Literal["ok", "unchanged"]
    halted: bool


class ViewerPayload(_Body):
    """``grant`` names an address. ``revoke`` names one line of the list, or an address."""

    account_id: UUID
    access: Literal["grant", "revoke"]
    email: Email | None = None
    entry_id: UUID | None = None

    @model_validator(mode="after")
    def _names_one(self) -> Self:
        if (self.email is None) == (self.entry_id is None):
            raise ValueError("name an address or a line of the list")
        if self.access == "grant" and self.email is None:
            raise ValueError("a grant names an address")
        return self


class ViewerOut(BaseModel):
    """The same answer whatever happened (owner decision, 8 Dec 2026): it never says whether the
    email belongs to a registered user. The audit row keeps the true outcome."""

    status: Literal["request_recorded"]
    account_id: UUID
    access: Literal["grant", "revoke"]


class ViewerEntryOut(BaseModel):
    id: UUID
    email: str | None
    """None when the address was removed (the person was erased) or never recorded."""
    recorded: bool
    """False: access from before this list was kept, so its address is not known here."""
    granted_at: datetime


class ViewersOut(BaseModel):
    account_id: UUID
    entries: list[ViewerEntryOut]


def payload_of[T: BaseModel](model: type[T], payload: dict[str, Any]) -> T:
    try:
        return model.model_validate(payload)
    except ValidationError:
        raise INVALID_PAYLOAD from None


# Acceptance (public) -----------------------------------------------------------------------------


@invite_router.post(
    "/accept-invitation",
    response_model=AcceptedOut,
    status_code=HTTPStatus.CREATED,
    dependencies=[*CSRF, requires(Declaration.PUBLIC)],
)
async def accept_invitation(body: AcceptIn, request: Request, service: Service) -> JSONResponse:
    email = normalise_email(body.email)
    key = service.secrets.auth_hmac_key_bytes
    new_user, new_account = uuid.uuid4(), uuid.uuid4()
    secret = new_secret()
    sealed = seal_totp_secret(service.secrets.totp_kek_bytes, new_user, secret)
    # TD-07: the new user's data key, wrapped under PII_KEK, and the email sealed under it.
    dek, wrapped = pii.new_user_keys(service.secrets.pii_kek_bytes, new_user)
    sealed_email = pii.seal_email(dek, new_user, email)
    # Outside the transaction: Argon2 needs no connection. Every request does the same work, so
    # the time taken does not tell a valid token from an invalid one before the database answers.
    password_hash = await asyncio.to_thread(service.passwords.hash, body.password)
    token_hash = invitation_token_hash(key, body.token)
    async with service.engine.begin() as conn:
        pending = await store.invitation_account_name(conn, token_hash)
        # Sealed whether or not the invitation is open: the same work for every outcome.
        sealed_name = pii.seal_account_name(dek, new_account, new_user, pending or "unused")
        outcome = await store.accept_invitation(
            conn,
            token_hash,
            store.NewUser(
                user_id=new_user,
                account_id=new_account,
                email_hash=service.email_hash(email),
                email=sealed_email,
                password_hash=password_hash,
                totp=sealed,
                key=wrapped,
                account_name=sealed_name,
            ),
        )
        invitation = str(outcome.invitation_id) if outcome.invitation_id else None
        leaked = outcome.result == "ok" and body.password in service.leaked
        if leaked:
            await conn.rollback()  # as if it had not been asked: the invitation stays open
        elif outcome.result != "ok" or outcome.user_id is None or outcome.account_id is None:
            # TD-12: at most one refusal row per client address per 15 minutes; the next row
            # carries how many were suppressed. One scope for every reason, so whether a row is
            # written never depends on the reason (A50: refusals stay indistinguishable).
            suppressed = await audit_cap.admit(
                service.redis, "auth.invitation.refused", "refused", service.ip_hash(request)
            )
            if suppressed is not None:
                await audit.record(
                    conn,
                    "auth.invitation.refused",
                    None,
                    reason=outcome.result,
                    invitation=invitation,
                    **({"suppressed": suppressed} if suppressed else {}),
                )
        else:
            await audit.record(
                conn,
                "auth.invitation.accepted",
                outcome.user_id,
                invitation=invitation,
                account=str(outcome.account_id),
            )
    if leaked:  # nobody has this login yet, so the row names no user
        await audit_leaked(service, None, "invitation", service.ip_hash(request))
        raise PASSWORD_LEAKED
    if outcome.result != "ok" or outcome.user_id is None or outcome.account_id is None:
        raise INVALID_INVITATION
    out = AcceptedOut(
        user_id=outcome.user_id,
        account_id=outcome.account_id,
        totp_uri=provisioning_uri(secret, email),
        next="login",
    )
    return JSONResponse(
        out.model_dump(mode="json"), status_code=HTTPStatus.CREATED, headers=NO_STORE
    )


# Platform owner ----------------------------------------------------------------------------------


@platform_router.post(
    "/invitations",
    response_model=InvitationOut,
    status_code=HTTPStatus.CREATED,
    dependencies=PLATFORM_OWNER_WRITE,
)
async def invite(body: StepUpBody, request: Request) -> JSONResponse:
    payload = payload_of(InvitePayload, body.payload)
    await verify_step_up(request, "platform.invite", body.payload, body.step_up)
    service = auth_service(request)
    authz = authz_of(request)
    actor = user_of(authz)
    token = secrets.token_urlsafe(TOKEN_BYTES)
    async with platform_tx(service.engine, authz) as conn:
        created = await store.create_invitation(
            conn,
            actor,
            service.email_hash(normalise_email(payload.email)),
            invitation_token_hash(service.secrets.auth_hmac_key_bytes, token),
            payload.account_display_name,
        )
        await store.record_admin(
            conn,
            "admin.invitation.created",
            actor,
            None,
            invitation=str(created.id),
            role="account_owner",
            expires_at=created.expires_at.isoformat(),
        )
    out = InvitationOut(
        invitation_id=created.id,
        token=token,
        accept_path=f"/invite#token={token}",  # a fragment never reaches a server log
        expires_at=created.expires_at,
    )
    return JSONResponse(
        out.model_dump(mode="json"), status_code=HTTPStatus.CREATED, headers=NO_STORE
    )


@platform_read_router.get(
    "/invitations",
    response_model=list[OpenInvitationOut],
    dependencies=[requires(Declaration.PLATFORM_OWNER)],
)
async def open_invitations(request: Request) -> JSONResponse:
    authz = authz_of(request)
    async with platform_tx(auth_service(request).engine, authz) as conn:
        rows = await store.list_invitations(conn, user_of(authz))
    out = [
        OpenInvitationOut(
            id=r.id, account_name=r.account_name, created_at=r.created_at, expires_at=r.expires_at
        ).model_dump(mode="json")
        for r in rows
    ]
    return JSONResponse(out, headers=NO_STORE)


@platform_router.post(
    "/invitations/{invitation_id}/withdraw",
    response_model=WithdrawnInvitationOut,
    dependencies=PLATFORM_OWNER_WRITE,
)
async def withdraw_invitation(
    invitation_id: UUID, body: StepUpBody, request: Request
) -> JSONResponse:
    if payload_of(WithdrawPayload, body.payload).invitation_id != invitation_id:
        raise INVALID_PAYLOAD  # the step-up is bound to the payload, which must name this one
    await verify_step_up(request, "platform.invitation.withdraw", body.payload, body.step_up)
    authz = authz_of(request)
    actor = user_of(authz)
    async with platform_tx(auth_service(request).engine, authz) as conn:
        result = await store.withdraw_invitation(conn, actor, invitation_id)
        if result != "not_found":
            await store.record_admin(
                conn,
                "admin.invitation.withdrawn",
                actor,
                None,
                invitation=str(invitation_id),
                result=result,
            )
    if result == "used":
        raise INVITATION_USED
    if result not in {"ok", "unchanged"}:
        raise NOT_FOUND
    out = WithdrawnInvitationOut(
        invitation_id=invitation_id, result="withdrawn" if result == "ok" else "unchanged"
    )
    return JSONResponse(out.model_dump(mode="json"), headers=NO_STORE)


@platform_read_router.get(
    "/users", response_model=list[UserOut], dependencies=[requires(Declaration.PLATFORM_OWNER)]
)
async def users(request: Request) -> JSONResponse:
    service = auth_service(request)
    authz = authz_of(request)
    async with platform_tx(service.engine, authz) as conn:
        rows = await store.list_users(conn, user_of(authz), service.secrets.pii_kek_bytes)
    out = [
        UserOut(
            id=r.id,
            email=r.email,
            platform_role=r.platform_role,
            disabled=r.disabled,
            erased=r.erased,
            created_at=r.created_at,
        ).model_dump(mode="json")
        for r in rows
    ]
    return JSONResponse(out, headers=NO_STORE)


@platform_router.patch(
    "/users/{user_id}", response_model=UserStatusOut, dependencies=PLATFORM_OWNER_WRITE
)
async def user_status(user_id: UUID, body: StepUpBody, request: Request) -> JSONResponse:
    payload = payload_of(UserStatusPayload, body.payload)
    if payload.user_id != user_id:
        raise INVALID_PAYLOAD  # the step-up is bound to the payload, which must name this user
    action = "platform.user.disable" if payload.disabled else "platform.user.enable"
    await verify_step_up(request, action, body.payload, body.step_up)
    service = auth_service(request)
    authz = authz_of(request)
    actor = user_of(authz)
    async with platform_tx(service.engine, authz) as conn:
        result, revoked = await store.set_user_disabled(
            conn, actor, user_id, disable=payload.disabled
        )
        if result in {"ok", "unchanged"}:
            await store.record_admin(
                conn,
                "admin.user.disabled" if payload.disabled else "admin.user.enabled",
                actor,
                None,
                target=str(user_id),
                result=result,
                sessions_revoked=revoked,
            )
    if result == "not_found":
        raise NOT_FOUND
    if result == "self":
        raise CANNOT_CHANGE_SELF
    if result not in {"ok", "unchanged"}:
        raise CANNOT_CHANGE_OWNER
    out = UserStatusOut(
        user_id=user_id,
        disabled=payload.disabled,
        result="ok" if result == "ok" else "unchanged",
        sessions_revoked=revoked,
    )
    return JSONResponse(out.model_dump(mode="json"), headers=NO_STORE)


@platform_read_router.get(
    "/accounts",
    response_model=list[PlatformAccountOut],
    dependencies=[requires(Declaration.PLATFORM_OWNER)],
)
async def accounts(request: Request) -> JSONResponse:
    service = auth_service(request)
    authz = authz_of(request)
    async with platform_tx(service.engine, authz) as conn:
        rows = await store.list_accounts(conn, user_of(authz), service.secrets.pii_kek_bytes)
    out = [
        PlatformAccountOut(
            id=r.id,
            name=r.name,
            owner_email=r.owner_email,
            status="active" if r.status == "active" else "disabled",
            halted=r.halted,
            halt_level=r.level if r.halted else None,
            created_at=r.created_at,
        ).model_dump(mode="json")
        for r in rows
    ]
    return JSONResponse(out, headers=NO_STORE)


@platform_router.patch(
    "/accounts/{account_id}", response_model=AccountStatusOut, dependencies=PLATFORM_OWNER_WRITE
)
async def account_status(account_id: UUID, body: StepUpBody, request: Request) -> JSONResponse:
    payload = payload_of(AccountStatusPayload, body.payload)
    if payload.account_id != account_id:
        raise INVALID_PAYLOAD
    disable = payload.status == "disabled"
    action = "platform.account.disable" if disable else "platform.account.enable"
    await verify_step_up(request, action, body.payload, body.step_up)
    service = auth_service(request)
    authz = authz_of(request)
    actor = user_of(authz)
    async with platform_tx(service.engine, authz) as conn:
        result = await store.set_account_status(conn, actor, account_id, payload.status)
        if result != "not_found":
            await store.record_admin(
                conn,
                "admin.account.disabled" if disable else "admin.account.enabled",
                actor,
                account_id,
                result=result,
            )
    if result not in {"ok", "unchanged"}:
        raise NOT_FOUND
    # Enabling never clears a halt; disabling always leaves the account halted.
    out = AccountStatusOut(
        account_id=account_id,
        status=payload.status,
        result="ok" if result == "ok" else "unchanged",
        halted=disable,
    )
    return JSONResponse(out.model_dump(mode="json"), headers=NO_STORE)


# Account owner -----------------------------------------------------------------------------------


async def _viewer_limit(request: Request, actor: UUID) -> None:
    """10 grant or revoke attempts per account owner per hour (Redis; 503 if unavailable), so the
    route cannot be used to test many emails. Keyed on the user id, which is not personal data."""
    service = auth_service(request)
    limiter = RateLimiter(
        service.redis,
        limit=VIEWER_LIMIT,
        window_seconds=VIEWER_WINDOW_SECONDS,
        clock=service.clock,
        key_prefix=VIEWER_KEY_PREFIX,
    )
    try:
        allowed = await limiter.allow(str(actor))
    except (RedisError, OSError, TimeoutError):
        raise UNAVAILABLE from None
    if not allowed:
        raise VIEWER_RATE_LIMITED


@accounts_router.post(
    "/{account_id}/viewers",
    response_model=ViewerOut,
    status_code=HTTPStatus.ACCEPTED,
    dependencies=[*CSRF, requires(Declaration.ACCOUNT_OWNER)],
)
async def viewers(account_id: UUID, body: StepUpBody, request: Request) -> JSONResponse:
    authz = authz_of(request)
    if account_id != authz.active_account_id:
        raise FORBIDDEN  # the account comes from the session; the path only has to agree
    payload = payload_of(ViewerPayload, body.payload)
    if payload.account_id != account_id:
        raise INVALID_PAYLOAD
    actor = user_of(authz)
    await _viewer_limit(request, actor)  # every attempt counts, before the step-up
    grant = payload.access == "grant"
    action = "account.viewer.grant" if grant else "account.viewer.revoke"
    await verify_step_up(request, action, body.payload, body.step_up)
    service = auth_service(request)
    email = None if payload.email is None else normalise_email(payload.email)
    email_hash = None if email is None else service.email_hash(email)  # the blind index (TD-07)
    async with account_tx(service.engine, authz) as conn:
        if grant and email is not None and email_hash is not None:
            kek = service.secrets.pii_kek_bytes
            result, viewer = await store.grant_viewer(
                conn, actor, account_id, email=email, email_hash=email_hash, kek=kek
            )
        else:
            result, viewer = await store.end_viewer(
                conn, actor, account_id, payload.entry_id, email_hash
            )
        await store.record_admin(  # the true outcome, never shown to the caller
            conn,
            "account.viewer.granted" if grant else "account.viewer.revoked",
            actor,
            account_id,
            viewer=str(viewer) if viewer is not None else None,
            result=result,
        )
    out = ViewerOut(status="request_recorded", account_id=account_id, access=payload.access)
    return JSONResponse(
        out.model_dump(mode="json"), status_code=HTTPStatus.ACCEPTED, headers=NO_STORE
    )


@accounts_router.get(
    "/{account_id}/viewers",
    response_model=ViewersOut,
    dependencies=[requires(Declaration.ACCOUNT_OWNER)],
)
async def viewer_list(account_id: UUID, request: Request) -> JSONResponse:
    authz = authz_of(request)
    if account_id != authz.active_account_id:
        raise FORBIDDEN
    service = auth_service(request)
    async with account_tx(service.engine, authz) as conn:
        rows = await store.list_viewers(
            conn, user_of(authz), account_id, service.secrets.pii_kek_bytes
        )
    out = ViewersOut(
        account_id=account_id,
        entries=[
            ViewerEntryOut(id=r.id, email=r.email, recorded=not r.earlier, granted_at=r.granted_at)
            for r in rows
        ],
    )
    return JSONResponse(out.model_dump(mode="json"), headers=NO_STORE)
