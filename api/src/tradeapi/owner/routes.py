"""Hardware-key routes (S2-05, decision A39). All under ``/api/v1``; CSRF on every POST.

- ``POST webauthn/register/options``: a fresh TOTP code (replay-protected) and, if the user already
  has an active key, a step-up with that key (action ``webauthn.register``, payload ``{label}``);
  returns registration options and a challenge bound to the label.
- ``POST webauthn/register/verify``: verifies the new key against that challenge and stores its
  public key (never a private key, never the raw client data).
- ``GET webauthn/credentials``: the user's keys, without public keys.
- ``POST webauthn/credentials/{id}/revoke``: step-up (action ``webauthn.revoke``, payload
  ``{credential_id}``); the last active key cannot be revoked here (409).
- ``POST owner/challenge``: a step-up challenge for ``{action, payload}``.
- ``POST owner/ping``: a step-up test endpoint, mounted only when ``env`` is ``local`` or ``test``.

Each route declares ``session``: the user acts on their own keys only (row-level security on
``app.user_id``), in the viewer or the admin context.
"""

from __future__ import annotations

from datetime import datetime
from http import HTTPStatus
from typing import Annotated, Any, Final, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.exc import IntegrityError

from tradeapi.auth import audit
from tradeapi.auth import sessions as auth_store
from tradeapi.auth.routes import (
    CSRF,
    _totp_failed,
    auth_service,
    check_throttle,
    check_totp,
    client_of,
    rate_limit,
    record_attempt,
)
from tradeapi.errors import ApiError
from tradeapi.owner import store
from tradeapi.owner.ceremony import (
    CeremonyError,
    assertion_options,
    credential_ref,
    decode_credential_id,
    encode_credential_id,
    registration_options,
    verify_registration,
)
from tradeapi.owner.stepup import (
    ACTIONS,
    INVALID_PAYLOAD,
    StepUp,
    StepUpBody,
    StepUpIn,
    authz_of,
    binding_for,
    config_of,
    step_up,
    user_of,
    verify_step_up,
)
from tradeapi.rbac import Declaration, requires
from tradeapi.rbac.deps import engine_of

__all__ = ["owner_router", "ping_router", "webauthn_router"]

INVALID_CODE: Final = ApiError(HTTPStatus.UNAUTHORIZED, "invalid_code", "Invalid code")
TOO_MANY_KEYS: Final = ApiError(HTTPStatus.CONFLICT, "too_many_keys", "Too many active keys")
LABEL_TAKEN: Final = ApiError(HTTPStatus.CONFLICT, "label_taken", "That label is in use")
KEY_EXISTS: Final = ApiError(HTTPStatus.CONFLICT, "key_exists", "That key is already registered")
NO_KEYS: Final = ApiError(HTTPStatus.CONFLICT, "no_keys", "Register a hardware key first")
LAST_KEY: Final = ApiError(
    HTTPStatus.CONFLICT, "last_key", "The last active key cannot be revoked here"
)
NOT_FOUND: Final = ApiError(HTTPStatus.NOT_FOUND, "not_found", "No such active key")
TOO_MANY_CHALLENGES: Final = ApiError(
    HTTPStatus.TOO_MANY_REQUESTS, "too_many_challenges", "Too many open challenges"
)
UNKNOWN_ACTION: Final = ApiError(
    HTTPStatus.UNPROCESSABLE_ENTITY, "unknown_action", "Unknown action"
)
REGISTRATION_FAILED: Final = ApiError(
    HTTPStatus.FORBIDDEN, "registration_failed", "The key could not be registered"
)

SESSION = [*CSRF, requires(Declaration.SESSION)]
webauthn_router = APIRouter(
    prefix="/api/v1/webauthn", tags=["webauthn"], dependencies=[Depends(rate_limit)]
)
owner_router = APIRouter(prefix="/api/v1/owner", tags=["owner"], dependencies=[Depends(rate_limit)])
ping_router = APIRouter(prefix="/api/v1/owner", tags=["owner"], dependencies=[Depends(rate_limit)])


class _Body(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


Label = Annotated[str, Field(min_length=1, max_length=40, pattern=r"^[\w .\-]+$")]


class LabelPayload(_Body):
    label: Label


class RegisterOptionsIn(_Body):
    payload: LabelPayload
    code: str = Field(pattern=r"^[0-9]{6}$")
    step_up: StepUpIn | None = None


class RegisterVerifyIn(_Body):
    challenge_id: UUID
    payload: LabelPayload
    credential: dict[str, Any]


class ChallengeIn(_Body):
    action: str = Field(max_length=64)
    payload: dict[str, Any]


class KeyOut(BaseModel):
    id: str
    label: str
    created_at: datetime
    last_used_at: datetime | None
    revoked_at: datetime | None
    revoked_reason: str | None
    backup_eligible: bool
    backup_state: bool
    transports: list[str]
    aaguid: UUID | None


class RegisteredOut(BaseModel):
    key: KeyOut
    active_keys: int
    backup_registered: bool


def _key_out(key: store.KeyRow) -> KeyOut:
    return KeyOut(
        id=encode_credential_id(key.credential_id),
        label=key.label,
        created_at=key.created_at,
        last_used_at=key.last_used_at,
        revoked_at=key.revoked_at,
        revoked_reason=key.revoked_reason,
        backup_eligible=key.backup_eligible,
        backup_state=key.backup_state,
        transports=list(key.transports),
        aaguid=key.aaguid,
    )


# Registration ------------------------------------------------------------------------------------


@webauthn_router.post("/register/options", dependencies=SESSION)
async def register_options(body: RegisterOptionsIn, request: Request) -> JSONResponse:
    config = config_of(request)
    service = auth_service(request)
    authz = authz_of(request)
    user_id = user_of(authz)
    payload = body.payload.model_dump()
    failure: ApiError | None = None
    async with service.engine.begin() as conn:
        await store.as_user(conn, user_id)
        user = await auth_store.user_by_id(conn, user_id)
        if user is None or user.disabled:
            raise INVALID_CODE
        active = await store.active_keys(conn)
        client = await client_of(conn, service, request, user.email_hash or "", user.id)
        if len(active) >= store.MAX_ACTIVE_KEYS:
            failure = TOO_MANY_KEYS
        elif body.payload.label in {k.label for k in active}:
            failure = LABEL_TAKEN
        elif active and body.step_up is None:
            failure = None  # verify_step_up below audits and refuses the missing proof
        elif (
            refused := await check_throttle(conn, service.redis, client, user_id, "webauthn")
        ) is not None:
            failure = refused
        else:
            result = await check_totp(conn, service, user, body.code)
            if result != "ok":
                if result != "error":
                    await _totp_failed(conn, user, client, "webauthn", result)
                failure = INVALID_CODE
            else:
                await record_attempt(conn, client, success=True)
    if failure is not None:
        raise failure
    if active:  # a further key needs a step-up with an existing active key
        await verify_step_up(request, "webauthn.register", payload, body.step_up)
    binding = binding_for(request, authz, "webauthn.register", payload, "register")
    async with service.engine.begin() as conn:
        await store.as_user(conn, user_id)
        if await store.open_challenges(conn) >= store.MAX_OPEN_CHALLENGES:
            raise TOO_MANY_CHALLENGES
        challenge_id, challenge = await store.create_challenge(conn, binding)
        exclude = [k.credential_id for k in await store.active_keys(conn)]
        # TD-07: the authenticator shows the user their own email, opened under their data key.
        user_name = await auth_store.user_email(conn, user_id, service.secrets.pii_kek_bytes)
    options = registration_options(
        config, user_id=user_id, user_name=user_name, challenge=challenge, exclude=exclude
    )
    return JSONResponse({"challenge_id": str(challenge_id), "options": options})


@webauthn_router.post("/register/verify", response_model=RegisteredOut, dependencies=SESSION)
async def register_verify(body: RegisterVerifyIn, request: Request) -> JSONResponse:
    config = config_of(request)
    authz = authz_of(request)
    user_id = user_of(authz)
    label = body.payload.label
    binding = binding_for(
        request, authz, "webauthn.register", body.payload.model_dump(), "register"
    )
    failure: ApiError | None = None
    reason = "challenge"
    async with engine_of(request).begin() as conn:
        await store.as_user(conn, user_id)
        challenge = await store.consume_challenge(conn, body.challenge_id, binding)
        key = None
        if challenge is not None:
            try:
                key = verify_registration(config, body.credential, challenge)
            except CeremonyError:
                reason = "registration"
        active = await store.lock_active_keys(conn)
        if key is None:
            failure = REGISTRATION_FAILED
        elif len(active) >= store.MAX_ACTIVE_KEYS:
            failure, reason = TOO_MANY_KEYS, "too_many_keys"
        elif label in {k.label for k in active}:
            failure, reason = LABEL_TAKEN, "label_taken"
        else:
            try:
                async with conn.begin_nested():
                    await store.insert_key(conn, user_id, label, key)
            except IntegrityError:
                failure, reason = KEY_EXISTS, "key_exists"
        ref = credential_ref(key.credential_id) if key is not None else None
        if failure is not None:
            await audit.record(
                conn, "auth.webauthn.registration_failed", user_id, reason=reason, credential=ref
            )
        else:
            count = len(active) + 1
            stored = await store.key_by_id(conn, key.credential_id)  # type: ignore[union-attr]
            await audit.record(  # the audit row is the last statement (TD-06)
                conn, "auth.webauthn.registered", user_id, credential=ref, label=label, keys=count
            )
    if failure is not None:
        raise failure
    if stored is None:  # inserted in this transaction; anything else is a server error
        raise RuntimeError("the new key was not found after insert")
    out = RegisteredOut(key=_key_out(stored), active_keys=count, backup_registered=count >= 2)
    return JSONResponse(out.model_dump(mode="json"), status_code=HTTPStatus.CREATED)


# Keys --------------------------------------------------------------------------------------------


@webauthn_router.get(
    "/credentials", response_model=list[KeyOut], dependencies=[requires(Declaration.SESSION)]
)
async def credentials(request: Request) -> JSONResponse:
    authz = authz_of(request)
    user_id = user_of(authz)
    async with engine_of(request).begin() as conn:
        await store.as_user(conn, user_id)
        rows = await store.keys(conn)
    return JSONResponse([_key_out(k).model_dump(mode="json") for k in rows])


@webauthn_router.post("/credentials/{credential_id}/revoke", dependencies=SESSION)
async def revoke(
    credential_id: str,
    body: StepUpBody,
    request: Request,
    proof: Annotated[StepUp, step_up("webauthn.revoke")],
) -> JSONResponse:
    raw = decode_credential_id(credential_id)
    if raw is None or body.payload != {"credential_id": credential_id}:
        raise INVALID_PAYLOAD  # the step-up was bound to the payload, which must name this key
    authz = authz_of(request)
    user_id = user_of(authz)
    failure: ApiError | None = None
    async with engine_of(request).begin() as conn:
        await store.as_user(conn, user_id)
        active = await store.lock_active_keys(conn)
        if raw not in {k.credential_id for k in active}:
            failure = NOT_FOUND
        elif len(active) == 1:
            failure = LAST_KEY
        else:
            await store.revoke_key(conn, raw, "user")
            await audit.record(
                conn,
                "auth.webauthn.revoked",
                user_id,
                credential=credential_ref(raw),
                reason="user",
                step_up_credential=credential_ref(proof.credential_id),
            )
    if failure is not None:
        raise failure
    return JSONResponse({"status": "revoked", "active_keys": len(active) - 1})


# Step-up challenge -------------------------------------------------------------------------------


@owner_router.post("/challenge", dependencies=SESSION)
async def challenge(body: ChallengeIn, request: Request) -> JSONResponse:
    config = config_of(request)
    if body.action not in ACTIONS:
        raise UNKNOWN_ACTION
    authz = authz_of(request)
    user_id = user_of(authz)
    binding = binding_for(request, authz, body.action, body.payload, "assert")
    async with engine_of(request).begin() as conn:
        await store.as_user(conn, user_id)
        active = await store.active_keys(conn)
        if not active:
            raise NO_KEYS
        if await store.open_challenges(conn) >= store.MAX_OPEN_CHALLENGES:
            raise TOO_MANY_CHALLENGES
        challenge_id, challenge_bytes = await store.create_challenge(conn, binding)
    options = assertion_options(
        config, challenge=challenge_bytes, allow=[k.credential_id for k in active]
    )
    return JSONResponse(
        {
            "challenge_id": str(challenge_id),
            "action": body.action,
            "payload_hash": binding.payload_hash.hex(),
            "confirmation": ACTIONS[body.action].phrase,
            "expires_in": 120,
            "options": options,
        }
    )


# Test endpoint (local and test only) -------------------------------------------------------------


class PingOut(BaseModel):
    status: Literal["ok"]
    action: str
    payload_hash: str


@ping_router.post("/ping", response_model=PingOut, dependencies=SESSION)
async def ping(body: StepUpBody, proof: Annotated[StepUp, step_up("owner.ping")]) -> JSONResponse:
    del body  # verified by the step-up dependency
    return JSONResponse(
        PingOut(
            status="ok", action=proof.action, payload_hash=proof.payload_hash.hex()
        ).model_dump()
    )
