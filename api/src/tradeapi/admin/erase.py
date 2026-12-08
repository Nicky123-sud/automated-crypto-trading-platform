"""Personal-data erasure by crypto-shredding (TD-07, A48 conditions 2, 5 and 7).

``POST /api/v1/admin/users/{user_id}/erase`` (platform owner, admin context, CSRF):

- **Authorisation:** the platform owner's hardware-key step-up, action ``user.erase``, bound to the
  payload ``{"user_id": ...}``, which must name the user in the path.
- **Idempotency:** an ``Idempotency-Key`` header (a UUID) is required. A repeat for an erased user
  returns the first ``erasure_ref`` and time; a key already used for another user is refused.
- **One transaction** (``platform_erase_user``): disable, revoke sessions and device cookies,
  delete TOTP, WebAuthn keys and challenges, open invitations and login attempts for the email,
  clear used invitations' email hash, clear the email columns, destroy the wrapped data key, write
  the erasure ledger. Either all of it happens or nothing does. The audit row is the last statement
  and carries only the random ``erasure_ref`` and the outcome, never the email, name or user id.
- **Refused:** an unknown user (404), the actor themself and the last platform owner (409).
- Financial and trading records and audit rows are never deleted; they keep the user id only.
- After the commit, Redis keys tied to the user (the viewer-change counter) are deleted.
"""

from __future__ import annotations

from datetime import datetime
from http import HTTPStatus
from typing import Annotated, Final, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Header, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict
from redis.exceptions import RedisError

from tradeapi.admin import store
from tradeapi.admin.routes import VIEWER_KEY_PREFIX
from tradeapi.auth.routes import CSRF, NO_STORE, auth_service, rate_limit
from tradeapi.db import platform_tx
from tradeapi.errors import ApiError
from tradeapi.logging import get_logger
from tradeapi.owner.stepup import INVALID_PAYLOAD, StepUpBody, authz_of, user_of, verify_step_up
from tradeapi.rbac import Declaration, requires

__all__ = ["admin_router"]

log = get_logger("tradeapi.admin.erase")

NOT_FOUND: Final = ApiError(HTTPStatus.NOT_FOUND, "not_found", "Not found")
CANNOT_ERASE_SELF: Final = ApiError(
    HTTPStatus.CONFLICT, "cannot_change_self", "You cannot erase yourself here"
)
LAST_OWNER: Final = ApiError(
    HTTPStatus.CONFLICT, "last_owner", "The last platform owner cannot be erased"
)
KEY_REUSED: Final = ApiError(
    HTTPStatus.CONFLICT, "idempotency_key_reused", "That idempotency key was used for another user"
)
KEY_REQUIRED: Final = ApiError(
    HTTPStatus.UNPROCESSABLE_ENTITY,
    "idempotency_key_required",
    "An Idempotency-Key header (a UUID) is required",
)

admin_router = APIRouter(prefix="/api/v1/admin", tags=["admin"], dependencies=[Depends(rate_limit)])


class ErasePayload(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    user_id: UUID


class ErasedOut(BaseModel):
    status: Literal["erased", "already_erased"]
    erasure_ref: UUID
    erased_at: datetime


def _idempotency_key(raw: str | None) -> UUID:
    try:
        return UUID(raw or "")
    except ValueError:
        raise KEY_REQUIRED from None


async def _forget_in_redis(request: Request, user_id: UUID) -> None:
    """Best effort after the commit: Redis holds no personal data, only counters keyed on ids."""
    redis = auth_service(request).redis
    try:
        async for key in redis.scan_iter(match=f"{VIEWER_KEY_PREFIX}{user_id}:*"):
            await redis.delete(key)
    except (RedisError, OSError, TimeoutError) as exc:
        log.warning("erasure_cache_cleanup_failed", error_type=type(exc).__name__)


@admin_router.post(
    "/users/{user_id}/erase",
    response_model=ErasedOut,
    dependencies=[*CSRF, requires(Declaration.PLATFORM_OWNER)],
)
async def erase(
    user_id: UUID,
    body: StepUpBody,
    request: Request,
    idempotency_key: Annotated[str | None, Header()] = None,
) -> JSONResponse:
    key = _idempotency_key(idempotency_key)
    try:
        payload = ErasePayload.model_validate(body.payload)
    except ValueError:
        raise INVALID_PAYLOAD from None
    if payload.user_id != user_id:
        raise INVALID_PAYLOAD  # the step-up is bound to the payload, which must name this user
    await verify_step_up(request, "user.erase", body.payload, body.step_up)
    authz = authz_of(request)
    actor = user_of(authz)
    async with platform_tx(auth_service(request).engine, authz) as conn:
        outcome = await store.erase_user(conn, actor, user_id, key)
        await store.record_admin(  # last statement; the reference only (condition 5)
            conn,
            "admin.user.erased",
            actor,
            None,
            erasure_ref=str(outcome.erasure_ref) if outcome.erasure_ref else None,
            result=outcome.result,
        )
    if outcome.result == "not_found":
        raise NOT_FOUND
    if outcome.result == "self":
        raise CANNOT_ERASE_SELF
    if outcome.result == "last_owner":
        raise LAST_OWNER
    if outcome.result == "key_reused":
        raise KEY_REUSED
    if outcome.erasure_ref is None or outcome.erased_at is None:
        raise RuntimeError("erasure without a reference")
    await _forget_in_redis(request, user_id)
    out = ErasedOut(
        status="erased" if outcome.result == "ok" else "already_erased",
        erasure_ref=outcome.erasure_ref,
        erased_at=outcome.erased_at,
    )
    return JSONResponse(out.model_dump(mode="json"), headers=NO_STORE)
