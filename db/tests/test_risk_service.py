"""S4-02 (0011): ``risk_app`` grants, the halt it may set but not clear, and account isolation."""

from __future__ import annotations

import os
import uuid
from collections.abc import Iterator

import pytest
from sqlalchemy import Connection, create_engine, text
from sqlalchemy.exc import DBAPIError

from .test_crypto_shredding import set_local

URL = os.environ.get("DATABASE_URL")
if not URL:
    if os.environ.get("REQUIRE_DB") == "1":
        raise RuntimeError("REQUIRE_DB=1 but DATABASE_URL is not set")
    pytest.skip("DATABASE_URL not set; database tests run in CI", allow_module_level=True)

DENIED = "permission denied"
INSERT = (
    "INSERT INTO risk_approvals (account_id, request_id, contract_version, decision, reasons)"
    " VALUES (:a, :r, 'v1', 'refuse', ARRAY['not_implemented'])"
)


@pytest.fixture
def conn() -> Iterator[Connection]:
    assert URL is not None
    engine = create_engine(URL)
    with engine.connect() as connection:
        transaction = connection.begin()
        yield connection
        transaction.rollback()
    engine.dispose()


def add_account(conn: Connection) -> str:
    account = str(uuid.uuid4())
    conn.execute(text("RESET ROLE"))
    conn.execute(
        text("INSERT INTO accounts (id, display_name) VALUES (:a, 'probe')"), {"a": account}
    )
    return account


def as_risk(conn: Connection, account: str) -> None:
    conn.execute(text("RESET ROLE"))
    set_local(conn, "app.account_id", account)
    conn.execute(text('SET LOCAL ROLE "risk_app"'))


def test_the_role_cannot_log_in_or_bypass_rls(conn: Connection) -> None:
    row = conn.execute(
        text("SELECT rolcanlogin, rolbypassrls, rolsuper FROM pg_roles WHERE rolname = 'risk_app'")
    ).one()
    assert tuple(row) == (False, False, False)


def test_exact_table_grants(conn: Connection) -> None:
    grants = {
        (table, privilege)
        for table, privilege in conn.execute(
            text(
                "SELECT table_name, privilege_type FROM information_schema.role_table_grants"
                " WHERE grantee = 'risk_app' AND table_schema = 'public'"  # not a chunk's own copy
            )
        )
    }
    assert grants == {
        ("risk_approvals", "INSERT"),
        ("risk_approvals", "SELECT"),
        ("risk_events", "INSERT"),
        ("risk_events", "SELECT"),
        ("halt_state", "SELECT"),
        # 0015 (S4-03): periodic and start-of-day snapshots; the floor is read, changed only
        # through capital_observe.
        ("equity_snapshots", "INSERT"),
        ("equity_snapshots", "SELECT"),
        ("equity_day_lows", "SELECT"),  # 0050 (S4-28): a trigger writes it
        ("capital_floor_state", "SELECT"),
        # 0016 (S4-05): the daily-loss pause is read; written only through daily_loss_pause_*.
        ("daily_loss_pauses", "SELECT"),
        # 0019 (S4-12 Part A): reconciliation runs are read to refuse unreconciled entries.
        ("reconciliation_runs", "SELECT"),
        # 0024 (ADR-017): fills are written only through practice_fill_record; since 0029 the
        # prices are written only by the feed's own role.
        ("practice_marks", "SELECT"),
        ("practice_fills", "SELECT"),
        # 0026 (S4-22): orders are written only through practice_order_record and _close.
        ("practice_orders", "SELECT"),
        # 0047 (TD-75): given back only through practice_unused_approval.
        ("practice_unused_approvals", "SELECT"),
        # 0027 (S4-23): the approved configuration is read, to judge entries and to hand to the bot.
        ("config_approvals", "SELECT"),
        ("strategy_configs", "SELECT"),
        # 0051 (S4-28): which passed test the approval names, and what that test said.
        ("config_g2_records", "SELECT"),
        ("g2_records", "SELECT"),
        # 0039 (S4-28): what the market looks like, for the permission gate; written by the feed
        # and by the candle service.
        ("market_books", "SELECT"),
        ("candles", "SELECT"),
        # 0044 (TD-69): the exchange's own order rules, to compare with ours; written by the feed.
        ("market_rules", "SELECT"),
        # 0045 (TD-67): the account's own limits; written only through account_risk_limits_*.
        ("account_risk_limits", "SELECT"),
    }
    columns = {
        column
        for (column,) in conn.execute(
            text(
                "SELECT column_name FROM information_schema.column_privileges"
                " WHERE grantee = 'risk_app' AND table_name = 'halt_state'"
                " AND privilege_type = 'UPDATE'"
            )
        )
    }
    assert columns == set()  # R1 (0013): no direct UPDATE; the halt changes via risk_halt_set


@pytest.mark.parametrize(
    "table", ["capital_ledger", "users", "sessions", "user_data_keys", "exchange_keys"]
)
def test_no_access_to_money_people_or_keys(conn: Connection, table: str) -> None:
    account = add_account(conn)
    as_risk(conn, account)
    with pytest.raises(DBAPIError, match=DENIED), conn.begin_nested():
        conn.execute(text(f"SELECT 1 FROM {table} LIMIT 1"))  # noqa: S608 - fixed allow-list


def test_records_only_for_its_session_account(conn: Connection) -> None:
    mine, other = add_account(conn), add_account(conn)
    as_risk(conn, other)
    conn.execute(text(INSERT), {"a": other, "r": uuid.uuid4()})
    as_risk(conn, mine)
    conn.execute(text(INSERT), {"a": mine, "r": uuid.uuid4()})
    assert conn.execute(text("SELECT count(*) FROM risk_approvals")).scalar_one() == 1
    with pytest.raises(DBAPIError, match="row-level security"), conn.begin_nested():
        conn.execute(text(INSERT), {"a": other, "r": uuid.uuid4()})


def test_approvals_cannot_be_changed_or_deleted_by_the_role(conn: Connection) -> None:
    account = add_account(conn)
    as_risk(conn, account)
    conn.execute(text(INSERT), {"a": account, "r": uuid.uuid4()})
    for sql in ("UPDATE risk_approvals SET decision = 'approve'", "DELETE FROM risk_approvals"):
        with pytest.raises(DBAPIError, match=DENIED), conn.begin_nested():
            conn.execute(text(sql))


def test_a_refusal_never_carries_an_order(conn: Connection) -> None:
    account = add_account(conn)
    as_risk(conn, account)
    with pytest.raises(DBAPIError, match="check constraint"), conn.begin_nested():
        conn.execute(
            text(
                "INSERT INTO risk_approvals (account_id, request_id, contract_version, decision,"
                " reasons, quantity) VALUES (:a, :r, 'v1', 'refuse', ARRAY['x'], 1)"
            ),
            {"a": account, "r": uuid.uuid4()},
        )


def test_the_role_can_set_the_halt_but_never_clear_it(conn: Connection) -> None:
    """Since 0013 (R1) the role sets a halt only through risk_halt_set; it cannot clear one."""
    account = add_account(conn)  # a new account starts halted (0002 trigger)
    set_local(conn, "app.account_id", account)
    conn.execute(text("UPDATE halt_state SET halted = FALSE WHERE account_id = :a"), {"a": account})
    as_risk(conn, account)
    result = conn.execute(
        text("SELECT risk_halt_set(:a, 'L1', 'daily loss limit')"), {"a": account}
    ).scalar_one()
    assert result == "set"
    with pytest.raises(DBAPIError, match=DENIED), conn.begin_nested():
        conn.execute(
            text("UPDATE halt_state SET halted = FALSE WHERE account_id = :a"), {"a": account}
        )
