"""S3-10: the research catalog in PostgreSQL (migration 0011): grants, append-only, orphan objects.

Needs ``DATABASE_URL`` (an owner connection); CI's quality job provides it. Without it the module
skips, unless ``REQUIRE_DB=1``, in which case it fails. Every test runs in a rolled-back
transaction.
"""

from __future__ import annotations

import os
from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from backtest.store import LocalStore, Manifest, sha256_hex
from backtest.store.catalog import (
    OrphanObjectError,
    Run,
    record_artifact,
    record_run,
    store_and_record,
)
from sqlalchemy import Connection, create_engine, text
from sqlalchemy.exc import DBAPIError

URL = os.environ.get("DATABASE_URL")
if not URL:
    if os.environ.get("REQUIRE_DB") == "1":
        raise RuntimeError("REQUIRE_DB=1 but DATABASE_URL is not set")
    pytest.skip("DATABASE_URL not set; catalog tests run in CI", allow_module_level=True)

ALEMBIC_INI = Path(__file__).resolve().parents[2] / "db" / "alembic.ini"
START = datetime(2026, 1, 1, tzinfo=UTC)
END = datetime(2026, 6, 1, tzinfo=UTC)


@pytest.fixture(scope="module", autouse=True)
def migrated() -> None:
    command.upgrade(Config(str(ALEMBIC_INI)), "head")


@pytest.fixture
def conn() -> Iterator[Connection]:
    assert URL is not None
    engine = create_engine(URL)
    with engine.connect() as connection:
        transaction = connection.begin()
        yield connection
        transaction.rollback()
    engine.dispose()


def run(**overrides: object) -> Run:
    fields: dict[str, object] = {
        "strategy": "ema_rsi_trend",
        "run_kind": "backtest",
        "period_start": START,
        "period_end": END,
        "pairs": ("BTC/USDT",),
        "config_hash": "c" * 64,
        "inputs_hash": "d" * 64,
        "verdict": "fail",
        "metrics": {"sharpe": "-0.31", "max_drawdown": "0.142"},
    }
    fields.update(overrides)
    return Run(**fields)  # type: ignore[arg-type]


def as_role(conn: Connection, role: str) -> None:
    conn.execute(text("RESET ROLE"))
    conn.execute(text(f'SET LOCAL ROLE "{role}"'))


def test_research_app_appends_and_reads(conn: Connection) -> None:
    manifest = Manifest.new(b"report", "report")
    as_role(conn, "research_app")
    record_artifact(conn, manifest, "file", f"{manifest.sha256[:2]}/{manifest.sha256}")
    run_id = record_run(conn, run(), manifest.sha256)
    stored = conn.execute(
        text("SELECT verdict, metrics, pairs FROM research_runs WHERE id = :i"), {"i": run_id}
    ).one()
    assert stored[0] == "fail"
    assert stored[1] == {"sharpe": "-0.31", "max_drawdown": "0.142"}  # strings, never floats
    assert stored[2] == ["BTC/USDT"]


@pytest.mark.parametrize("table", ["research_artifacts", "research_runs"])
def test_rows_are_append_only_even_for_the_owner(conn: Connection, table: str) -> None:
    manifest = Manifest.new(b"x", "log")
    record_artifact(conn, manifest, "file", f"{manifest.sha256[:2]}/{manifest.sha256}")
    record_run(conn, run(), manifest.sha256)
    for sql in (f"UPDATE {table} SET created_at = now()", f"DELETE FROM {table}"):  # noqa: S608
        with pytest.raises(DBAPIError, match="append-only"), conn.begin_nested():
            conn.execute(text(sql))


def test_api_app_reads_but_cannot_write(conn: Connection) -> None:
    as_role(conn, "api_app")
    conn.execute(text("SELECT count(*) FROM research_runs")).scalar_one()
    with pytest.raises(DBAPIError, match="permission denied"), conn.begin_nested():
        record_artifact(conn, Manifest.new(b"y", "log"), "file", "y" * 64)


def test_research_app_cannot_update_or_delete(conn: Connection) -> None:
    as_role(conn, "research_app")
    for sql in ("UPDATE research_runs SET verdict = 'pass'", "DELETE FROM research_artifacts"):
        with pytest.raises(DBAPIError, match="permission denied"), conn.begin_nested():
            conn.execute(text(sql))


def test_roles_and_grants(conn: Connection) -> None:
    login, bypass, superuser = conn.execute(
        text(
            "SELECT rolcanlogin, rolbypassrls, rolsuper FROM pg_roles"
            " WHERE rolname = 'research_app'"
        )
    ).one()
    assert (login, bypass, superuser) == (False, False, False)
    grants = conn.execute(
        text(
            "SELECT grantee, table_name, privilege_type FROM information_schema.role_table_grants"
            " WHERE table_name IN ('research_artifacts', 'research_runs')"
            " AND grantee IN ('research_app', 'api_app', 'trading_app', 'PUBLIC')"
        )
    ).all()
    assert {(g, p) for g, _, p in grants} == {
        ("research_app", "INSERT"),
        ("research_app", "SELECT"),
        ("api_app", "SELECT"),
    }


@pytest.mark.parametrize(
    "bad",
    [
        {"pairs": ("DOGE/USDT",)},
        {"pairs": ()},
        {"metrics": {"sharpe": 1.5}},
        {"metrics": {"sharpe": "1e3"}},
        {"period_start": datetime(2026, 1, 1)},  # noqa: DTZ001 - naive on purpose
    ],
)
def test_a_run_refuses_bad_values_before_the_database(bad: dict[str, object]) -> None:
    with pytest.raises(ValueError):
        run(**bad)


def test_store_and_record_catalogs_the_object_and_the_run(tmp_path: Path, conn: Connection) -> None:
    store = LocalStore(tmp_path)
    manifest, run_id = store_and_record(store, conn, "report", b"verdict: fail", run=run())
    assert run_id is not None
    row = conn.execute(
        text("SELECT backend, object_key, size_bytes FROM research_artifacts WHERE sha256 = :s"),
        {"s": manifest.sha256},
    ).one()
    assert tuple(row) == ("file", f"{manifest.sha256[:2]}/{manifest.sha256}", 13)


def test_a_failed_catalog_insert_reports_the_orphan_object(
    tmp_path: Path, conn: Connection
) -> None:
    store = LocalStore(tmp_path)
    as_role(conn, "api_app")  # cannot insert: the catalog write fails after the object is stored
    data = b"orphaned report"
    with pytest.raises(OrphanObjectError) as raised:
        store_and_record(store, conn, "report", data, run=run())
    assert raised.value.sha256 == sha256_hex(data)
    assert store.get(raised.value.sha256) == data  # the object exists; the run is not complete
