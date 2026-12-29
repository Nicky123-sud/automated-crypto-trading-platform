"""Auth endpoints under ``/api/v1/auth`` (S2-03).

Order of checks on every route: per-IP rate limit (Redis; 503 if unavailable), then for ``POST``
the CSRF double-submit check, both before any database work, then the route's RBAC declaration
(S2-04; ``tradeapi.rbac``). Tokens only ever travel in
``__Host-`` cookies (Secure, HttpOnly, SameSite=Strict, Path=/, no Domain), never in a body.

Every failure of ``POST /login`` (unknown email, disabled user, wrong password) gives the same
status and body, after the same amount of Argon2 work.

TD-03 (owner decision, 8 Dec 2026): no unauthenticated lockout. Failed passwords and codes are
throttled per (email, address) pair, per address and, briefly, per email (``auth.throttle``); a
throttled attempt gets 429 ``throttled`` with ``Retry-After`` and the same body whatever the email.
After a full login the browser gets a device cookie (``auth.devices``), which keeps other people's
failures from delaying it. This replaces S2-03's email-wide lockout.

``GET /session`` (TD-10) is the one exception to the per-IP limit: it is a signed-in read like
``/halt`` and ``/metrics``, and the dashboard calls it on every page, so it is mounted on
``session_router`` (same prefix, no limiter) rather than spending the login attempts' budget.
"""

from __future__ import annotations

import asyncio
import hashlib
import hmac
import secrets
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime
from http import HTTPStatus
from typing import Annotated, Final, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field
from redis.asyncio import Redis
from redis.exceptions import RedisError
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine

from tradeapi.auth import audit, audit_cap, devices, throttle
from tradeapi.auth import sessions as store
from tradeapi.auth.agents import agent_class
from tradeapi.auth.cookies import PENDING_COOKIE, SESSION_COOKIE
from tradeapi.auth.crypto import (
    DecryptionError,
    email_hash,
    ip_hash,
    new_token,
    normalise_email,
    open_totp_secret,
)
from tradeapi.auth.csrf import CSRF_COOKIE, csrf_ok
from tradeapi.auth.leaked import LeakedPasswords
from tradeapi.auth.leaked import load as load_leaked
from tradeapi.auth.passwords import MAX_PASSWORD_LENGTH, MIN_PASSWORD_LENGTH, Passwords
from tradeapi.auth.ratelimit import RateLimiter
from tradeapi.auth.reset_mail import Changed, Outbox
from tradeapi.auth.totp import matching_step
from tradeapi.client_ip import Network, bucket, client_address
from tradeapi.errors import ApiError
from tradeapi.logging import get_logger
from tradeapi.rbac import Declaration, requires
from tradeapi.settings import AuthSecrets

__all__ = ["PENDING_COOKIE", "SESSION_COOKIE", "AuthService", "router", "session_router"]

CSRF_MAX_AGE = 12 * 3600
ADMIN_ROLES = frozenset({"owner", "admin"})

log = get_logger("tradeapi.auth")


@dataclass
class AuthService:
    """Everything the auth routes need, built once at start-up."""

    engine: AsyncEngine
    redis: Redis
    secrets: AuthSecrets
    passwords: Passwords = field(default_factory=Passwords)
    # TD-31 Part B: read once, at start-up; the API does not start without it.
    leaked: LeakedPasswords = field(default_factory=load_leaked)
    clock: Callable[[], float] = time.time
    # TD-03: proxies whose X-Forwarded-For is believed (settings TRUSTED_PROXIES; empty: none).
    trusted_proxies: tuple[Network, ...] = ()
    # TD-32 (A67): at most 12 hours, and at most 30 minutes idle.
    limits: store.SessionLimits = field(default_factory=store.SessionLimits)
    # S6-18: the emails about a forgotten or changed password. None: email is off.
    outbox: Outbox | None = None
    limiter: RateLimiter = field(init=False)

    def __post_init__(self) -> None:
        self.limiter = RateLimiter(self.redis, clock=self.clock)

    def password_changed(self, user_id: UUID) -> None:
        """S6-18: tell the person by email, once the change is committed. Never waits."""
        if self.outbox is not None:
            self.outbox.add(Changed(user_id))

    def email_hash(self, email: str) -> str:
        return email_hash(self.secrets.auth_hmac_key_bytes, email)

    def ip_hash(self, request: Request) -> str:
        """HMAC of the client address (TD-03), resolved once per request and cached."""
        cached = getattr(request.state, "client_ip_hash", None)
        if isinstance(cached, str):
            return cached
        peer = request.client.host if request.client else None
        resolved = client_address(
            peer, request.headers.getlist("x-forwarded-for"), self.trusted_proxies
        )
        if resolved.problem is not None:  # never the raw header or address
            log.warning("forwarded_header_unusable", problem=resolved.problem)
        # TD-12: an IPv6 client counts as its /64; IPv4 stays exact.
        hashed = ip_hash(self.secrets.auth_hmac_key_bytes, bucket(resolved.address))
        request.state.client_ip_hash = hashed
        return hashed


# Errors: fixed codes and messages ---------------------------------------------------------------

INVALID_CREDENTIALS = ApiError(
    HTTPStatus.UNAUTHORIZED, "invalid_credentials", "Invalid email or password"
)
INVALID_CODE = ApiError(HTTPStatus.UNAUTHORIZED, "invalid_code", "Invalid code")
NOT_SIGNED_IN = ApiError(HTTPStatus.UNAUTHORIZED, "unauthorized", "Not signed in")
THROTTLED_CODE = "throttled"
THROTTLED_MESSAGE = "Too many attempts; try again later"


def throttled(retry_after: int) -> ApiError:
    """429 with ``Retry-After``: the same code and message for every scope and every email."""
    return ApiError(
        HTTPStatus.TOO_MANY_REQUESTS,
        THROTTLED_CODE,
        THROTTLED_MESSAGE,
        headers={"Retry-After": str(retry_after)},
    )


# One answer for a wrong password and a wrong code, and not 401: the session is still good.
PASSWORD_REFUSED = ApiError(
    HTTPStatus.FORBIDDEN, "password_change_refused", "Wrong current password or code"
)
PASSWORD_UNCHANGED = ApiError(
    HTTPStatus.UNPROCESSABLE_ENTITY, "password_unchanged", "Choose a different new password"
)
# A82: only once everything else in the request was right. Its transaction is rolled back, so the
# link, the invitation and the code stay good for another password.
PASSWORD_LEAKED = ApiError(
    HTTPStatus.UNPROCESSABLE_ENTITY,
    "password_leaked",
    "This password is on a public list of leaked passwords. Choose another one",
)
RATE_LIMITED = ApiError(HTTPStatus.TOO_MANY_REQUESTS, "rate_limited", "Too many requests")
CSRF_FAILED = ApiError(HTTPStatus.FORBIDDEN, "csrf_failed", "CSRF token missing or invalid")
FORBIDDEN = ApiError(HTTPStatus.FORBIDDEN, "forbidden", "Not permitted")
NOT_FOUND = ApiError(HTTPStatus.NOT_FOUND, "not_found", "Not found")
UNAVAILABLE = ApiError(
    HTTPStatus.SERVICE_UNAVAILABLE, "service_unavailable", "Authentication is unavailable"
)


# Request and response bodies ---------------------------------------------------------------------


class _Body(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class LoginIn(_Body):
    email: str = Field(min_length=3, max_length=320)
    password: str = Field(min_length=1, max_length=MAX_PASSWORD_LENGTH)


class CodeIn(_Body):
    code: str = Field(pattern=r"^[0-9]{6}$")


class AccountIn(_Body):
    account_id: UUID


class ContextIn(_Body):
    context: Literal["viewer", "admin"]
    code: str = Field(pattern=r"^[0-9]{6}$")


class PasswordIn(_Body):
    current_password: str = Field(min_length=1, max_length=MAX_PASSWORD_LENGTH)
    new_password: str = Field(min_length=MIN_PASSWORD_LENGTH, max_length=MAX_PASSWORD_LENGTH)
    code: str = Field(pattern=r"^[0-9]{6}$")


class PasswordOut(BaseModel):
    status: Literal["changed"]
    other_sessions_ended: int


class CsrfOut(BaseModel):
    csrf: str


class NextOut(BaseModel):
    next: Literal["totp"]


class AccountOut(BaseModel):
    account_id: UUID
    display_name: str
    role: str


class SignedInOut(BaseModel):
    accounts: list[AccountOut]
    active_account_id: UUID | None
    context: Literal["viewer", "admin"]


class SessionOut(BaseModel):
    active_account_id: UUID | None
    context: Literal["viewer", "admin"]


class LogoutOut(BaseModel):
    status: Literal["logged_out"]


class CurrentSessionOut(BaseModel):
    """TD-10: who is signed in, in which context, with which accounts. Nothing secret: no token or
    its hash, no email or its hash, no password or TOTP material, no IP hash."""

    model_config = ConfigDict(extra="forbid")

    context: Literal["viewer", "admin"]
    active_account_id: UUID | None
    accounts: list[AccountOut]
    # TD-41: whether the caller may open the admin view, so that nobody else is offered it. The
    # answer decides nothing: POST /context checks the role again, with a fresh code.
    admin_view_available: bool
    # TD-70: when the authenticator was last replaced with a one-time link (null: never), and
    # whether this is the first sign-in since, so that the person is told.
    authenticator_changed_at: datetime | None
    authenticator_change_is_new: bool
    # A82: the password of this sign-in is on the public leak list, so the person should change it.
    password_leaked: bool
    expires_at: datetime
    as_of: datetime


class OwnSessionOut(BaseModel):
    """TD-32: one of the caller's own sign-ins. ``browser`` and ``system`` are guesses from the
    browser's own claim, for recognising a session; no token, hash or address is ever sent."""

    model_config = ConfigDict(extra="forbid")

    id: UUID
    context: Literal["viewer", "admin"]
    created_at: datetime
    last_seen_at: datetime
    expires_at: datetime
    browser: Literal["chrome", "edge", "firefox", "safari", "other"]
    system: Literal["windows", "macos", "linux", "android", "ios", "other"]
    current: bool


class OwnSessionsOut(BaseModel):
    model_config = ConfigDict(extra="forbid")

    sessions: list[OwnSessionOut]
    idle_minutes: int
    as_of: datetime


class SessionEndedOut(BaseModel):
    status: Literal["ended"]


# Dependencies (run before any database work) -----------------------------------------------------


def auth_service(request: Request) -> AuthService:
    service = getattr(request.app.state, "auth", None)
    if not isinstance(service, AuthService):
        raise UNAVAILABLE
    return service


Service = Annotated[AuthService, Depends(auth_service)]


async def rate_limit(request: Request, service: Service) -> None:
    try:
        allowed = await service.limiter.allow(service.ip_hash(request))
    except (RedisError, OSError, TimeoutError) as exc:  # fail closed: no limiter, no auth
        log.warning("rate_limiter_unavailable", error_type=type(exc).__name__)
        raise UNAVAILABLE from None
    if not allowed:
        raise RATE_LIMITED


def require_csrf(request: Request) -> None:
    if not csrf_ok(request):
        raise CSRF_FAILED


router = APIRouter(prefix="/api/v1/auth", tags=["auth"], dependencies=[Depends(rate_limit)])
# TD-10: signed-in reads under the same prefix, without the per-IP login limiter (see the module).
session_router = APIRouter(prefix="/api/v1/auth", tags=["auth"])
CSRF = [Depends(require_csrf)]
NO_STORE = {"Cache-Control": "no-store"}


# Helpers -----------------------------------------------------------------------------------------


def _set_cookie(
    response: JSONResponse, name: str, value: str, max_age: int, *, httponly: bool = True
) -> None:
    response.set_cookie(
        name,
        value,
        max_age=max(max_age, 1),
        path="/",
        secure=True,
        httponly=httponly,
        samesite="strict",
    )


def _clear_cookie(response: JSONResponse, name: str) -> None:
    response.delete_cookie(name, path="/", secure=True, httponly=True, samesite="strict")


def _seconds_until(expires_at: datetime, now: datetime) -> int:
    return int((expires_at - now).total_seconds())


# "used" (A82): the code is right, but it was used already or a newer one was. The caller answers it
# exactly like "bad"; only the audit row says it, for the person's own notices.
TotpResult = Literal["ok", "bad", "used", "error"]


async def check_totp(
    conn: AsyncConnection, service: AuthService, user: store.UserRow, code: str
) -> TotpResult:
    row = await store.totp_secret(conn, user.id)
    if row is None:
        return "bad"
    try:
        secret = open_totp_secret(service.secrets.totp_kek_bytes, user.id, row.sealed)
    except DecryptionError:
        log.error("totp_decryption_failed", user_id=str(user.id))
        return "error"
    now = service.clock()
    step = matching_step(secret, code, now, row.last_used_step)
    if step is None:
        return "bad" if matching_step(secret, code, now, None) is None else "used"
    return "ok" if await store.claim_totp_step(conn, user.id, step) else "used"


def reuse(result: TotpResult | None) -> dict[str, bool]:
    """What a refused code adds to its audit row: whether it was one that had been used."""
    return {"code_reused": True} if result == "used" else {}


# TD-07 (A48 conditions 3 and 6): logs cannot be erased, so they never carry the email HMAC (the
# login blind index), which anyone holding AUTH_HMAC_KEY could match against a candidate email
# even after an erasure. They carry a tag keyed with a random per-process key that is never
# stored: lines correlate within a run, and nothing links them to a person afterwards.
_LOG_TAG_KEY: Final = secrets.token_bytes(32)


def log_tag(value: str) -> str:
    return hmac.new(_LOG_TAG_KEY, value.encode("utf-8"), hashlib.sha256).hexdigest()[:16]


@dataclass(frozen=True)
class Client:
    """Who is trying, as the throttle sees it: HMACs only (TD-03)."""

    email_h: str
    ip_h: str
    device_h: str | None  # set only for a live device cookie of this email's user


async def client_of(
    conn: AsyncConnection,
    service: AuthService,
    request: Request,
    email_h: str,
    user_id: UUID | None,
) -> Client:
    device_h = None
    if user_id is not None:
        device_h = await devices.is_valid(
            conn,
            service.secrets.auth_hmac_key_bytes,
            request.cookies.get(devices.DEVICE_COOKIE),
            user_id,
        )
    return Client(email_h, service.ip_hash(request), device_h)


async def check_throttle(
    conn: AsyncConnection, redis: Redis, client: Client, user_id: UUID | None, stage: str
) -> ApiError | None:
    """The 429 to answer if a delay applies, after auditing it (the audit row is last, TD-06).

    TD-12: the ``auth.login.throttled`` row is written at most once per (scope, subject) per
    15 minutes (``audit_cap``); the next row carries how many were suppressed. The delay and the
    429 are unchanged.
    """
    attempts, now = await throttle.load_attempts(conn, client.email_h, client.ip_h, client.device_h)
    decision = throttle.decide(
        attempts,
        email_hash=client.email_h,
        ip_hash=client.ip_h,
        device_hash=client.device_h,
        now=now,
    )
    if decision is None:
        return None
    log.warning(  # correlation tags only, never the email, the address or the blind index
        "login_throttled",
        stage=stage,
        scope=decision.scope,
        retry_after=decision.retry_after,
        email_tag=log_tag(client.email_h),
        ip_tag=log_tag(client.ip_h),
    )
    suppressed = await audit_cap.admit(
        redis, "auth.login.throttled", decision.scope, _throttle_subject(client, decision.scope)
    )
    if suppressed is not None:
        await audit.record(
            conn,
            "auth.login.throttled",
            user_id,
            stage=stage,
            scope=decision.scope,
            retry_after=decision.retry_after,
            **({"suppressed": suppressed} if suppressed else {}),
        )
    return throttled(decision.retry_after)


def _throttle_subject(client: Client, scope: str) -> str:
    """Whom a throttle decision is about: the pair, the address or the email (HMACs only)."""
    if scope == "address":
        return client.ip_h
    if scope == "email":
        return client.email_h
    return f"{client.email_h}:{client.device_h or client.ip_h}"


async def record_attempt(conn: AsyncConnection, client: Client, *, success: bool) -> None:
    await throttle.record_attempt(
        conn, client.email_h, client.ip_h, success=success, device_hash=client.device_h
    )


async def _totp_failed(
    conn: AsyncConnection, user: store.UserRow, client: Client, stage: str, result: TotpResult
) -> None:
    """Record a failed code as a pair failure; the audit row is the last statement (TD-06)."""
    await record_attempt(conn, client, success=False)
    await audit.record(conn, "auth.totp.failure", user.id, stage=stage, **reuse(result))


async def audit_leaked(service: AuthService, user_id: UUID | None, stage: str, by: str) -> None:
    """A82: one row that a new password was refused, at most once per person or address (``by``)
    and 15 minutes. In its own transaction: the refused request's was rolled back whole."""
    event: Final = "auth.password.leaked_refused"
    suppressed = await audit_cap.admit(service.redis, event, stage, by)
    if suppressed is not None:
        async with service.engine.begin() as conn:
            extra = {"suppressed": suppressed} if suppressed else {}
            await audit.record(conn, event, user_id, stage=stage, **extra)


def _agent(request: Request) -> str:
    return agent_class(request.headers.get("user-agent"))


async def _signed_in(
    conn: AsyncConnection, service: AuthService, request: Request
) -> tuple[str, store.SessionRow, store.UserRow]:
    """The token, live viewer/admin session and enabled user, or 401."""
    token = request.cookies.get(SESSION_COOKIE)
    if not token:
        raise NOT_SIGNED_IN
    session = await store.find_session(conn, token, service.limits)
    user = await store.user_by_id(conn, session.user_id) if session else None
    if session is None or user is None or user.disabled:
        raise NOT_SIGNED_IN
    return token, session, user


async def _replace_session(conn: AsyncConnection, token: str) -> None:
    """End the session that is about to be replaced; 401 if something ended it meanwhile."""
    if await store.revoke_session(conn, token) is None:
        raise NOT_SIGNED_IN  # the transaction is rolled back whole


# Routes ------------------------------------------------------------------------------------------


@router.get("/csrf", response_model=CsrfOut, dependencies=[requires(Declaration.PUBLIC)])
async def csrf() -> JSONResponse:
    token = new_token()
    response = JSONResponse(CsrfOut(csrf=token).model_dump())
    _set_cookie(response, CSRF_COOKIE, token, CSRF_MAX_AGE, httponly=False)
    return response


@router.post("/login", response_model=NextOut, dependencies=[*CSRF, requires(Declaration.PUBLIC)])
async def login(body: LoginIn, request: Request, service: Service) -> JSONResponse:
    email = normalise_email(body.email)
    email_h = service.email_hash(email)

    async with service.engine.begin() as conn:
        user = await store.user_by_email_hash(conn, email_h)
        user_id = user.id if user else None
        client = await client_of(conn, service, request, email_h, user_id)
        refused = await check_throttle(conn, service.redis, client, user_id, "login")
    if refused is not None:
        raise refused  # before Argon2, for registered and unknown emails alike

    # Outside the transaction: Argon2 takes a while and needs no connection.
    stored = user.password_hash if user else None
    verified = await asyncio.to_thread(service.passwords.verify, stored, body.password)
    ok = verified and user is not None and not user.disabled

    async with service.engine.begin() as conn:
        # The password may have been changed while it was being checked.
        if user is not None and ok:
            ok = await store.lock_user(conn, user.id, user.password_hash)
        if user is None or not ok:
            await record_attempt(conn, client, success=False)
            await audit.record(conn, "auth.login.failure", user_id, stage="password")
            token = None
        else:
            now = await store.db_now(conn)
            expires = now + store.PENDING_LIFETIME
            # A82: nobody is refused here; the session says it, once the code was right too.
            leaked = store.Details(password_leaked=body.password in service.leaked)
            token = await store.create_session(conn, user.id, "pending_totp", expires, leaked)
            await audit.record(conn, "auth.login.password_ok", user.id)
    if token is None:
        raise INVALID_CREDENTIALS

    response = JSONResponse(NextOut(next="totp").model_dump())
    _set_cookie(response, PENDING_COOKIE, token, _seconds_until(expires, now))
    return response


@router.post(
    "/totp", response_model=SignedInOut, dependencies=[*CSRF, requires(Declaration.PENDING)]
)
async def totp(body: CodeIn, request: Request, service: Service) -> JSONResponse:
    pending_token = request.cookies.get(PENDING_COOKIE)
    if not pending_token:
        raise NOT_SIGNED_IN
    failure: ApiError | None = None
    device_token: str | None = None

    async with service.engine.begin() as conn:
        pending = await store.find_session(conn, pending_token, service.limits, ("pending_totp",))
        user = await store.user_by_id(conn, pending.user_id) if pending else None
        if pending is None or user is None or user.disabled:
            raise NOT_SIGNED_IN  # nothing was written; the rollback is harmless
        client = await client_of(conn, service, request, user.email_hash or "", user.id)
        failure = await check_throttle(conn, service.redis, client, user.id, "totp")
        if failure is None:
            if not await store.lock_user(conn, user.id):
                raise NOT_SIGNED_IN
            result = await check_totp(conn, service, user, body.code)
            if result == "error":
                failure = INVALID_CODE
            elif result != "ok":
                await record_attempt(conn, client, success=False)
                # TD-12: the fifth wrong code from this pair ends the pending session; the next
                # request sees it exactly as an expired one (401 unauthorized) and the password
                # is needed again. The audit row stays last (TD-06).
                started = pending.expires_at - store.PENDING_LIFETIME
                failures = await throttle.pair_failures_since(
                    conn, client.email_h, client.ip_h, client.device_h, started
                )
                revoked = failures >= throttle.PENDING_TOTP_FAILURES
                if revoked:
                    await store.revoke_session(conn, pending_token)
                await audit.record(
                    conn,
                    "auth.totp.failure",
                    user.id,
                    stage="totp",
                    **({"pending_revoked": True} if revoked else {}),
                    **reuse(result),
                )
                failure = INVALID_CODE
            else:
                await record_attempt(conn, client, success=True)
                await _replace_session(conn, pending_token)
                members = await store.memberships(conn, user.id, service.secrets.pii_kek_bytes)
                active = members[0].account_id if len(members) == 1 else None
                now = await store.db_now(conn)
                expires = now + service.limits.absolute
                token = await store.create_session(
                    conn,
                    user.id,
                    "viewer",
                    expires,
                    store.Details(active, _agent(request), password_leaked=pending.password_leaked),
                )
                if client.device_h is None:  # a full login: this browser becomes a known device
                    device_token = await devices.issue(
                        conn, service.secrets.auth_hmac_key_bytes, user.id, now
                    )
                await audit.record(conn, "auth.login.success", user.id, accounts=len(members))
    if failure is not None:
        raise failure

    out = SignedInOut(
        accounts=[
            AccountOut(account_id=m.account_id, display_name=m.display_name, role=m.role)
            for m in members
        ],
        active_account_id=active,
        context="viewer",
    )
    response = JSONResponse(out.model_dump(mode="json"))
    _set_cookie(response, SESSION_COOKIE, token, _seconds_until(expires, now))
    _clear_cookie(response, PENDING_COOKIE)
    if device_token is not None:
        lifetime = int(devices.DEVICE_LIFETIME.total_seconds())
        _set_cookie(response, devices.DEVICE_COOKIE, device_token, lifetime)
    return response


@router.post(
    "/account", response_model=SessionOut, dependencies=[*CSRF, requires(Declaration.SESSION)]
)
async def account(body: AccountIn, request: Request, service: Service) -> JSONResponse:
    async with service.engine.begin() as conn:
        old_token, session, user = await _signed_in(conn, service, request)
        roles = await store.member_roles(conn, user.id)
        if body.account_id not in roles:
            raise FORBIDDEN  # the session is unchanged
        if not await store.lock_user(conn, user.id):
            raise NOT_SIGNED_IN
        await _replace_session(conn, old_token)
        # Rotation keeps the absolute expiry: switching accounts never extends a session.
        token = await store.create_session(
            conn,
            user.id,
            session.role_context,
            session.expires_at,
            store.Details(
                body.account_id, _agent(request), session.created_at, session.password_leaked
            ),
        )
        now = await store.db_now(conn)
        await audit.record(conn, "auth.account.switch", user.id, account_id=str(body.account_id))

    context: Literal["viewer", "admin"] = "admin" if session.role_context == "admin" else "viewer"
    response = JSONResponse(
        SessionOut(active_account_id=body.account_id, context=context).model_dump(mode="json")
    )
    _set_cookie(response, SESSION_COOKIE, token, _seconds_until(session.expires_at, now))
    return response


@router.post(
    "/context", response_model=SessionOut, dependencies=[*CSRF, requires(Declaration.SESSION)]
)
async def context(body: ContextIn, request: Request, service: Service) -> JSONResponse:
    failure: ApiError | None = None

    async with service.engine.begin() as conn:
        old_token, session, user = await _signed_in(conn, service, request)
        if body.context == "admin" and user.platform_role not in ADMIN_ROLES:
            raise FORBIDDEN  # before the code is checked, so no time step is used up
        client = await client_of(conn, service, request, user.email_hash or "", user.id)
        failure = await check_throttle(conn, service.redis, client, user.id, "context")
        if failure is None:
            if not await store.lock_user(conn, user.id):
                raise NOT_SIGNED_IN
            result = await check_totp(conn, service, user, body.code)
            if result == "error":
                failure = INVALID_CODE
            elif result != "ok":
                await _totp_failed(conn, user, client, "context", result)
                failure = INVALID_CODE
            else:
                await record_attempt(conn, client, success=True)
                await _replace_session(conn, old_token)
                now = await store.db_now(conn)
                # The 12 hours run from the sign-in (A67): changing the view never extends them.
                expires = session.expires_at
                token = await store.create_session(
                    conn,
                    user.id,
                    body.context,
                    expires,
                    store.Details(
                        session.active_account_id,
                        _agent(request),
                        session.created_at,
                        session.password_leaked,
                    ),
                )
                await audit.record(
                    conn,
                    "auth.context.switch",
                    user.id,
                    from_context=session.role_context,
                    to_context=body.context,
                )
    if failure is not None:
        raise failure

    response = JSONResponse(
        SessionOut(active_account_id=session.active_account_id, context=body.context).model_dump(
            mode="json"
        )
    )
    _set_cookie(response, SESSION_COOKIE, token, _seconds_until(expires, now))
    return response


@router.post(
    "/password", response_model=PasswordOut, dependencies=[*CSRF, requires(Declaration.SESSION)]
)
async def change_password(body: PasswordIn, request: Request, service: Service) -> JSONResponse:
    """The signed-in user changes their own password (TD-31 Part A, A66).

    It needs the current password and a fresh authenticator code, under the same throttle as a
    sign-in. Every other session and remembered device of the user ends; this browser gets a new
    session with what is left of its 12 hours. A leaked new password is refused last (A82).
    """
    if body.new_password == body.current_password:
        raise PASSWORD_UNCHANGED
    async with service.engine.begin() as conn:
        _, _, user = await _signed_in(conn, service, request)
        client = await client_of(conn, service, request, user.email_hash or "", user.id)
        refused = await check_throttle(conn, service.redis, client, user.id, "password_change")
        known = await store.user_by_email_hash(conn, user.email_hash or "")
    if refused is not None:
        raise refused

    # Outside the transaction, like the login: Argon2 takes a while and needs no connection.
    stored = known.password_hash if known is not None and known.id == user.id else None
    verified = await asyncio.to_thread(service.passwords.verify, stored, body.current_password)
    new_hash = await asyncio.to_thread(service.passwords.hash, body.new_password)

    ended, leaked = None, False
    async with service.engine.begin() as conn:
        old_token, session, user = await _signed_in(conn, service, request)
        if not await store.lock_user(conn, user.id):
            raise NOT_SIGNED_IN
        stage, code = "password", None
        if verified:
            stage, code = "totp", await check_totp(conn, service, user, body.code)
            verified = code == "ok"
        if stored is None or not verified:
            await record_attempt(conn, client, success=False)
            await audit.record(
                conn, "auth.password.change_failed", user.id, stage=stage, **reuse(code)
            )
        elif body.new_password in service.leaked:
            leaked = True
            await conn.rollback()  # as if it had not been asked: the code stays good
        else:
            await _replace_session(conn, old_token)
            ended = await store.change_password(conn, user.id, stored, new_hash)
            if ended is None:  # another change came first: this one is rolled back whole
                raise PASSWORD_REFUSED
            await record_attempt(conn, client, success=True)
            now = await store.db_now(conn)
            token = await store.create_session(
                conn,
                user.id,
                session.role_context,
                session.expires_at,
                store.Details(session.active_account_id, _agent(request), session.created_at),
            )
            device_token = await devices.issue(
                conn, service.secrets.auth_hmac_key_bytes, user.id, now
            )
            await audit.record(conn, "auth.password.changed", user.id, sessions_ended=ended)
    if leaked:
        await audit_leaked(service, user.id, "change", str(user.id))
        raise PASSWORD_LEAKED
    if ended is None:
        raise PASSWORD_REFUSED
    service.password_changed(user.id)

    out = PasswordOut(status="changed", other_sessions_ended=ended)
    response = JSONResponse(out.model_dump(), headers=NO_STORE)
    _set_cookie(response, SESSION_COOKIE, token, _seconds_until(session.expires_at, now))
    lifetime = int(devices.DEVICE_LIFETIME.total_seconds())
    _set_cookie(response, devices.DEVICE_COOKIE, device_token, lifetime)
    return response


@session_router.get(
    "/session", response_model=CurrentSessionOut, dependencies=[requires(Declaration.SESSION)]
)
async def current_session(request: Request, service: Service) -> JSONResponse:
    """The caller's own session, re-read from the database on every call (TD-10).

    ``accounts`` are the caller's memberships in active accounts, read under the user-scoped
    row-level security. An active account the caller is no longer a member of is reported as
    null, never as the stale id the session row still holds.
    """
    try:
        async with service.engine.begin() as conn:
            _, session, user = await _signed_in(conn, service, request)
            members = await store.memberships(conn, user.id, service.secrets.pii_kek_bytes)
            changed_at, is_new = await store.authenticator_change(conn, user.id, session.created_at)
            now = await store.db_now(conn)
    except (SQLAlchemyError, OSError) as exc:  # fail closed, never the last known accounts
        log.warning("session_read_unavailable", error_type=type(exc).__name__)
        raise UNAVAILABLE from None
    owned = {m.account_id for m in members}
    active = session.active_account_id if session.active_account_id in owned else None
    context: Literal["viewer", "admin"] = "admin" if session.role_context == "admin" else "viewer"
    out = CurrentSessionOut(
        context=context,
        active_account_id=active,
        accounts=[
            AccountOut(account_id=m.account_id, display_name=m.display_name, role=m.role)
            for m in members
        ],
        admin_view_available=user.platform_role in ADMIN_ROLES,
        authenticator_changed_at=changed_at,
        authenticator_change_is_new=is_new,
        password_leaked=session.password_leaked,
        expires_at=session.expires_at,
        as_of=now,
    )
    return JSONResponse(out.model_dump(mode="json"), headers=NO_STORE)


@session_router.get(
    "/sessions", response_model=OwnSessionsOut, dependencies=[requires(Declaration.SESSION)]
)
async def own_sessions(request: Request, service: Service) -> JSONResponse:
    """Where the caller is signed in now (TD-32): their own live sessions only."""
    try:
        async with service.engine.begin() as conn:
            token, _, user = await _signed_in(conn, service, request)
            found = await store.own_sessions(conn, user.id, token, service.limits)
            now = await store.db_now(conn)
    except (SQLAlchemyError, OSError) as exc:
        log.warning("sessions_read_unavailable", error_type=type(exc).__name__)
        raise UNAVAILABLE from None
    rows = []
    for row in found:
        browser, system = (row.agent or "other other").split(" ")
        rows.append(
            OwnSessionOut.model_validate(
                {
                    "id": row.id,
                    "context": row.context,
                    "created_at": row.created_at,
                    "last_seen_at": row.last_seen_at,
                    "expires_at": row.expires_at,
                    "browser": browser,
                    "system": system,
                    "current": row.current,
                }
            )
        )
    idle = int(service.limits.idle.total_seconds()) // 60
    out = OwnSessionsOut(sessions=rows, idle_minutes=idle, as_of=now)
    return JSONResponse(out.model_dump(mode="json"), headers=NO_STORE)


@router.delete(
    "/sessions/{session_id}",
    response_model=SessionEndedOut,
    dependencies=[*CSRF, requires(Declaration.SESSION)],
)
async def end_session(session_id: UUID, request: Request, service: Service) -> JSONResponse:
    """End one of the caller's own sessions. Another user's session is "not found", like one that
    does not exist or has already ended."""
    async with service.engine.begin() as conn:
        token, _, user = await _signed_in(conn, service, request)
        current = await store.end_own_session(conn, user.id, session_id, token, service.limits)
        if current is None:
            raise NOT_FOUND
        await audit.record(conn, "auth.session.ended", user.id, current=current)
    response = JSONResponse(SessionEndedOut(status="ended").model_dump(), headers=NO_STORE)
    if current:
        _clear_cookie(response, SESSION_COOKIE)
    return response


@router.post(
    "/logout", response_model=LogoutOut, dependencies=[*CSRF, requires(Declaration.PUBLIC)]
)
async def logout(request: Request, service: Service) -> JSONResponse:
    tokens = [request.cookies.get(name) for name in (SESSION_COOKIE, PENDING_COOKIE)]
    async with service.engine.begin() as conn:
        revoked = [await store.revoke_session(conn, token) for token in tokens if token]
        for user_id in revoked:  # audit rows last (TD-06)
            if user_id is not None:
                await audit.record(conn, "auth.logout", user_id)
    response = JSONResponse(LogoutOut(status="logged_out").model_dump())
    _clear_cookie(response, SESSION_COOKIE)
    _clear_cookie(response, PENDING_COOKIE)
    return response
