"""What changed in the caller's own sign-in details (TD-31 Part C, #254, A82; migration 0049).

- ``GET /api/v1/auth/notices``: the signed-in person's own notices, newest first: kind and time,
  nothing else. No parameter names a user, so there is nobody else to ask about, in either view.
  Every page reads it once a minute for the bell, so it does not use up the sign-in limit.
- ``POST /api/v1/auth/notices/seen`` (CSRF): the person has seen the list whose newest notice has
  this time. A later one stays unseen. No notice is ever removed by it.

The events themselves are written where they happen, as audit rows; nothing is written here.
"""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse
from pydantic import AwareDatetime, BaseModel, ConfigDict
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from tradeapi.auth import sessions as store
from tradeapi.auth.routes import (
    CSRF,
    NO_STORE,
    NOT_FOUND,
    UNAVAILABLE,
    Service,
    _signed_in,
    rate_limit,
)
from tradeapi.logging import get_logger
from tradeapi.rbac import Declaration, requires

__all__ = ["read_router", "router"]

log = get_logger("tradeapi.auth.notices")

read_router = APIRouter(prefix="/api/v1/auth", tags=["auth"])
router = APIRouter(prefix="/api/v1/auth", tags=["auth"], dependencies=[Depends(rate_limit)])

Kind = Literal[
    "password_changed",
    "password_reset",
    "key_added",
    "key_removed",
    "keys_reset",
    "key_copied",
    "code_reused",
]


class NoticeOut(BaseModel):
    model_config = ConfigDict(extra="forbid")

    kind: Kind
    occurred_at: datetime
    seen: bool


class NoticesOut(BaseModel):
    model_config = ConfigDict(extra="forbid")

    notices: list[NoticeOut]
    unseen: int
    as_of: datetime


class SeenIn(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    newest: AwareDatetime


class SeenOut(BaseModel):
    status: Literal["seen"]


@read_router.get(
    "/notices", response_model=NoticesOut, dependencies=[requires(Declaration.SESSION)]
)
async def own_notices(request: Request, service: Service) -> JSONResponse:
    try:
        async with service.engine.begin() as conn:
            await _signed_in(conn, service, request)
            found = await conn.execute(
                text("SELECT kind, occurred_at, seen FROM auth_own_notices()")
            )
            rows = [
                NoticeOut(kind=kind, occurred_at=at, seen=seen) for kind, at, seen in found.all()
            ]
            now = await store.db_now(conn)
    except (SQLAlchemyError, OSError) as exc:  # never an empty list that looks like "nothing"
        log.warning("notices_read_unavailable", error_type=type(exc).__name__)
        raise UNAVAILABLE from None
    out = NoticesOut(notices=rows, unseen=sum(not n.seen for n in rows), as_of=now)
    return JSONResponse(out.model_dump(mode="json"), headers=NO_STORE)


@router.post(
    "/notices/seen", response_model=SeenOut, dependencies=[*CSRF, requires(Declaration.SESSION)]
)
async def notices_seen(body: SeenIn, request: Request, service: Service) -> JSONResponse:
    async with service.engine.begin() as conn:
        await _signed_in(conn, service, request)
        known: bool = (
            await conn.execute(text("SELECT auth_own_notices_seen(:n)"), {"n": body.newest})
        ).scalar_one()
    if not known:
        raise NOT_FOUND
    return JSONResponse(SeenOut(status="seen").model_dump(), headers=NO_STORE)
