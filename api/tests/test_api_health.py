"""Liveness, readiness with dependencies up and down, real check builders, docs exposure."""

from __future__ import annotations

import asyncio
import time
from pathlib import Path
from types import TracebackType
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from tradeapi.app import create_app, create_app_from_env
from tradeapi.health import (
    MigrationsNotAtHeadError,
    database_check,
    migration_heads,
    migrations_check,
    redis_check,
    run_checks,
)
from tradeapi.logging import configure_logging

from .conftest import AppFactory, LogCapture, all_ok, failing_check, make_settings, ok_check

MIGRATIONS = Path(__file__).resolve().parents[2] / "db" / "migrations"
READY_OK = {"status": "ready", "checks": {"database": "ok", "redis": "ok", "migrations": "ok"}}


def test_health_is_ok_without_dependencies(client_for: AppFactory) -> None:
    down = dict.fromkeys(("database", "redis", "migrations"), failing_check)
    client = client_for(checks=down)
    response = client.get("/api/v1/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_ready_returns_200_when_every_dependency_is_up(client_for: AppFactory) -> None:
    response = client_for(checks=all_ok()).get("/api/v1/ready")
    assert response.status_code == 200
    assert response.json() == READY_OK


@pytest.mark.parametrize("down", ["database", "redis", "migrations"])
def test_ready_returns_503_naming_the_failing_check(
    client_for: AppFactory, logs: LogCapture, down: str
) -> None:
    checks = all_ok()
    checks[down] = failing_check
    response = client_for(checks=checks).get("/api/v1/ready")
    assert response.status_code == 503
    body = response.json()
    assert body["status"] == "not_ready"
    assert body["checks"][down] == "fail"
    assert all(v == "ok" for k, v in body["checks"].items() if k != down)
    # Never a connection string or error text, in the body or the log.
    assert "postgresql" not in response.text
    assert "could not connect" not in response.text
    assert "leaked-pw" not in logs.text
    failure = next(r for r in logs.records() if r["event"] == "readiness_check_failed")
    assert failure["check"] == down
    assert failure["error_type"] == "ConnectionError"


def test_ready_goes_from_503_to_200_when_the_database_returns(client_for: AppFactory) -> None:
    state = {"up": False}

    async def database() -> None:
        if not state["up"]:
            raise ConnectionError("stopped")

    checks = all_ok()
    checks["database"] = database
    client = client_for(checks=checks)
    assert client.get("/api/v1/ready").status_code == 503
    state["up"] = True
    assert client.get("/api/v1/ready").status_code == 200


def test_hanging_dependency_fails_within_the_timeout(client_for: AppFactory) -> None:
    async def hangs() -> None:
        await asyncio.sleep(30)

    checks = {"database": hangs, "redis": hangs, "migrations": hangs}
    client = client_for(checks=checks, settings=make_settings(readiness_timeout_seconds=0.2))
    started = time.perf_counter()
    response = client.get("/api/v1/ready")
    elapsed = time.perf_counter() - started
    assert response.status_code == 503
    assert set(response.json()["checks"].values()) == {"fail"}
    assert elapsed < 2.0, "checks run concurrently, each bounded by the timeout"


def test_run_checks_reports_each_result() -> None:
    results = asyncio.run(run_checks({"a": ok_check, "b": failing_check}, timeout=1.0))
    assert results == {"a": "ok", "b": "fail"}


class _FakeResult:
    def __init__(self, rows: list[tuple[str]]) -> None:
        self._rows = rows

    def __iter__(self) -> Any:
        return iter(self._rows)


class _FakeConn:
    def __init__(self, rows: list[tuple[str]], error: Exception | None) -> None:
        self.rows = rows
        self.error = error
        self.sql: list[str] = []

    async def __aenter__(self) -> _FakeConn:
        if self.error is not None:
            raise self.error
        return self

    async def __aexit__(
        self, et: type[BaseException] | None, e: BaseException | None, tb: TracebackType | None
    ) -> None:
        return None

    async def execute(self, statement: Any) -> _FakeResult:
        self.sql.append(str(statement))
        return _FakeResult(self.rows)


class _FakeEngine:
    def __init__(self, rows: list[tuple[str]] | None = None, error: Exception | None = None):
        self.conn = _FakeConn(rows or [], error)

    def connect(self) -> _FakeConn:
        return self.conn


class _FakeRedis:
    def __init__(self, error: Exception | None = None) -> None:
        self.error = error

    async def ping(self) -> bool:
        if self.error is not None:
            raise self.error
        return True


def test_database_check_runs_select_one() -> None:
    engine = _FakeEngine()
    asyncio.run(database_check(engine)())  # type: ignore[arg-type]
    assert engine.conn.sql == ["SELECT 1"]


def test_database_check_raises_when_unreachable() -> None:
    engine = _FakeEngine(error=OSError("refused"))
    with pytest.raises(OSError, match="refused"):
        asyncio.run(database_check(engine)())  # type: ignore[arg-type]


def test_redis_check() -> None:
    asyncio.run(redis_check(_FakeRedis())())  # type: ignore[arg-type]
    with pytest.raises(ConnectionError):
        asyncio.run(redis_check(_FakeRedis(ConnectionError()))())  # type: ignore[arg-type]


def test_migration_heads_reads_the_repository_scripts() -> None:
    heads = migration_heads(MIGRATIONS)
    versions = {p.stem.split("_", 1)[0] for p in (MIGRATIONS / "versions").glob("[0-9]*.py")}
    assert len(heads) == 1
    assert heads <= versions  # one linear head, taken from the scripts in the repository


def test_migrations_check_passes_at_head() -> None:
    head = next(iter(migration_heads(MIGRATIONS)))
    engine = _FakeEngine(rows=[(head,)])
    asyncio.run(migrations_check(engine, MIGRATIONS)())  # type: ignore[arg-type]
    assert engine.conn.sql == ["SELECT version_num FROM alembic_version"]


@pytest.mark.parametrize("rows", [[], [("0000-old",)]])
def test_migrations_check_fails_when_not_at_head(rows: list[tuple[str]]) -> None:
    engine = _FakeEngine(rows=rows)
    with pytest.raises(MigrationsNotAtHeadError):
        asyncio.run(migrations_check(engine, MIGRATIONS)())  # type: ignore[arg-type]


def test_migrations_check_fails_without_scripts(tmp_path: Path) -> None:
    engine = _FakeEngine(rows=[("0001",)])
    with pytest.raises(Exception):  # noqa: B017  # any error means "not ready"
        asyncio.run(migrations_check(engine, tmp_path / "missing")())  # type: ignore[arg-type]


def test_real_checks_fail_closed_when_nothing_is_listening(logs: LogCapture) -> None:
    """Without injected checks the app builds real ones; nothing listens on port 1."""
    app = create_app(make_settings(readiness_timeout_seconds=1.0, migrations_dir=MIGRATIONS))
    configure_logging("INFO", stream=logs.stream)
    with TestClient(app) as client:
        response = client.get("/api/v1/ready")
    assert response.status_code == 503
    assert response.json()["checks"] == {"database": "fail", "redis": "fail", "migrations": "fail"}
    assert "placeholder-pw" not in response.text
    assert "placeholder-pw" not in logs.text
    assert "127.0.0.1" not in response.text


def test_docs_are_disabled_outside_local(client_for: AppFactory) -> None:
    client = client_for(settings=make_settings(env="production"))
    assert client.get("/api/docs").status_code == 404
    assert client.get("/api/openapi.json").status_code == 404
    assert client.get("/redoc").status_code == 404
    assert client.app.debug is False  # type: ignore[attr-defined]


def test_docs_are_served_in_local(client_for: AppFactory) -> None:
    client = client_for(settings=make_settings(env="local"))
    assert client.get("/api/docs").status_code == 200
    schema = client.get("/api/openapi.json").json()
    assert "/api/v1/ready" in schema["paths"]


def test_create_app_from_env(settings_env: None) -> None:
    assert isinstance(create_app_from_env(), FastAPI)


def test_create_app_from_env_exits_without_settings() -> None:
    with pytest.raises(SystemExit):
        create_app_from_env()
