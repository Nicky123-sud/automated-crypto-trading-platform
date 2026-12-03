"""Migration tests against a real TimescaleDB (S1-05).

Needs DATABASE_URL for an owner/superuser connection to an empty database. Without it the tests
skip, unless REQUIRE_DB=1 (set in CI), in which case they fail.
"""

from __future__ import annotations

import os
from collections.abc import Iterator
from decimal import Decimal
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import Connection, create_engine, text
from sqlalchemy.exc import DBAPIError

ALEMBIC_INI = Path(__file__).resolve().parents[1] / "alembic.ini"
URL = os.environ.get("DATABASE_URL")

if not URL:
    if os.environ.get("REQUIRE_DB") == "1":
        raise RuntimeError("REQUIRE_DB=1 but DATABASE_URL is not set")
    pytest.skip("DATABASE_URL not set; database tests run in CI", allow_module_level=True)


def alembic_config() -> Config:
    return Config(str(ALEMBIC_INI))


@pytest.fixture(scope="module", autouse=True)
def migrated() -> Iterator[None]:
    command.upgrade(alembic_config(), "head")
    yield
    command.downgrade(alembic_config(), "base")


@pytest.fixture
def conn() -> Iterator[Connection]:
    assert URL is not None
    engine = create_engine(URL)
    with engine.connect() as connection:
        transaction = connection.begin()
        yield connection
        transaction.rollback()
    engine.dispose()


def as_app(conn: Connection) -> None:
    conn.execute(text("SET LOCAL ROLE trading_app"))


def test_round_trip() -> None:
    command.downgrade(alembic_config(), "base")
    command.upgrade(alembic_config(), "head")


def test_hypertables_exist(conn: Connection) -> None:
    rows = conn.execute(
        text("SELECT hypertable_name FROM timescaledb_information.hypertables ORDER BY 1")
    ).scalars()
    assert list(rows) == ["candles", "orderbook_snapshots", "public_trades"]


def test_starts_halted(conn: Connection) -> None:
    assert conn.execute(text("SELECT halted FROM halt_state WHERE id = 1")).scalar_one() is True


@pytest.mark.parametrize("table", ["audit_log", "risk_events", "capital_ledger"])
@pytest.mark.parametrize(
    "statement",
    ["UPDATE {table} SET details = '{{}}'::jsonb", "DELETE FROM {table}", "TRUNCATE {table}"],
)
def test_app_role_cannot_change_history(conn: Connection, table: str, statement: str) -> None:
    as_app(conn)
    with pytest.raises(DBAPIError, match="permission denied"):
        conn.execute(text(statement.format(table=table)))


def test_app_role_can_append_audit(conn: Connection) -> None:
    as_app(conn)
    conn.execute(text("INSERT INTO audit_log (actor, action) VALUES ('test', 'append')"))
    assert conn.execute(text("SELECT count(*) FROM audit_log")).scalar_one() == 1


def test_app_role_can_set_but_not_clear_halt(conn: Connection) -> None:
    as_app(conn)
    conn.execute(text("UPDATE halt_state SET reason = 'engine re-asserted halt' WHERE id = 1"))
    with pytest.raises(DBAPIError, match="only the owner role may clear the halt"):
        conn.execute(text("UPDATE halt_state SET halted = FALSE WHERE id = 1"))


def test_owner_can_clear_halt(conn: Connection) -> None:
    conn.execute(text("UPDATE halt_state SET halted = FALSE, set_by = 'owner' WHERE id = 1"))
    assert conn.execute(text("SELECT halted FROM halt_state")).scalar_one() is False


def test_app_role_cannot_delete_halt_row(conn: Connection) -> None:
    as_app(conn)
    with pytest.raises(DBAPIError, match="permission denied"):
        conn.execute(text("DELETE FROM halt_state"))


def test_candle_numeric_round_trip_and_checks(conn: Connection) -> None:
    insert = text(
        "INSERT INTO candles"
        " (exchange, symbol, timeframe, open_time, open, high, low, close, volume)"
        " VALUES ('binance', 'BTC/USDT', '1m', '2026-01-01T00:00Z', :o, :h, :l, :c, :v)"
    )
    values = {
        "o": Decimal("60000.10"),
        "h": Decimal("60010.5"),
        "l": Decimal("59990"),
        "c": Decimal("60005.123456789012345678"),
        "v": Decimal("1.5"),
    }
    conn.execute(insert, values)
    close = conn.execute(text("SELECT close FROM candles")).scalar_one()
    assert close == Decimal("60005.123456789012345678")
    nested = conn.begin_nested()
    with pytest.raises(DBAPIError, match="check constraint"):
        conn.execute(insert, {**values, "h": Decimal("1")})
    nested.rollback()


def test_duplicate_candle_is_rejected(conn: Connection) -> None:
    row = (
        "INSERT INTO candles"
        " (exchange, symbol, timeframe, open_time, open, high, low, close, volume)"
        " VALUES ('binance', 'ETH/USDT', '1h', '2026-01-01T00:00Z', 1, 1, 1, 1, 0)"
    )
    conn.execute(text(row))
    with pytest.raises(DBAPIError, match="duplicate key"):
        conn.execute(text(row))
