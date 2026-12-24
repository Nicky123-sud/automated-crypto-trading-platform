"""Migration 0021 (S4-06 Part A): the API reads the permission gate's latest reasons, nothing else.

``api_app`` cannot read ``risk_events``; ``not_trading_because()`` returns only the latest
permission-gate refusal per strategy and pair of the session's own account.
"""

from __future__ import annotations

import json
import os
from collections.abc import Iterator

import pytest
from sqlalchemy import Connection, create_engine, text
from sqlalchemy.exc import DBAPIError

from .test_orders import act_as, an_account

URL = os.environ.get("DATABASE_URL")
if not URL:
    if os.environ.get("REQUIRE_DB") == "1":
        raise RuntimeError("REQUIRE_DB=1 but DATABASE_URL is not set")
    pytest.skip("DATABASE_URL not set; database tests run in CI", allow_module_level=True)


@pytest.fixture
def conn() -> Iterator[Connection]:
    assert URL is not None
    engine = create_engine(URL)
    with engine.connect() as connection:
        transaction = connection.begin()
        yield connection
        transaction.rollback()
    engine.dispose()


def refusal(conn: Connection, account: str, pair: str, reasons: list[str], at: str) -> None:
    conn.execute(text("RESET ROLE"))
    conn.execute(
        text(
            "INSERT INTO risk_events (account_id, occurred_at, event_type, severity, details)"
            " VALUES (:a, CAST(:at AS timestamptz), 'permission_gate_refusal', 'info',"
            " CAST(:d AS jsonb))"
        ),
        {
            "a": account,
            "at": at,
            "d": json.dumps({"strategy": "trend_ema_rsi", "pair": pair, "reasons": reasons}),
        },
    )


def read(conn: Connection, account: str) -> list[tuple[object, ...]]:
    act_as(conn, account, "api_app")
    return [
        tuple(r)
        for r in conn.execute(
            text("SELECT strategy, pair, reasons FROM not_trading_because() ORDER BY pair")
        )
    ]


def test_the_latest_refusal_per_strategy_and_pair(conn: Connection) -> None:
    account = an_account(conn)
    refusal(conn, account, "BTC/USDT", ["old_reason"], "2026-12-15T10:00:00Z")
    refusal(conn, account, "BTC/USDT", ["edge_not_configured"], "2026-12-15T11:00:00Z")
    refusal(conn, account, "ETH/USDT", ["regime_not_configured"], "2026-12-15T10:30:00Z")
    assert read(conn, account) == [
        ("trend_ema_rsi", "BTC/USDT", ["edge_not_configured"]),
        ("trend_ema_rsi", "ETH/USDT", ["regime_not_configured"]),
    ]


def test_another_accounts_reasons_never_appear(conn: Connection) -> None:
    a, b = an_account(conn), an_account(conn)
    refusal(conn, a, "BTC/USDT", ["edge_not_configured"], "2026-12-15T11:00:00Z")
    assert read(conn, b) == []
    assert len(read(conn, a)) == 1


def test_other_events_never_appear(conn: Connection) -> None:
    account = an_account(conn)
    conn.execute(text("RESET ROLE"))
    conn.execute(
        text(
            "INSERT INTO risk_events (account_id, event_type, severity, details)"
            " VALUES (:a, 'halt_set', 'critical', '{\"level\": \"L2\"}')"
        ),
        {"a": account},
    )
    assert read(conn, account) == []


def test_without_an_account_setting_nothing_is_returned(conn: Connection) -> None:
    account = an_account(conn)
    refusal(conn, account, "BTC/USDT", ["edge_not_configured"], "2026-12-15T11:00:00Z")
    conn.execute(text("RESET ROLE"))
    conn.execute(text("SET LOCAL ROLE api_app"))
    assert conn.execute(text("SELECT count(*) FROM not_trading_because()")).scalar_one() == 0


def test_api_app_reads_the_function_never_the_table(conn: Connection) -> None:
    account = an_account(conn)
    act_as(conn, account, "api_app")
    conn.execute(text("SAVEPOINT probe"))
    with pytest.raises(DBAPIError, match="permission denied"):
        conn.execute(text("SELECT 1 FROM risk_events"))
    conn.execute(text("ROLLBACK TO SAVEPOINT probe"))
    for role in ("trading_app", "risk_app"):
        conn.execute(text("RESET ROLE"))
        (allowed,) = conn.execute(
            text("SELECT has_function_privilege(:r, 'not_trading_because()', 'EXECUTE')"),
            {"r": role},
        ).one()
        assert allowed is False, role
