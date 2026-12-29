"""Tenant isolation, grants and the halt guard against a real TimescaleDB (S2-02, ADR-012).

Isolation is tested with a throwaway probe role that has every privilege but cannot bypass RLS, so
a pass proves the policies themselves, not missing grants. The real roles (trading_app, api_app,
api_login) are then tested for their grants and the halt guard.

Every test runs inside a transaction that is rolled back (roles created inside it vanish too),
except the api_login login test, which must commit and cleans up after itself.
"""

from __future__ import annotations

import os
import secrets
import uuid
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

import psycopg
import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import Connection, create_engine, make_url, text
from sqlalchemy.exc import DBAPIError

from db import roles

ALEMBIC_INI = Path(__file__).resolve().parents[1] / "alembic.ini"
URL = os.environ.get("DATABASE_URL")
if not URL:
    if os.environ.get("REQUIRE_DB") == "1":
        raise RuntimeError("REQUIRE_DB=1 but DATABASE_URL is not set")
    pytest.skip("DATABASE_URL not set; database tests run in CI", allow_module_level=True)

RLS_ERROR = "row-level security policy"
GUARD_ERROR = "only the owner role may clear the halt"
CLEAR_ACCOUNT_HALT = "UPDATE halt_state SET halted = FALSE WHERE account_id = :a"
CLEAR_PLATFORM_HALT = "UPDATE halt_state SET halted = FALSE WHERE account_id IS NULL"
DENIED = "permission denied"

# Every table that holds per-account rows, with an insert for account :a and a harmless update.
PER_ACCOUNT = {
    "capital_ledger": (
        "INSERT INTO capital_ledger (account_id, entry_type, amount, currency)"
        " VALUES (:a, 'deposit', 1, 'USDT')",
        "currency = currency",
    ),
    "risk_events": (
        "INSERT INTO risk_events (account_id, event_type, severity) VALUES (:a, 'probe', 'info')",
        "severity = severity",
    ),
    "audit_log": (
        "INSERT INTO audit_log (account_id, actor, action) VALUES (:a, 'probe', 'probe')",
        "action = action",
    ),
    "halt_state": (
        "INSERT INTO halt_state (account_id, halted, set_by) VALUES (:a, TRUE, 'probe')",
        "reason = reason",
    ),
    # S2-14a (0010): no application role has a grant on these; the probe role proves the policy.
    "exchange_keys": (
        "INSERT INTO exchange_keys (account_id, owner_user_id, venue, key_hint, sealed, nonce,"
        " permissions, checked_at) VALUES (:a, :u, 'binance-spot-testnet', 'abcd',"
        " decode(repeat('00', 32), 'hex'), decode(repeat('00', 12), 'hex'), '{}', now())",
        "key_hint = key_hint",
    ),
    "exchange_key_submissions": (
        "INSERT INTO exchange_key_submissions (account_id) VALUES (:a)",
        "at = at",
    ),
    # S4-02 (0011): risk_app's per-account approvals.
    "risk_approvals": (
        "INSERT INTO risk_approvals (account_id, request_id, contract_version, decision, reasons)"
        " VALUES (:a, gen_random_uuid(), 'v1', 'refuse', ARRAY['probe'])",
        "decision = decision",
    ),
    # S4-03 (0015): equity snapshots and the capital floor.
    "equity_snapshots": (
        "INSERT INTO equity_snapshots (account_id, kind, equity, taken_at, trading_day, source)"
        " VALUES (:a, 'periodic', 1, now(), (now() AT TIME ZONE 'UTC')::date, 'testnet')",
        "source = source",
    ),
    "capital_floor_state": (
        "INSERT INTO capital_floor_state (account_id, starting_capital, label, floor,"
        " high_water_equity, set_by) VALUES (:a, 1000, 'testnet', 900, 1000, :u)",
        "label = label",
    ),
    # S4-05 (0016): the daily-loss pause.
    "daily_loss_pauses": (
        "INSERT INTO daily_loss_pauses (account_id, trading_day, reason, limit_fraction)"
        " VALUES (:a, (now() AT TIME ZONE 'UTC')::date, 'equity_unknown', 0.02)",
        "reason = reason",
    ),
    # TD-67 (0045): the account's own risk limits. The trigger wrote the first row.
    "account_risk_limits": (
        "INSERT INTO account_risk_limits (account_id, version, risk_per_trade, daily_loss_limit,"
        " max_drawdown, set_by, set_at, effective_at, assertion_hash)"
        " VALUES (:a, 2, 0.001, 0.01, 0.05, :u, now(), now(), repeat('0', 64))",
        "version = version",
    ),
    # S4-10 (0017): orders, their transitions and fills (functions write them in use). A
    # transition or fill refers to its account's order; for another account the lookup sees
    # nothing (RLS), so a random id is used and the policy refuses before the foreign key.
    "orders": (
        "INSERT INTO orders (account_id, venue, client_order_id, source, source_id, pair, side,"
        " order_type, quantity) VALUES (:a, 'binance-spot-testnet', 'PROBE', 'platform', 'probe',"
        " 'BTC/USDT', 'buy', 'market', 0.001)",
        "source_id = source_id",
    ),
    "order_transitions": (
        "INSERT INTO order_transitions (account_id, order_id, to_state) VALUES (:a,"
        " coalesce((SELECT id FROM orders WHERE account_id = :a LIMIT 1), gen_random_uuid()),"
        " 'new')",
        "to_state = to_state",
    ),
    "fills": (
        "INSERT INTO fills (account_id, order_id, trade_id, quantity, price, fee, fee_asset,"
        " filled_at) VALUES (:a, coalesce((SELECT id FROM orders WHERE account_id = :a LIMIT 1),"
        " gen_random_uuid()), 'probe', 0.001, 1, 0, 'BTC', now())",
        "fee_asset = fee_asset",
    ),
    # S4-12 Part A (0019): reconciliation runs (written through reconciliation_record in use).
    "reconciliation_runs": (
        "INSERT INTO reconciliation_runs (account_id, run_trigger, source, outcome, differences,"
        " started_at) VALUES (:a, 'start', 'testnet', 'stale', '[{\"kind\": \"stale\"}]', now())",
        "outcome = outcome",
    ),
    # ADR-017 (0024): the practice account's fills (written through practice_fill_record in use).
    "practice_fills": (
        "INSERT INTO practice_fills (account_id, fill_ref, symbol, side, quantity, price, fee,"
        " filled_at) VALUES (:a, 'probe', 'BTC/USDT', 'sell', 1, 1, 0.001, now())",
        "symbol = symbol",
    ),
    # S4-22 (0026): the practice account's orders (written through practice_order_record in use).
    "practice_orders": (
        "INSERT INTO practice_orders (account_id, order_ref, symbol, side, order_type, quantity,"
        " state, placed_at) VALUES (:a, 'probe', 'BTC/USDT', 'sell', 'market', 1, 'cancelled',"
        " now())",
        "symbol = symbol",
    ),
    "practice_order_lists": (
        "INSERT INTO practice_order_lists (account_id, listed_at) VALUES (:a, now())",
        "listed_at = listed_at",
    ),
    # S4-26 (0033): the practice bot's signals (written through trading_signal_record in use).
    "trading_signals": (
        "INSERT INTO trading_signals (account_id, strategy, config_version, symbol, timeframe,"
        " candle_at, entry_price, outcome, reason) VALUES (:a, 'probe', '1', 'BTC/USDT', '5m',"
        " now(), 1, 'refused', 'probe')",
        "symbol = symbol",
    ),
    # S6-16 (0034): the bot's sign of life and the account's alerts (functions write them in use).
    "bot_heartbeats": (
        "INSERT INTO bot_heartbeats (account_id, heard_at) VALUES (:a, now())",
        "heard_at = heard_at",
    ),
    "alerts": (
        "INSERT INTO alerts (account_id, kind, severity) VALUES (:a, 'halted', 'warning')",
        "kind = kind",
    ),
    # TD-68 (0043): who the account owner gave access to (functions write it in use).
    "viewer_access": (
        "INSERT INTO viewer_access (account_id, email_hash) VALUES (:a, 'probe')",
        "email_hash = email_hash",
    ),
    "account_memberships": (
        "INSERT INTO account_memberships (account_id, user_id, role) VALUES (:a, :u, 'viewer')",
        "role = role",
    ),
    # S3-09a (0014): strategy configurations and their approvals (functions write them in use).
    "strategy_configs": (
        "INSERT INTO strategy_configs (account_id, strategy, version, pairs, allocation,"
        " risk_increasing, config_hash, created_by)"
        " VALUES (:a, 'probe', 1, ARRAY['BTC/USDT'], 0.1, TRUE, repeat('0', 64), :u)",
        "strategy = strategy",
    ),
    # The approval refers to its account's configuration; for another account the lookup sees
    # nothing (RLS), so a random id is used and the policy refuses before the foreign key.
    "config_approvals": (
        "INSERT INTO config_approvals (account_id, config_id, approved_by, approved_at,"
        " effective_at, assertion_hash) VALUES (:a, coalesce((SELECT id FROM strategy_configs"
        " WHERE account_id = :a LIMIT 1), gen_random_uuid()), :u, now(), now(), repeat('0', 64))",
        "assertion_hash = assertion_hash",
    ),
    # TD-75 (0047): approvals the practice bot gave back (one function writes them in use).
    "practice_unused_approvals": (
        "INSERT INTO practice_unused_approvals (account_id, approval_id) VALUES (:a,"
        " coalesce((SELECT id FROM risk_approvals WHERE account_id = :a LIMIT 1),"
        " gen_random_uuid()))",
        "given_back_at = given_back_at",
    ),
    # S4-28 (0050): the lowest equity of each day. The trigger has written today's row already when
    # the snapshot above was added.
    "equity_day_lows": (
        "INSERT INTO equity_day_lows (account_id, trading_day, lowest)"
        " VALUES (:a, (now() AT TIME ZONE 'UTC')::date, 1) ON CONFLICT DO NOTHING",
        "lowest = lowest",
    ),
    # S4-28 (0051): the G2 records an approval names. The record itself belongs to no account.
    "config_g2_records": (
        "WITH stored AS (INSERT INTO research_artifacts (sha256, kind, size_bytes, backend,"
        " object_key) VALUES (encode(sha256(gen_random_uuid()::text::bytea), 'hex'), 'report', 1,"
        " 'file', repeat('k', 64)) RETURNING sha256), ran AS (INSERT INTO research_runs (strategy,"
        " run_kind, period_start, period_end, pairs, config_hash, inputs_hash, artifact_sha256,"
        " verdict) SELECT 'probe', 'walk_forward', now() - interval '1 day', now(),"
        " ARRAY['BTC/USDT'], repeat('0', 64), repeat('0', 64), sha256, 'pass' FROM stored"
        " RETURNING id, artifact_sha256), record AS (INSERT INTO g2_records (run_id,"
        " report_sha256, strategy, timeframe, params_hash, code_sha256, pair, verdict, trades,"
        " expected_edge, record_hash, ran_at, created_at) SELECT id, artifact_sha256, 'probe',"
        " '4h', repeat('0', 64), repeat('0', 64), 'BTC/USDT', 'pass', 1, 0.01, repeat('0', 64),"
        " now(), now()"
        " FROM ran RETURNING id)"
        " INSERT INTO config_g2_records (account_id, config_id, pair, record_id, assertion_hash,"
        " bound_at) SELECT :a, coalesce((SELECT id FROM strategy_configs WHERE account_id = :a"
        " LIMIT 1), gen_random_uuid()), 'BTC/USDT', id, repeat('0', 64), now() FROM record",
        "assertion_hash = assertion_hash",
    ),
}
# S2-05 (0006): webauthn_challenges has an account_id; both WebAuthn tables are per user (keyed on
# app.user_id), and db/tests/test_webauthn.py checks forced RLS on webauthn_credentials too.
# S2-13a (0007): invitations gains account_id (the account an acceptance created); its rows are
# platform rows, visible only with app.scope = platform (db/tests/test_invitations.py).
EXPECTED_RLS_TABLES = {*PER_ACCOUNT, "sessions", "webauthn_challenges", "invitations"}
SESSION_INSERT = (
    "INSERT INTO sessions (id_hash, user_id, role_context, expires_at)"
    " VALUES (:h, :u, 'viewer', now() + interval '1 hour')"
)


def on(table: str, template: str) -> str:
    """Fill ``{table}`` and ``{assignment}`` from the fixed PER_ACCOUNT allow-list only."""
    if table not in PER_ACCOUNT:
        raise ValueError(table)
    return template.replace("{table}", table).replace("{assignment}", PER_ACCOUNT[table][1])


@dataclass(frozen=True)
class World:
    a: str
    b: str
    user_a: str
    user_b: str
    probe: str


@pytest.fixture
def conn() -> Iterator[Connection]:
    assert URL is not None
    engine = create_engine(URL)
    with engine.connect() as connection:
        transaction = connection.begin()
        yield connection
        transaction.rollback()
    engine.dispose()


def scalar(conn: Connection, sql: str, **params: object) -> object:
    return conn.execute(text(sql), params).scalar_one()


def account(conn: Connection, name: str) -> str:
    return str(scalar(conn, "INSERT INTO accounts (display_name) VALUES (:n) RETURNING id", n=name))


def user(conn: Connection) -> str:
    email = f"{uuid.uuid4().hex}@example.invalid"
    return str(
        scalar(
            conn,
            "INSERT INTO users (email_hash, email_ct, email_nonce, password_hash)"
            " VALUES (encode(sha256(convert_to(:e, 'UTF8')), 'hex'),"
            " decode('01', 'hex'), decode(repeat('00', 12), 'hex'),"
            " 'not-a-real-hash') RETURNING id",
            e=email,
        )
    )


def settings(conn: Connection, **values: str) -> None:
    """Set app.* for the rest of the transaction; omitted names are cleared."""
    for name in ("account_id", "user_id", "scope"):
        conn.execute(
            text("SELECT set_config(:k, :v, true)"),
            {"k": f"app.{name}", "v": values.get(name, "")},
        )


def act_as(conn: Connection, role: str, **values: str) -> None:
    conn.execute(text("RESET ROLE"))
    settings(conn, **values)
    conn.execute(text(f'SET LOCAL ROLE "{role}"'))


def raises(conn: Connection, match: str, sql: str, **params: object) -> None:
    savepoint = conn.begin_nested()
    with pytest.raises(DBAPIError, match=match):
        conn.execute(text(sql), params)
    savepoint.rollback()


@pytest.fixture
def world(conn: Connection) -> World:
    """Two accounts with one row each in every per-account table, and a probe role."""
    a, b = account(conn, "probe-a"), account(conn, "probe-b")
    user_a, user_b = user(conn), user(conn)
    for table, (insert, _) in PER_ACCOUNT.items():
        if table in {"halt_state", "account_risk_limits"}:
            continue  # the accounts' triggers already created one row each
        conn.execute(text(insert), {"a": a, "u": user_a})
        conn.execute(text(insert), {"a": b, "u": user_b})
    probe = f"rls_probe_{uuid.uuid4().hex[:12]}"
    conn.execute(text(f'CREATE ROLE "{probe}" NOLOGIN NOBYPASSRLS'))
    conn.execute(text(f'GRANT USAGE ON SCHEMA public TO "{probe}"'))
    conn.execute(text(f'GRANT ALL ON ALL TABLES IN SCHEMA public TO "{probe}"'))
    return World(a, b, user_a, user_b, probe)


# Cross-account isolation, per table --------------------------------------------------------------


@pytest.mark.parametrize("table", sorted(PER_ACCOUNT))
def test_sees_only_its_own_account(conn: Connection, world: World, table: str) -> None:
    act_as(conn, world.probe, account_id=world.a)
    seen = {
        str(r) for r in conn.execute(text(on(table, "SELECT account_id FROM {table}"))).scalars()
    }
    assert seen == {world.a}


@pytest.mark.parametrize("table", sorted(PER_ACCOUNT))
def test_cannot_insert_for_another_account(conn: Connection, world: World, table: str) -> None:
    act_as(conn, world.probe, account_id=world.a)
    insert, _ = PER_ACCOUNT[table]
    other_user = user_for_insert(conn, world)
    raises(conn, RLS_ERROR, insert, a=world.b, u=other_user)


def user_for_insert(conn: Connection, world: World) -> str:
    """A user with no membership in account B yet (account_memberships is keyed on the pair)."""
    conn.execute(text("RESET ROLE"))
    fresh = user(conn)
    conn.execute(text(f'SET LOCAL ROLE "{world.probe}"'))
    return fresh


@pytest.mark.parametrize("table", sorted(PER_ACCOUNT))
def test_cannot_update_or_delete_another_account(
    conn: Connection, world: World, table: str
) -> None:
    act_as(conn, world.probe, account_id=world.a)
    update = on(table, "UPDATE {table} SET {assignment} WHERE account_id = :b")
    updated = conn.execute(text(update), {"b": world.b})
    assert updated.rowcount == 0
    if table != "halt_state":  # halt rows are never deleted; covered by the grant tests
        delete = on(table, "DELETE FROM {table} WHERE account_id = :b")
        deleted = conn.execute(text(delete), {"b": world.b})
        assert deleted.rowcount == 0
    conn.execute(text("RESET ROLE"))
    count = on(table, "SELECT count(*) FROM {table} WHERE account_id = :b")
    assert scalar(conn, count, b=world.b) == 1


@pytest.mark.parametrize("table", sorted(PER_ACCOUNT))
def test_cannot_move_a_row_to_another_account(conn: Connection, world: World, table: str) -> None:
    act_as(conn, world.probe, account_id=world.a)
    move = on(table, "UPDATE {table} SET account_id = :b WHERE account_id = :a")
    # S4-10, S4-12: append-only tables; their trigger refuses the update before RLS does.
    append_only = {"order_transitions", "reconciliation_runs", "practice_fills"}
    expected = "append-only" if table in append_only else RLS_ERROR
    raises(conn, expected, move, a=world.a, b=world.b)


@pytest.mark.parametrize("table", sorted(PER_ACCOUNT))
def test_without_account_setting_nothing_is_visible_or_writable(
    conn: Connection, world: World, table: str
) -> None:
    act_as(conn, world.probe)
    assert scalar(conn, on(table, "SELECT count(*) FROM {table}")) == 0
    insert, _ = PER_ACCOUNT[table]
    raises(conn, RLS_ERROR, insert, a=world.a, u=user_for_insert(conn, world))


# Platform rows ---------------------------------------------------------------------------------


def test_platform_rows_need_platform_scope(conn: Connection, world: World) -> None:
    conn.execute(text("INSERT INTO audit_log (actor, action) VALUES ('probe', 'platform event')"))
    act_as(conn, world.probe, account_id=world.a)
    assert scalar(conn, "SELECT count(*) FROM halt_state WHERE account_id IS NULL") == 0
    assert scalar(conn, "SELECT count(*) FROM audit_log WHERE account_id IS NULL") == 0
    raises(conn, RLS_ERROR, "INSERT INTO audit_log (actor, action) VALUES ('probe', 'x')")
    to_platform = "UPDATE halt_state SET account_id = NULL WHERE account_id = :a"
    raises(conn, RLS_ERROR, to_platform, a=world.a)


def test_platform_scope_sees_platform_rows_only(conn: Connection, world: World) -> None:
    act_as(conn, world.probe, scope="platform")
    rows = conn.execute(text("SELECT account_id, halted FROM halt_state")).all()
    assert rows == [(None, True)]
    assert scalar(conn, "SELECT count(*) FROM capital_ledger") == 0
    conn.execute(text("INSERT INTO audit_log (actor, action) VALUES ('probe', 'platform event')"))
    assert {r for r in conn.execute(text("SELECT account_id FROM audit_log")).scalars()} == {None}
    raises(conn, RLS_ERROR, PER_ACCOUNT["audit_log"][0], a=world.a)


def test_account_and_platform_scope_together(conn: Connection, world: World) -> None:
    act_as(conn, world.probe, account_id=world.a, scope="platform")
    seen = {r for r in conn.execute(text("SELECT account_id FROM halt_state")).scalars()}
    assert {None if r is None else str(r) for r in seen} == {None, world.a}


@pytest.mark.parametrize("value", ["Platform", "platform ", "true", "1"])
def test_only_the_exact_platform_value_counts(conn: Connection, world: World, value: str) -> None:
    act_as(conn, world.probe, scope=value)
    assert scalar(conn, "SELECT count(*) FROM halt_state") == 0


def test_malformed_account_setting_fails_closed(conn: Connection, world: World) -> None:
    act_as(conn, world.probe, account_id="not-a-uuid")
    raises(conn, "invalid input syntax for type uuid", "SELECT count(*) FROM capital_ledger")


# User-scoped tables (owner decision, 4 Dec 2026) -------------------------------------------------


def test_user_sees_own_memberships_across_accounts(conn: Connection, world: World) -> None:
    conn.execute(
        text(
            "INSERT INTO account_memberships (account_id, user_id, role) VALUES (:b, :u, 'viewer')"
        ),
        {"b": world.b, "u": world.user_a},
    )
    act_as(conn, world.probe, user_id=world.user_a)
    rows = conn.execute(text("SELECT account_id, user_id FROM account_memberships")).all()
    assert {(str(a), str(u)) for a, u in rows} == {(world.a, world.user_a), (world.b, world.user_a)}
    # The user scope reads only: writes still need the account.
    raises(conn, RLS_ERROR, PER_ACCOUNT["account_memberships"][0], a=world.b, u=world.user_b)


def test_sessions_are_visible_only_to_their_user(conn: Connection, world: World) -> None:
    insert = (
        "INSERT INTO sessions (id_hash, user_id, role_context, expires_at)"
        " VALUES (:h, :u, 'viewer', now() + interval '1 hour')"
    )
    conn.execute(text(insert), {"h": secrets.token_hex(16), "u": world.user_a})
    conn.execute(text(insert), {"h": secrets.token_hex(16), "u": world.user_b})
    act_as(conn, world.probe, user_id=world.user_a)
    assert [str(u) for u in conn.execute(text("SELECT user_id FROM sessions")).scalars()] == [
        world.user_a
    ]
    raises(conn, RLS_ERROR, insert, h=secrets.token_hex(16), u=world.user_b)
    updated = conn.execute(
        text("UPDATE sessions SET revoked_at = now() WHERE user_id = :u"), {"u": world.user_b}
    )
    assert updated.rowcount == 0
    act_as(conn, world.probe, account_id=world.a)
    assert scalar(conn, "SELECT count(*) FROM sessions") == 0
    raises(conn, RLS_ERROR, insert, h=secrets.token_hex(16), u=world.user_a)


# Meta-test: a future table with an account column must have forced RLS ---------------------------


def test_every_account_table_has_forced_rls_and_a_policy(conn: Connection) -> None:
    rows = conn.execute(
        text(
            """
            SELECT c.relname, c.relrowsecurity, c.relforcerowsecurity,
                   (SELECT count(*) FROM pg_policy p WHERE p.polrelid = c.oid)
            FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
            WHERE n.nspname = 'public' AND c.relkind IN ('r', 'p')
              AND EXISTS (
                  SELECT 1 FROM pg_attribute a
                  WHERE a.attrelid = c.oid AND a.attnum > 0 AND NOT a.attisdropped
                    AND (a.attname = 'account_id' OR a.attname LIKE '%\\_account\\_id')
              )
            """
        )
    ).all()
    problems = [name for name, rls, forced, policies in rows if not (rls and forced and policies)]
    assert problems == [], f"account tables without forced RLS and a policy: {problems}"
    assert {name for name, *_ in rows} == EXPECTED_RLS_TABLES


def test_application_roles_cannot_bypass_rls_or_own_tables(conn: Connection) -> None:
    rows = conn.execute(
        text(
            "SELECT rolname, rolsuper, rolbypassrls, rolcanlogin FROM pg_roles"
            " WHERE rolname IN ('trading_app', 'api_app') ORDER BY 1"
        )
    ).all()
    assert rows == [("api_app", False, False, False), ("trading_app", False, False, False)]
    owned = scalar(
        conn,
        "SELECT count(*) FROM pg_class WHERE relowner IN"
        " (SELECT oid FROM pg_roles WHERE rolname IN ('trading_app', 'api_app'))",
    )
    assert owned == 0


# Grants ----------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "statement",
    [
        "DELETE FROM users",
        "DELETE FROM accounts",
        "INSERT INTO accounts (display_name) VALUES ('x')",
        "UPDATE accounts SET status = 'disabled'",
        "UPDATE audit_log SET action = 'rewritten'",
        "DELETE FROM audit_log",
        "SELECT count(*) FROM capital_ledger",
        "INSERT INTO capital_ledger (account_id, entry_type, amount, currency)"
        " VALUES (gen_random_uuid(), 'deposit', 1, 'USDT')",
        "SELECT count(*) FROM risk_events",
        "UPDATE halt_state SET halted = FALSE",
        "DELETE FROM halt_state",
        "DELETE FROM sessions",
        "DELETE FROM account_memberships",
        "INSERT INTO candles (exchange, symbol, timeframe, open_time,"
        " open, high, low, close, volume) VALUES ('x', 'BTC/USDT', '1m', now(), 1, 1, 1, 1, 0)",
    ],
)
def test_api_app_is_denied(conn: Connection, world: World, statement: str) -> None:
    act_as(conn, "api_app", account_id=world.a, scope="platform")
    raises(conn, DENIED, statement)


def test_api_app_allowed_reads_and_writes(conn: Connection, world: World) -> None:
    """What api_app keeps after 0004 (S2-03, S2-04): reads, login attempts, sessions, the TOTP step,
    and the signed-in user through ``auth_user_by_id`` (no direct read of ``users`` since 0004)."""
    conn.execute(
        text(
            "INSERT INTO totp_secrets (user_id, ciphertext, nonce, key_version)"
            " VALUES (:u, '\\x00', '\\x00', 1)"
        ),
        {"u": world.user_a},
    )
    act_as(conn, "api_app", account_id=world.a, user_id=world.user_a)
    assert scalar(conn, "SELECT count(*) FROM accounts") >= 2  # type: ignore[operator]
    assert scalar(conn, "SELECT count(*) FROM alembic_version") == 1
    assert scalar(conn, "SELECT count(*) FROM candles") == 0
    assert scalar(conn, "SELECT count(*) FROM auth_user_by_id(:u)", u=world.user_a) == 1
    seen = {str(r) for r in conn.execute(text("SELECT account_id FROM audit_log")).scalars()}
    assert seen == {world.a}
    conn.execute(
        text("INSERT INTO login_attempts (email_hash, ip_hash, success) VALUES ('h1', 'h2', false)")
    )
    step = conn.execute(
        text("UPDATE totp_secrets SET last_used_step = 1 WHERE user_id = :u"), {"u": world.user_a}
    )
    assert step.rowcount == 1
    conn.execute(text(SESSION_INSERT), {"h": secrets.token_hex(16), "u": world.user_a})
    revoked = conn.execute(
        text("UPDATE sessions SET revoked_at = now() WHERE user_id = :u"), {"u": world.user_a}
    )
    assert revoked.rowcount == 1


def test_trading_app_is_scoped_by_rls(conn: Connection, world: World) -> None:
    act_as(conn, "trading_app", account_id=world.a)
    seen = {str(r) for r in conn.execute(text("SELECT account_id FROM capital_ledger")).scalars()}
    assert seen == {world.a}
    raises(conn, RLS_ERROR, PER_ACCOUNT["capital_ledger"][0], a=world.b)
    raises(conn, DENIED, "SELECT count(*) FROM users")


# Halt guard: an allow-list (only the table owner clears a halt) ---------------------------------


def test_trading_app_cannot_clear_any_halt(conn: Connection, world: World) -> None:
    act_as(conn, "trading_app", account_id=world.a, scope="platform")
    conn.execute(text("UPDATE halt_state SET reason = 'engine re-asserted halt'"))
    raises(conn, GUARD_ERROR, CLEAR_ACCOUNT_HALT, a=world.a)
    raises(conn, GUARD_ERROR, CLEAR_PLATFORM_HALT)


@pytest.mark.parametrize("role", ["api_app", "api_login"])
def test_api_roles_cannot_clear_a_halt_even_if_granted_update(
    conn: Connection, world: World, role: str
) -> None:
    if role == "api_login":
        provision_in_transaction(conn)
    act_as(conn, role, account_id=world.a, scope="platform")
    raises(conn, DENIED, "UPDATE halt_state SET halted = FALSE")
    conn.execute(text("RESET ROLE"))
    conn.execute(text("GRANT UPDATE ON halt_state TO api_app"))  # rolled back with the test
    act_as(conn, role, account_id=world.a, scope="platform")
    raises(conn, GUARD_ERROR, CLEAR_ACCOUNT_HALT, a=world.a)
    raises(conn, GUARD_ERROR, CLEAR_PLATFORM_HALT)


def test_a_non_owner_probe_with_every_privilege_cannot_clear_a_halt(
    conn: Connection, world: World
) -> None:
    act_as(conn, world.probe, account_id=world.a)
    raises(conn, GUARD_ERROR, CLEAR_ACCOUNT_HALT, a=world.a)


def test_table_owner_can_clear_a_halt(conn: Connection, world: World) -> None:
    conn.execute(text("UPDATE halt_state SET halted = FALSE WHERE account_id = :a"), {"a": world.a})
    assert scalar(conn, "SELECT halted FROM halt_state WHERE account_id = :a", a=world.a) is False


# New-account halt trigger ----------------------------------------------------------------------


def test_a_new_account_starts_halted(conn: Connection) -> None:
    new = account(conn, "probe-new")
    row = conn.execute(
        text("SELECT halted, level FROM halt_state WHERE account_id = :a"), {"a": new}
    ).one()
    assert tuple(row) == (True, "L2")


def test_trigger_works_for_a_non_owner_and_restores_the_callers_setting(
    conn: Connection, world: World
) -> None:
    act_as(conn, world.probe, account_id=world.a)
    new = str(scalar(conn, "INSERT INTO accounts (display_name) VALUES ('probe-c') RETURNING id"))
    assert scalar(conn, "SELECT current_setting('app.account_id', true)") == world.a
    conn.execute(text("RESET ROLE"))
    assert scalar(conn, "SELECT halted FROM halt_state WHERE account_id = :a", a=new) is True


def test_one_halt_row_per_account_and_one_platform_row(conn: Connection, world: World) -> None:
    raises(conn, "duplicate key", PER_ACCOUNT["halt_state"][0], a=world.a)
    raises(conn, "duplicate key", "INSERT INTO halt_state (halted, set_by) VALUES (TRUE, 'x')")


def test_one_account_owner_per_account(conn: Connection, world: World) -> None:
    owner_sql = (
        "INSERT INTO account_memberships (account_id, user_id, role)"
        " VALUES (:a, :u, 'account_owner')"
    )
    conn.execute(text(owner_sql), {"a": world.a, "u": user(conn)})
    raises(conn, "duplicate key", owner_sql, a=world.a, u=user(conn))


def test_users_hold_only_a_blind_index_and_a_sealed_email(conn: Connection) -> None:
    """TD-07 (0009): the plain-text email column is gone; the email HMAC must be 64 lower-case hex
    characters, and a live user needs the sealed email (ciphertext and a 12-byte nonce)."""
    columns = {
        r[0]
        for r in conn.execute(
            text("SELECT column_name FROM information_schema.columns WHERE table_name = 'users'")
        )
    }
    assert "email" not in columns
    raises(
        conn,
        "check constraint",
        "INSERT INTO users (email_hash, email_ct, email_nonce, password_hash)"
        " VALUES ('Not-A-Hash', decode('01', 'hex'), decode(repeat('00', 12), 'hex'), 'h')",
    )
    raises(
        conn,
        "check constraint",
        "INSERT INTO users (email_hash, password_hash) VALUES (repeat('a', 64), 'h')",
    )


# api_login: the login role the API uses -----------------------------------------------------------


def provision_in_transaction(conn: Connection) -> None:
    driver = conn.connection.driver_connection
    assert isinstance(driver, psycopg.Connection)
    with driver.cursor() as cur:
        roles.provision_api_login(cur, "probe-" + secrets.token_urlsafe(24))


def test_api_login_role_attributes(conn: Connection) -> None:
    provision_in_transaction(conn)
    row = conn.execute(
        text(
            "SELECT rolcanlogin, rolbypassrls, rolsuper, rolinherit,"
            " pg_has_role(oid, 'api_app', 'MEMBER')"
            " FROM pg_roles WHERE rolname = 'api_login'"
        )
    ).one()
    assert tuple(row) == (True, False, False, True, True)


def test_api_login_can_log_in_and_survives_a_migration_round_trip() -> None:
    """Commits: provisions api_login through the CLI, logs in with the password, then cleans up."""
    assert URL is not None
    password = "probe-" + secrets.token_urlsafe(24)
    env = {"DATABASE_URL": URL, "API_DB_PASSWORD": password}
    login_url = make_url(URL).set(username="api_login", password=password, drivername="postgresql")
    dsn = login_url.render_as_string(hide_password=False)
    owner = create_engine(URL)
    try:
        assert roles.main(["provision-api-login"], env) == 0
        assert roles.main(["provision-api-login"], env) == 0  # idempotent
        with psycopg.connect(dsn) as login, login.cursor() as cur:
            cur.execute("SELECT current_user, count(*) FROM halt_state")
            assert cur.fetchone() == ("api_login", 0)  # no account setting, nothing visible
            cur.execute("SELECT count(*) FROM alembic_version")  # what /ready reads
            assert cur.fetchone() == (1,)
        # A downgrade drops api_app even while api_login is a member; re-provisioning restores it.
        command.downgrade(Config(str(ALEMBIC_INI)), "0001")
        command.upgrade(Config(str(ALEMBIC_INI)), "head")
        assert roles.main(["provision-api-login"], env) == 0
        with psycopg.connect(dsn) as login, login.cursor() as cur:
            cur.execute("SELECT count(*) FROM alembic_version")
            assert cur.fetchone() == (1,)
    finally:
        with owner.begin() as c:
            c.execute(text("DROP ROLE IF EXISTS api_login"))
        owner.dispose()


# Migration 0003 (S2-03): session lookup by hash (#115) --------------------------------------------


def lookup_as(conn: Connection, role: str, session_hash: str = "", **values: str) -> None:
    """Act as ``role`` with ``app.session_hash`` set (or cleared) alongside the app.* settings."""
    act_as(conn, role, **values)
    conn.execute(text("SELECT set_config('app.session_hash', :h, true)"), {"h": session_hash})


@pytest.fixture
def three_sessions(conn: Connection, world: World) -> tuple[str, str, str]:
    """Two sessions for user A and one for user B, inserted as the owner."""
    hashes = (secrets.token_hex(32), secrets.token_hex(32), secrets.token_hex(32))
    for h, u in zip(hashes, (world.user_a, world.user_a, world.user_b), strict=True):
        conn.execute(text(SESSION_INSERT), {"h": h, "u": u})
    return hashes


@pytest.mark.parametrize("role", ["api_app", "probe"])
def test_a_session_hash_shows_exactly_its_own_row(
    conn: Connection, world: World, three_sessions: tuple[str, str, str], role: str
) -> None:
    a1, _, b1 = three_sessions
    who = world.probe if role == "probe" else role
    lookup_as(conn, who, a1)
    rows = conn.execute(text("SELECT id_hash, user_id FROM sessions")).all()
    assert [(h, str(u)) for h, u in rows] == [(a1, world.user_a)]
    lookup_as(conn, who, b1)
    rows = conn.execute(text("SELECT id_hash, user_id FROM sessions")).all()
    assert [(h, str(u)) for h, u in rows] == [(b1, world.user_b)]


@pytest.mark.parametrize("session_hash", ["", "0" * 64, "not-a-hash"])
def test_a_wrong_or_missing_hash_shows_nothing(
    conn: Connection, world: World, three_sessions: tuple[str, str, str], session_hash: str
) -> None:
    lookup_as(conn, "api_app", session_hash)
    assert scalar(conn, "SELECT count(*) FROM sessions") == 0
    updated = conn.execute(text("UPDATE sessions SET revoked_at = now()"))
    assert updated.rowcount == 0


def test_a_hash_with_a_user_setting_never_shows_another_users_sessions(
    conn: Connection, world: World, three_sessions: tuple[str, str, str]
) -> None:
    a1, a2, _ = three_sessions
    lookup_as(conn, "api_app", a1, user_id=world.user_a)
    assert set(conn.execute(text("SELECT id_hash FROM sessions")).scalars()) == {a1, a2}
    seen_b = scalar(conn, "SELECT count(*) FROM sessions WHERE user_id = :u", u=world.user_b)
    assert seen_b == 0


def test_a_hash_revokes_only_its_own_session(
    conn: Connection, world: World, three_sessions: tuple[str, str, str]
) -> None:
    a1, a2, b1 = three_sessions
    lookup_as(conn, "api_app", a1)
    assert conn.execute(text("UPDATE sessions SET revoked_at = now()")).rowcount == 1
    conn.execute(text("RESET ROLE"))
    revoked = conn.execute(
        text(
            "SELECT id_hash FROM sessions WHERE revoked_at IS NOT NULL AND id_hash IN (:a, :b, :c)"
        ),
        {"a": a1, "b": a2, "c": b1},
    ).scalars()
    assert list(revoked) == [a1]


@pytest.mark.parametrize(
    "statement",
    [
        "UPDATE sessions SET expires_at = now() + interval '1 year'",
        "UPDATE sessions SET user_id = :other",
        "UPDATE sessions SET role_context = 'admin'",
        "UPDATE sessions SET active_account_id = :account",
        "UPDATE sessions SET id_hash = 'x'",
        "UPDATE sessions SET created_at = now()",
        "UPDATE sessions SET public_id = gen_random_uuid()",
        "UPDATE sessions SET agent = 'chrome windows'",
        "UPDATE sessions SET password_leaked = false",  # 0048
    ],
)
def test_only_the_end_and_the_last_use_of_a_session_can_be_updated(
    conn: Connection, world: World, three_sessions: tuple[str, str, str], statement: str
) -> None:
    lookup_as(conn, "api_app", three_sessions[0], user_id=world.user_a)
    raises(conn, DENIED, statement, other=world.user_b, account=world.a)


def test_the_last_use_is_always_the_databases_own_time(
    conn: Connection, world: World, three_sessions: tuple[str, str, str]
) -> None:
    """TD-32: no caller can put the last use in the future and outlive the idle limit."""
    lookup_as(conn, "api_app", three_sessions[0], user_id=world.user_a)
    conn.execute(text("UPDATE sessions SET last_seen_at = now() + interval '1 year'"))
    seen = conn.execute(text("SELECT DISTINCT last_seen_at = now() FROM sessions")).scalars()
    assert list(seen) == [True]


def test_a_new_session_cannot_start_in_the_future(conn: Connection, world: World) -> None:
    """TD-32: a later start or last use would move both limits."""
    session = secrets.token_hex(32)
    lookup_as(conn, "api_app", session, user_id=world.user_a)
    times = conn.execute(
        text(
            "INSERT INTO sessions (id_hash, user_id, role_context, expires_at, created_at,"
            " last_seen_at) VALUES (:h, :u, 'viewer', now() + interval '1 hour',"
            " now() + interval '1 year', now() + interval '1 year')"
            " RETURNING created_at = now(), last_seen_at = now()"
        ),
        {"h": session, "u": world.user_a},
    ).one()
    assert tuple(times) == (True, True)
    raises(
        conn,
        "sessions_at_most_12_hours",
        "INSERT INTO sessions (id_hash, user_id, role_context, expires_at, created_at)"
        " VALUES (:h, :u, 'viewer', now() + interval '1 year', now() + interval '1 year')",
        h=secrets.token_hex(32),
        u=world.user_a,
    )


def test_no_session_can_last_longer_than_twelve_hours(conn: Connection, world: World) -> None:
    raises(
        conn,
        "sessions_at_most_12_hours",
        "INSERT INTO sessions (id_hash, user_id, role_context, expires_at)"
        " VALUES (:h, :u, 'viewer', now() + interval '12 hours 1 second')",
        h=secrets.token_hex(32),
        u=world.user_a,
    )


def test_a_hash_alone_cannot_insert_a_session(conn: Connection, world: World) -> None:
    h = secrets.token_hex(32)
    lookup_as(conn, "api_app", h)
    raises(conn, RLS_ERROR, SESSION_INSERT, h=h, u=world.user_a)


@pytest.mark.parametrize("context", ["account", "owner", "", "Viewer"])
def test_role_context_is_one_of_the_s2_03_values(
    conn: Connection, world: World, context: str
) -> None:
    raises(
        conn,
        "check constraint",
        "INSERT INTO sessions (id_hash, user_id, role_context, expires_at)"
        " VALUES (:h, :u, :c, now() + interval '1 hour')",
        h=secrets.token_hex(32),
        u=world.user_a,
        c=context,
    )


# Migration 0003: least-privilege grants for api_app ---------------------------------------------

NARROWED = [
    "INSERT INTO users (email_hash, password_hash) VALUES (repeat('a', 64), 'h')",
    "UPDATE users SET disabled_at = now()",
    "UPDATE users SET platform_role = 'owner'",
    "UPDATE users SET password_hash = 'h'",
    "UPDATE login_attempts SET success = TRUE",
    "INSERT INTO totp_secrets (user_id, ciphertext, nonce, key_version)"
    " VALUES (gen_random_uuid(), '\\x00', '\\x00', 1)",
    "UPDATE totp_secrets SET ciphertext = '\\x00'",
    "UPDATE totp_secrets SET key_version = 2",
    # S2-05 (0006): api_app may insert keys and update only sign_count, last_used_at,
    # backup_state and the revocation columns; never the key itself, its id or its owner.
    "UPDATE webauthn_credentials SET public_key = '\\x00'",
    "UPDATE webauthn_credentials SET credential_id = '\\x00'",
    "UPDATE webauthn_credentials SET user_id = gen_random_uuid()",
    "UPDATE webauthn_credentials SET label = 'x'",
    "DELETE FROM webauthn_credentials",
    "INSERT INTO webauthn_credentials (credential_id, user_id, public_key, label,"
    " backup_eligible, backup_state, revoked_at, revoked_reason)"
    " VALUES ('\\x00', gen_random_uuid(), '\\x00', 'x', false, false, now(), 'user')",
    "UPDATE webauthn_challenges SET challenge = '\\x00'",
    "UPDATE webauthn_challenges SET expires_at = now()",
    "DELETE FROM webauthn_challenges",
    "INSERT INTO account_memberships (account_id, user_id, role)"
    " VALUES (gen_random_uuid(), gen_random_uuid(), 'viewer')",
    "UPDATE account_memberships SET role = 'account_owner'",
    "INSERT INTO invitations (email_hash, token_hash, invited_by, account_role, expires_at)"
    " VALUES ('e', 't', gen_random_uuid(), 'viewer', now())",
    "UPDATE invitations SET used_at = now()",
    "INSERT INTO audit_log (account_id, actor, action) VALUES (gen_random_uuid(), 'api', 'x')",
    "INSERT INTO audit_log (actor, action) VALUES ('api', 'auth.forged')",
    "DELETE FROM login_attempts",
    "DELETE FROM totp_secrets",
]


@pytest.mark.parametrize("statement", NARROWED)
def test_narrowed_grant_is_denied_to_api_app(
    conn: Connection, world: World, statement: str
) -> None:
    act_as(conn, "api_app", account_id=world.a, user_id=world.user_a, scope="platform")
    raises(conn, DENIED, statement)


# Migration 0003: record_auth_event --------------------------------------------------------------

RECORD = "SELECT record_auth_event(:u, :action, CAST(:details AS jsonb))"


@pytest.fixture
def mark(conn: Connection) -> int:
    """The highest audit id before the test: other suites may have committed platform rows."""
    highest: int = conn.execute(text("SELECT coalesce(max(id), 0) FROM audit_log")).scalar_one()
    return highest


def platform_audit(conn: Connection, since: int) -> list[tuple[object, ...]]:
    conn.execute(text("RESET ROLE"))
    rows = conn.execute(
        text(
            "SELECT account_id, actor, action, actor_user_id, details FROM audit_log"
            " WHERE account_id IS NULL AND id > :since ORDER BY id"
        ),
        {"since": since},
    ).all()
    return [tuple(r) for r in rows]


def test_record_auth_event_writes_a_platform_row(conn: Connection, world: World, mark: int) -> None:
    act_as(conn, "api_app", account_id=world.a, scope="caller-value")
    conn.execute(
        text(RECORD), {"u": world.user_a, "action": "auth.login.success", "details": '{"n": 1}'}
    )
    # The caller's scope is restored, so the platform row is not visible to it afterwards.
    assert scalar(conn, "SELECT current_setting('app.scope', true)") == "caller-value"
    assert scalar(conn, "SELECT count(*) FROM audit_log WHERE account_id IS NULL") == 0
    rows = platform_audit(conn, mark)
    assert [(a, actor, act, str(u), d) for a, actor, act, u, d in rows] == [
        (None, "api", "auth.login.success", world.user_a, {"n": 1})
    ]


def test_record_auth_event_accepts_no_user_and_no_details(conn: Connection, mark: int) -> None:
    act_as(conn, "api_app")
    conn.execute(text(RECORD), {"u": None, "action": "auth.login.failure", "details": None})
    assert platform_audit(conn, mark) == [(None, "api", "auth.login.failure", None, {})]


@pytest.mark.parametrize(
    "action",
    [
        "risk.halt.clear",
        "",
        "auth",
        "authx.login",
        "AUTH.login",
        " auth.x",
        None,
        "auth." + "x" * 60,
    ],
)
def test_record_auth_event_refuses_other_actions(
    conn: Connection, world: World, mark: int, action: str | None
) -> None:
    act_as(conn, "api_app", account_id=world.a)
    raises(conn, "only auth", RECORD, u=world.user_a, action=action, details="{}")
    assert platform_audit(conn, mark) == []


@pytest.mark.parametrize("role", ["trading_app", "probe"])
def test_other_roles_cannot_record_auth_events(conn: Connection, world: World, role: str) -> None:
    act_as(conn, world.probe if role == "probe" else role)
    raises(conn, DENIED, RECORD, u=None, action="auth.logout", details="{}")


def test_api_login_records_auth_events_through_api_app(conn: Connection, mark: int) -> None:
    provision_in_transaction(conn)
    act_as(conn, "api_login")
    conn.execute(text(RECORD), {"u": None, "action": "auth.logout", "details": "{}"})
    assert len(platform_audit(conn, mark)) == 1


def test_record_auth_event_is_security_definer_with_a_fixed_search_path(conn: Connection) -> None:
    row = conn.execute(
        text(
            "SELECT prosecdef, proconfig, pg_get_userbyid(proowner) = ("
            "  SELECT pg_get_userbyid(relowner) FROM pg_class WHERE oid = 'audit_log'::regclass)"
            " FROM pg_proc WHERE proname = 'record_auth_event'"
        )
    ).one()
    assert tuple(row) == (True, ["search_path=pg_catalog, public"], True)
    public_execute = scalar(
        conn,
        "SELECT has_function_privilege('public', 'record_auth_event(uuid, text, jsonb)',"
        " 'EXECUTE')",
    )
    assert public_execute is False


# TD-08: the capital ledger by account, for the engine role -----------------------------------


def test_trading_app_sees_only_the_active_accounts_ledger(conn: Connection, world: World) -> None:
    """With app.account_id = A only A's rows, with B only B's, with none set none at all."""
    query = "SELECT DISTINCT account_id FROM capital_ledger"
    for account in (world.a, world.b):
        act_as(conn, "trading_app", account_id=account)
        assert {str(r) for r in conn.execute(text(query)).scalars()} == {account}
    act_as(conn, "trading_app")
    assert conn.execute(text(query)).first() is None
    act_as(conn, "trading_app", scope="platform")  # platform scope reads no account rows
    assert conn.execute(text(query)).first() is None


def test_api_app_cannot_read_the_capital_ledger_in_any_scope(
    conn: Connection, world: World
) -> None:
    for values in ({"account_id": world.a}, {"scope": "platform"}, {}):
        act_as(conn, "api_app", **values)
        raises(conn, DENIED, "SELECT count(*) FROM capital_ledger")
