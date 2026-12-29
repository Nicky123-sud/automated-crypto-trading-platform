"""A forgotten password: the person asks for a reset link by email (S6-18, #499).

- ``POST /api/v1/auth/forgot-password`` (``public``, CSRF): takes an email and always gives the
  same answer (A50). It looks nothing up: the work happens afterwards, in
  :mod:`tradeapi.auth.reset_mail`. At most :data:`PER_ADDRESS` requests an hour for each client
  address, on top of the limit of every auth route.
- ``GET /api/v1/auth/options`` (``public``): whether such emails are switched on, so that the
  sign-in page offers what works. While they are off, the request is refused for every address
  alike, and the platform owner's own link (TD-54) is the way.

The link opens the same page and route as the platform owner's link: it needs the email, a new
password and a fresh authenticator code.
"""

from __future__ import annotations

from http import HTTPStatus
from typing import Final, Literal

from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field
from redis.exceptions import RedisError

from tradeapi.auth.ratelimit import RateLimiter
from tradeapi.auth.reset_mail import Asked
from tradeapi.auth.routes import (
    CSRF,
    NO_STORE,
    RATE_LIMITED,
    UNAVAILABLE,
    Service,
    log,
    rate_limit,
)
from tradeapi.errors import ApiError
from tradeapi.rbac import Declaration, requires

__all__ = ["EMAIL_OFF", "PER_ADDRESS", "router"]

PER_ADDRESS: Final = 10
WINDOW_SECONDS: Final = 3600
KEY_PREFIX: Final = "tradeapi:rl:forgot:"
EMAIL_OFF: Final = ApiError(
    HTTPStatus.CONFLICT, "reset_email_off", "Ask the person who invited you for a reset link"
)

router = APIRouter(prefix="/api/v1/auth", tags=["auth"])


class ForgotIn(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    email: str = Field(min_length=3, max_length=320)


class ForgotOut(BaseModel):
    status: Literal["accepted"]


class OptionsOut(BaseModel):
    reset_by_email: bool


@router.get("/options", response_model=OptionsOut, dependencies=[requires(Declaration.PUBLIC)])
async def options(service: Service) -> OptionsOut:
    return OptionsOut(reset_by_email=service.outbox is not None)


@router.post(
    "/forgot-password",
    response_model=ForgotOut,
    status_code=HTTPStatus.ACCEPTED,
    dependencies=[Depends(rate_limit), *CSRF, requires(Declaration.PUBLIC)],
)
async def forgot_password(body: ForgotIn, request: Request, service: Service) -> JSONResponse:
    if service.outbox is None:
        raise EMAIL_OFF
    ip_hash = service.ip_hash(request)
    limiter = RateLimiter(service.redis, PER_ADDRESS, WINDOW_SECONDS, service.clock, KEY_PREFIX)
    try:
        allowed = await limiter.allow(ip_hash)
    except (RedisError, OSError, TimeoutError) as exc:
        log.warning("rate_limiter_unavailable", error_type=type(exc).__name__)
        raise UNAVAILABLE from None
    if not allowed:
        raise RATE_LIMITED
    service.outbox.add(Asked(service.email_hash(body.email), ip_hash))
    return JSONResponse(
        ForgotOut(status="accepted").model_dump(),
        status_code=HTTPStatus.ACCEPTED,
        headers=NO_STORE,
    )
