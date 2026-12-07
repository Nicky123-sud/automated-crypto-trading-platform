"""Liveness (``/api/v1/health``) and readiness (``/api/v1/ready``).

Liveness checks nothing outside the process. Readiness runs every dependency check concurrently,
each bounded by the readiness timeout (2 s at most), and reports only ``ok`` or ``fail`` per check:
never a connection string or error text. The cause of a failure is logged as the exception type.
"""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable, Mapping
from http import HTTPStatus
from pathlib import Path
from typing import Literal

from alembic.script import ScriptDirectory
from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from redis.asyncio import Redis
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from tradeapi.logging import get_logger
from tradeapi.rbac import Declaration, requires

Check = Callable[[], Awaitable[None]]
"""A readiness check: returns on success, raises on failure."""

CheckResult = Literal["ok", "fail"]
CHECK_NAMES = ("database", "redis", "migrations")

log = get_logger("tradeapi.health")
router = APIRouter(prefix="/api/v1", tags=["health"])


class HealthBody(BaseModel):
    status: Literal["ok"]


class ReadyBody(BaseModel):
    status: Literal["ready", "not_ready"]
    checks: dict[str, CheckResult]


class MigrationsNotAtHeadError(RuntimeError):
    """The database revision differs from the migration scripts' head."""


def database_check(engine: AsyncEngine) -> Check:
    async def check() -> None:
        async with engine.connect() as conn:
            await conn.execute(text("SELECT 1"))

    return check


def redis_check(client: Redis) -> Check:
    async def check() -> None:
        await client.ping()

    return check


def migration_heads(migrations_dir: Path) -> frozenset[str]:
    """Head revision(s) of the Alembic scripts in ``migrations_dir``."""
    return frozenset(ScriptDirectory(str(migrations_dir)).get_heads())


def migrations_check(engine: AsyncEngine, migrations_dir: Path) -> Check:
    async def check() -> None:
        # Read the scripts on every check, so a missing directory fails readiness, not start-up.
        expected = await asyncio.to_thread(migration_heads, migrations_dir)
        async with engine.connect() as conn:
            rows = await conn.execute(text("SELECT version_num FROM alembic_version"))
            current = frozenset(str(row[0]) for row in rows)
        if not expected or current != expected:
            raise MigrationsNotAtHeadError

    return check


async def _run(name: str, check: Check, timeout: float) -> CheckResult:
    try:
        await asyncio.wait_for(check(), timeout=timeout)
    except Exception as exc:  # any failure, including a timeout, means "not ready"
        log.warning("readiness_check_failed", check=name, error_type=type(exc).__name__)
        return "fail"
    return "ok"


async def run_checks(checks: Mapping[str, Check], timeout: float) -> dict[str, CheckResult]:
    names = list(checks)
    results = await asyncio.gather(*(_run(n, checks[n], timeout) for n in names))
    return dict(zip(names, results, strict=True))


@router.get("/health", response_model=HealthBody, dependencies=[requires(Declaration.PUBLIC)])
async def health() -> HealthBody:
    return HealthBody(status="ok")


@router.get(
    "/ready",
    response_model=ReadyBody,
    responses={HTTPStatus.SERVICE_UNAVAILABLE: {"model": ReadyBody}},
    dependencies=[requires(Declaration.PUBLIC)],
)
async def ready(request: Request) -> JSONResponse:
    checks: Mapping[str, Check] = request.app.state.readiness_checks
    timeout: float = request.app.state.readiness_timeout
    results = await run_checks(checks, timeout)
    ok = all(r == "ok" for r in results.values())
    body = ReadyBody(status="ready" if ok else "not_ready", checks=results)
    status = HTTPStatus.OK if ok else HTTPStatus.SERVICE_UNAVAILABLE
    return JSONResponse(status_code=status, content=body.model_dump())
