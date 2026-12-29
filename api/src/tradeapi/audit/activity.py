"""The activity log, read only (S2-21, #294; FR-31, A27).

- ``GET /api/v1/accounts/{account_id}/activity`` (``account_viewer``): the session account's own
  audit events. Any other id is 404, as the other account routes answer.
- ``GET /api/v1/platform/activity`` (``platform_owner``): the platform's own events, which belong
  to no account. An account's events are never mixed in.

Both: newest first, ``limit`` 1 to 100 (default 50), an opaque ``cursor``, and the filters ``type``
(a category), ``since`` and ``until``. Row-level security decides which rows exist for the caller;
the account query names the account as well. Each event is described from ``audit.catalogue``, which
also lists the only detail fields that are served. **Never** served: an address, a user agent, a
key, a hash (the chain's included), an email, a user id (the platform owner sees the id of the user
who acted) or an unlisted detail.

Nothing here writes: ``api_app`` has no INSERT, UPDATE or DELETE on ``audit_log``.
"""

from __future__ import annotations

import base64
import binascii
from dataclasses import dataclass
from datetime import datetime
from http import HTTPStatus
from typing import Annotated, Any, Final, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import JSONResponse
from pydantic import AwareDatetime, BaseModel, ConfigDict
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncConnection

from tradeapi.audit.catalogue import EVENTS, OTHER, Category, event_of, shown
from tradeapi.auth.routes import NO_STORE, auth_service, rate_limit
from tradeapi.db import account_tx, platform_tx
from tradeapi.errors import ApiError
from tradeapi.owner.stepup import authz_of
from tradeapi.rbac import Declaration, requires

__all__ = ["DEFAULT_LIMIT", "MAX_LIMIT", "platform_read_router", "router"]

MAX_LIMIT: Final = 100
DEFAULT_LIMIT: Final = 50
MAX_CURSOR: Final = 40
MAX_BIGINT: Final = 2**63 - 1

NOT_FOUND: Final = ApiError(HTTPStatus.NOT_FOUND, "not_found", "Not found")
INVALID_CURSOR: Final = ApiError(
    HTTPStatus.UNPROCESSABLE_ENTITY, "invalid_cursor", "The cursor is not valid"
)
UNAVAILABLE: Final = ApiError(
    HTTPStatus.SERVICE_UNAVAILABLE, "unavailable", "The activity log is unavailable"
)

router = APIRouter(prefix="/api/v1", tags=["activity"], dependencies=[Depends(rate_limit)])
# Without the login limiter, as in TD-10: the platform home reads it (S2-26).
platform_read_router = APIRouter(prefix="/api/v1", tags=["activity"])

# Fully literal statements: bound values only. Rows are written under one lock (the hash chain), so
# the id is also the order in time, and paging by id alone never skips or repeats a row.
_ACCOUNT: Final = text(
    "SELECT id, occurred_at, actor, action, actor_user_id, details FROM audit_log"
    " WHERE account_id = :account AND id < :before"
    " AND (CAST(:actions AS text[]) IS NULL OR (action = ANY(:actions)) <> :others)"
    " AND (CAST(:since AS timestamptz) IS NULL OR occurred_at >= :since)"
    " AND (CAST(:until AS timestamptz) IS NULL OR occurred_at < :until)"
    " ORDER BY id DESC LIMIT :limit"
)
_PLATFORM: Final = text(
    "SELECT id, occurred_at, actor, action, actor_user_id, details FROM audit_log"
    " WHERE account_id IS NULL AND id < :before"
    " AND (CAST(:actions AS text[]) IS NULL OR (action = ANY(:actions)) <> :others)"
    " AND (CAST(:since AS timestamptz) IS NULL OR occurred_at >= :since)"
    " AND (CAST(:until AS timestamptz) IS NULL OR occurred_at < :until)"
    " ORDER BY id DESC LIMIT :limit"
)
_NOW: Final = text("SELECT now()")

By = Literal["you", "another user", "platform owner", "risk service", "bot", "system"]
# audit_log.actor is written by our own code; anything not known here is shown as "system".
_ACTORS: Final[dict[str, By]] = {
    "platform owner": "platform owner",
    "risk service": "risk service",
    "engine": "bot",
}


class ActivityOut(BaseModel):
    """One event. ``reference`` is what a user quotes when they ask about it."""

    model_config = ConfigDict(extra="forbid")

    reference: str
    at: datetime
    type: Category
    severity: Literal["info", "warning", "critical"]
    description: str
    by: By
    details: dict[str, str]


class PlatformActivityOut(ActivityOut):
    user_id: UUID | None


class ActivityPage(BaseModel):
    items: list[ActivityOut]
    next_cursor: str | None
    as_of: datetime


class PlatformActivityPage(BaseModel):
    items: list[PlatformActivityOut]
    next_cursor: str | None
    as_of: datetime


@dataclass(frozen=True)
class Filters:
    limit: int
    before: int
    type: Category | None
    since: datetime | None
    until: datetime | None

    def bound(self) -> dict[str, Any]:
        """The query's values. "system" also holds every action the catalogue does not know, so it
        is asked for as "none of the others"."""
        others = self.type == OTHER.category
        actions = None
        if self.type is not None:
            actions = [a for a, e in EVENTS.items() if (e.category == self.type) != others]
        return {
            "before": self.before,
            "actions": actions,
            "others": others,
            "since": self.since,
            "until": self.until,
            "limit": self.limit + 1,
        }


def encode_cursor(row_id: int) -> str:
    return base64.urlsafe_b64encode(str(row_id).encode()).decode().rstrip("=")


def decode_cursor(cursor: str | None) -> int:
    if cursor is None:
        return MAX_BIGINT
    try:
        key = base64.urlsafe_b64decode(cursor + "=" * (-len(cursor) % 4)).decode("ascii")
    except (binascii.Error, ValueError):
        raise INVALID_CURSOR from None
    if not key.isdigit() or len(key) > 19 or int(key) > MAX_BIGINT:
        raise INVALID_CURSOR
    return int(key)


def filters(
    limit: Annotated[int, Query(ge=1, le=MAX_LIMIT)] = DEFAULT_LIMIT,
    cursor: Annotated[str | None, Query(max_length=MAX_CURSOR)] = None,
    type: Annotated[Category | None, Query()] = None,
    since: Annotated[AwareDatetime | None, Query()] = None,
    until: Annotated[AwareDatetime | None, Query()] = None,
) -> Filters:
    return Filters(limit, decode_cursor(cursor), type, since, until)


def _by(actor: str, actor_user_id: UUID | None, reader: UUID | None) -> By:
    if actor_user_id is not None and actor_user_id == reader:
        return "you"
    if actor in _ACTORS:
        return _ACTORS[actor]
    return "system" if actor_user_id is None else "another user"


def _item(row: Any, reader: UUID | None) -> dict[str, Any]:
    event = event_of(row.action)
    return {
        "reference": str(row.id),
        "at": row.occurred_at,
        "type": event.category,
        "severity": event.severity,
        "description": event.description,
        "by": _by(row.actor, row.actor_user_id, reader),
        "details": shown(row.action, row.details),
    }


async def _page(
    conn: AsyncConnection, statement: Any, wanted: Filters, **values: Any
) -> tuple[list[Any], str | None, datetime]:
    rows = list(await conn.execute(statement, {**wanted.bound(), **values}))
    as_of: datetime = (await conn.execute(_NOW)).scalar_one()
    page = rows[: wanted.limit]
    more = len(rows) > wanted.limit
    return page, encode_cursor(page[-1].id) if more else None, as_of


Wanted = Annotated[Filters, Depends(filters)]


@router.get(
    "/accounts/{account_id}/activity",
    response_model=ActivityPage,
    dependencies=[requires(Declaration.ACCOUNT_VIEWER)],
)
async def account_activity(account_id: UUID, request: Request, wanted: Wanted) -> JSONResponse:
    authz = authz_of(request)
    if account_id != authz.active_account_id:
        raise NOT_FOUND  # another account's events are not found
    try:
        async with account_tx(auth_service(request).engine, authz) as conn:
            rows, cursor, as_of = await _page(conn, _ACCOUNT, wanted, account=account_id)
    except (DBAPIError, OSError):
        raise UNAVAILABLE from None  # never an empty list
    items = [ActivityOut(**_item(row, authz.user_id)) for row in rows]
    out = ActivityPage(items=items, next_cursor=cursor, as_of=as_of)
    return JSONResponse(out.model_dump(mode="json"), headers=NO_STORE)


@platform_read_router.get(
    "/platform/activity",
    response_model=PlatformActivityPage,
    dependencies=[requires(Declaration.PLATFORM_OWNER)],
)
async def platform_activity(request: Request, wanted: Wanted) -> JSONResponse:
    authz = authz_of(request)
    try:
        async with platform_tx(auth_service(request).engine, authz) as conn:
            rows, cursor, as_of = await _page(conn, _PLATFORM, wanted)
    except (DBAPIError, OSError):
        raise UNAVAILABLE from None
    items = [
        PlatformActivityOut(**_item(row, authz.user_id), user_id=row.actor_user_id) for row in rows
    ]
    out = PlatformActivityPage(items=items, next_cursor=cursor, as_of=as_of)
    return JSONResponse(out.model_dump(mode="json"), headers=NO_STORE)
