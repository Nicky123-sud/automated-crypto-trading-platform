"""Per-action step-up with a hardware key (S2-05, FR-01, decision A39).

There is no Owner session (ticket decision 1): every protected action carries its own assertion.

1. ``POST /api/v1/owner/challenge`` with ``{action, payload}`` creates a challenge bound to the
   user, the session (token hash), the account (for account actions), the action and the payload
   hash the server computes itself.
2. The protected request sends ``{payload, step_up: {challenge_id, credential, confirmation}}``.
   :func:`verify_step_up` checks the typed confirmation phrase first (a wrong phrase changes
   nothing), then consumes the challenge with every binding in one atomic UPDATE, finds the user's
   active key, and verifies the assertion (origin, RP ID, UP and UV flags, signature, then the sign
   count). Success and every refusal are audited; the audit insert is the last write.

:func:`step_up` wraps this as a FastAPI dependency. It runs after the route's RBAC declaration
(``request.state.authz``) and returns the verified :class:`StepUp` to the handler.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from http import HTTPStatus
from typing import Any, Final, Literal
from uuid import UUID

from fastapi import Depends, Request
from pydantic import BaseModel, ConfigDict, Field, ValidationError
from sqlalchemy.ext.asyncio import AsyncConnection

from tradeapi.auth import audit
from tradeapi.auth.cookies import SESSION_COOKIE
from tradeapi.auth.crypto import token_hash
from tradeapi.errors import ApiError
from tradeapi.owner import store
from tradeapi.owner.ceremony import (
    CeremonyError,
    PayloadError,
    credential_ref,
    payload_hash,
    raw_id_of,
    verify_assertion,
)
from tradeapi.rbac.deps import engine_of
from tradeapi.rbac.roles import NO_ACTIVE_ACCOUNT, NOT_SIGNED_IN, Authz
from tradeapi.settings import WebAuthnConfig

__all__ = [
    "ACTIONS",
    "ActionSpec",
    "KeyCheck",
    "StepUp",
    "StepUpBody",
    "StepUpIn",
    "binding_for",
    "check_key",
    "config_of",
    "session_hash_of",
    "step_up",
    "user_of",
    "verify_step_up",
]

Scope = Literal["account", "user"]


@dataclass(frozen=True)
class ActionSpec:
    phrase: str  # typed by the user, exactly
    scope: Scope  # "account": bound to the session's active account; "user": no account


# Real Owner actions (clear a halt, approve live, ...) are added by the tickets that build them.
ACTIONS: Final[dict[str, ActionSpec]] = {
    "owner.ping": ActionSpec("PING", "account"),
    "webauthn.register": ActionSpec("ADD KEY", "user"),
    "webauthn.revoke": ActionSpec("REVOKE KEY", "user"),
    # S2-13a, decision 4: the platform owner (admin context, no account) ...
    "platform.invite": ActionSpec("INVITE", "user"),
    # S2-25: an open invitation is taken back (bound to its id)
    "platform.invitation.withdraw": ActionSpec("WITHDRAW INVITATION", "user"),
    "platform.user.disable": ActionSpec("DISABLE USER", "user"),
    "platform.user.enable": ActionSpec("ENABLE USER", "user"),
    # TD-54: a one-time link for a forgotten password (bound to the user id)
    "platform.user.password_reset": ActionSpec("RESET PASSWORD", "user"),
    # TD-70: a one-time link for a lost authenticator (bound to the user id)
    "platform.user.totp_reset": ActionSpec("RESET AUTHENTICATOR", "user"),
    "platform.account.disable": ActionSpec("DISABLE ACCOUNT", "user"),
    "platform.account.enable": ActionSpec("ENABLE ACCOUNT", "user"),
    # ... and the account owner, bound to the session's active account.
    "account.viewer.grant": ActionSpec("GRANT VIEWER", "account"),
    "account.viewer.revoke": ActionSpec("REVOKE VIEWER", "account"),
    # TD-07: the platform owner erases a user's personal data (bound to the user id).
    "user.erase": ActionSpec("ERASE USER", "user"),
    # S2-14a: the account owner stores or deletes the account's testnet exchange key.
    "account.exchange_key.put": ActionSpec("SAVE EXCHANGE KEY", "account"),
    "account.exchange_key.delete": ActionSpec("DELETE EXCHANGE KEY", "account"),
    # S3-09a: the account owner approves a strategy configuration (bound to id and hash).
    "strategy_config.approve": ActionSpec("APPROVE CONFIG", "account"),
    "strategy_config.withdraw": ActionSpec("WITHDRAW CONFIG", "account"),
    # S4-07a: the persistent halt. The account owner stops their account; the platform owner stops
    # the platform or clears a halt (bound to the payload: scope, reason or incident report).
    "halt.stop.account": ActionSpec("STOP ACCOUNT", "account"),
    "halt.stop.platform": ActionSpec("STOP PLATFORM", "user"),
    "halt.clear": ActionSpec("CLEAR HALT", "user"),
    # S4-03: the platform owner sets an account's starting capital (once) and its floor ratchet
    # (A45), bound to the payload: the account, the amount and label, or the ratchet setting.
    "capital.starting.set": ActionSpec("SET STARTING CAPITAL", "user"),
    "capital.ratchet.set": ActionSpec("SET FLOOR RATCHET", "user"),
    # S4-13: the account owner states the USDT they moved by hand for a sweep instruction.
    "capital.sweep.confirm": ActionSpec("CONFIRM SWEEP", "account"),
    # TD-67: the account owner changes the account's own risk limits (bound to all three values).
    "risk.limits.change": ActionSpec("CHANGE LIMITS", "account"),
}

UNAVAILABLE: Final = ApiError(
    HTTPStatus.SERVICE_UNAVAILABLE, "webauthn_unavailable", "Hardware keys are not configured"
)
STEP_UP_REQUIRED: Final = ApiError(
    HTTPStatus.FORBIDDEN, "step_up_required", "This action needs a hardware-key confirmation"
)
CONFIRMATION_REQUIRED: Final = ApiError(
    HTTPStatus.FORBIDDEN, "confirmation_required", "Type the confirmation phrase exactly"
)
STEP_UP_FAILED: Final = ApiError(
    HTTPStatus.FORBIDDEN, "step_up_failed", "Hardware-key confirmation failed"
)
INVALID_PAYLOAD: Final = ApiError(
    HTTPStatus.UNPROCESSABLE_ENTITY, "invalid_payload", "The action payload is not valid"
)


class _Body(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class StepUpIn(_Body):
    challenge_id: UUID
    credential: dict[str, Any]
    confirmation: str = Field(max_length=64)


class StepUpBody(_Body):
    """The body of a protected request: the action's payload and its step-up proof."""

    payload: dict[str, Any]
    step_up: StepUpIn | None = None


@dataclass(frozen=True)
class StepUp:
    action: str
    credential_id: bytes
    payload_hash: bytes


def config_of(request: Request) -> WebAuthnConfig:
    config = getattr(request.app.state, "webauthn", None)
    if not isinstance(config, WebAuthnConfig):
        raise UNAVAILABLE
    return config


def session_hash_of(request: Request) -> str:
    token = request.cookies.get(SESSION_COOKIE)
    if not token:
        raise NOT_SIGNED_IN
    return token_hash(token)


def authz_of(request: Request) -> Authz:
    authz = getattr(request.state, "authz", None)
    if not isinstance(authz, Authz) or authz.user_id is None:
        raise RuntimeError("step-up needs the route's RBAC declaration to run first")
    return authz


def user_of(authz: Authz) -> UUID:
    """The signed-in user of an allowed request (fails loudly if RBAC did not run)."""
    if authz.user_id is None:
        raise RuntimeError("no signed-in user on this request")
    return authz.user_id


def binding_for(
    request: Request, authz: Authz, action: str, payload: object, purpose: store.Purpose
) -> store.Binding:
    spec = ACTIONS[action]
    account = authz.active_account_id if spec.scope == "account" else None
    if spec.scope == "account" and account is None:
        raise NO_ACTIVE_ACCOUNT
    try:
        digest = payload_hash(payload)
    except PayloadError:
        raise INVALID_PAYLOAD from None
    return store.Binding(
        user_id=user_of(authz),
        session_id_hash=session_hash_of(request),
        account_id=account,
        purpose=purpose,
        action=action,
        payload_hash=digest,
    )


async def _failed(
    conn: AsyncConnection, user_id: UUID, binding: store.Binding, reason: str, ref: str | None
) -> None:
    await audit.record(
        conn,
        "auth.stepup.failed",
        user_id,
        step_action=binding.action,
        payload_hash=binding.payload_hash.hex(),
        reason=reason,
        credential=ref,
    )


async def verify_step_up(
    request: Request, action: str, payload: object, proof: StepUpIn | None
) -> StepUp:
    """Verify the step-up for ``action`` and ``payload``; raise a fixed ApiError otherwise."""
    config = config_of(request)
    authz = authz_of(request)
    user_id = user_of(authz)
    binding = binding_for(request, authz, action, payload, "assert")
    failure: ApiError | None = None
    result: StepUp | None = None
    async with engine_of(request).begin() as conn:
        await store.as_user(conn, user_id)
        if proof is None:
            failure, reason, ref = STEP_UP_REQUIRED, "missing", None
        elif proof.confirmation != ACTIONS[action].phrase:
            # Checked first: a wrong phrase leaves the challenge unused and changes nothing.
            failure, reason, ref = CONFIRMATION_REQUIRED, "confirmation", None
        else:
            reason, ref, result = await _check(conn, config, binding, proof)
            if result is None:
                failure = STEP_UP_FAILED
        if failure is not None or result is None:
            await _failed(conn, user_id, binding, reason, ref)
        else:
            await audit.record(
                conn,
                "auth.stepup.ok",
                user_id,
                step_action=action,
                payload_hash=binding.payload_hash.hex(),
                credential=ref,
            )
    if failure is not None or result is None:
        raise failure or STEP_UP_FAILED
    return result


async def _check(
    conn: AsyncConnection, config: WebAuthnConfig, binding: store.Binding, proof: StepUpIn
) -> tuple[str, str | None, StepUp | None]:
    """(reason, credential ref, result): result is None when refused."""
    challenge = await store.consume_challenge(conn, proof.challenge_id, binding)
    if challenge is None:
        return "challenge", None, None
    checked = await check_key(conn, config, binding.user_id, proof.credential, challenge)
    if checked.credential_id is None:
        return checked.reason, checked.ref, None
    return "ok", checked.ref, StepUp(binding.action, checked.credential_id, binding.payload_hash)


@dataclass(frozen=True)
class KeyCheck:
    reason: str  # "ok", or why it was refused (audit only)
    ref: str | None = None
    credential_id: bytes | None = None  # set only when ok


async def check_key(
    conn: AsyncConnection,
    config: WebAuthnConfig,
    user_id: UUID,
    credential: dict[str, Any],
    challenge: bytes,
) -> KeyCheck:
    """Whether ``credential`` answers ``challenge`` with an active key of ``user_id``, whom this
    transaction acts as (row-level security). The caller has
    made sure that the challenge is theirs and is used once."""
    try:
        claimed = raw_id_of(credential)
    except CeremonyError:
        return KeyCheck("malformed")
    ref = credential_ref(claimed)
    key = await store.key_by_id(conn, claimed)
    if key is None or not key.active:
        return KeyCheck("credential", ref)
    try:
        verified = verify_assertion(
            config,
            credential,
            challenge=challenge,
            public_key=key.public_key,
            stored_sign_count=key.sign_count,
        )
    except CeremonyError as refused:
        if refused.reason == "sign_count":
            await audit.record(
                conn,
                "auth.webauthn.sign_count_regression",
                user_id,
                credential=ref,
                stored=key.sign_count,
            )
        return KeyCheck(refused.reason, ref)
    if verified.credential_id != key.credential_id:  # the library compares id and rawId
        return KeyCheck("credential", ref)
    await store.record_use(conn, key.credential_id, verified.new_sign_count, verified.backup_state)
    return KeyCheck("ok", ref, key.credential_id)


def step_up(action: str) -> Any:
    """The FastAPI dependency: verify the request's step-up for ``action``.

    The route must also declare its RBAC requirement (it runs first and sets ``request.state``).
    """
    if action not in ACTIONS:
        raise ValueError(f"unknown step-up action {action!r}")

    async def dependency(request: Request) -> StepUp:
        try:
            body = StepUpBody.model_validate(await request.json())
        except (ValidationError, ValueError):
            raise INVALID_PAYLOAD from None
        return await verify_step_up(request, action, body.payload, body.step_up)

    dependency.__name__ = f"step_up_{action.replace('.', '_')}"
    resolved: Callable[[Request], Awaitable[StepUp]] = dependency
    return Depends(resolved)
