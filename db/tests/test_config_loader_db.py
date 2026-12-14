"""S3-09a: the engine loader against PostgreSQL, with a frozen clock (CI's database job).

Rows are written through the real functions as ``api_app``; the loader reads as ``trading_app``.
Each test runs in a transaction that is rolled back.
"""

from __future__ import annotations

import json
import os
import uuid
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Any

import psycopg
import pytest
from engine.config_loader import effective_configs

URL = os.environ.get("DATABASE_URL")
if not URL:
    if os.environ.get("REQUIRE_DB") == "1":
        raise RuntimeError("REQUIRE_DB=1 but DATABASE_URL is not set")
    pytest.skip("DATABASE_URL not set; database tests run in CI", allow_module_level=True)

NOW = datetime(2026, 12, 9, 12, 0, tzinfo=UTC)


@pytest.fixture
def db() -> Iterator[psycopg.Connection[Any]]:
    assert URL is not None
    with psycopg.connect(URL.replace("postgresql+psycopg://", "postgresql://", 1)) as conn:
        yield conn
        conn.rollback()


def _set(cur: Any, name: str, value: str) -> None:
    cur.execute("SELECT set_config(%s, %s, true)", (name, value))


def _world(cur: Any) -> tuple[str, str]:
    """A user who owns a fresh account (as the table owner)."""
    cur.execute(
        "INSERT INTO users (email_hash, email_ct, email_nonce, password_hash) VALUES"
        " (encode(sha256(convert_to(%s, 'UTF8')), 'hex'), decode('01', 'hex'),"
        " decode(repeat('00', 12), 'hex'), 'not-a-real-hash') RETURNING id",
        (f"{uuid.uuid4().hex}@example.invalid",),
    )
    user = str(cur.fetchone()[0])
    cur.execute("INSERT INTO accounts (display_name) VALUES ('loader') RETURNING id")
    account = str(cur.fetchone()[0])
    _set(cur, "app.account_id", account)
    cur.execute(
        "INSERT INTO account_memberships (account_id, user_id, role)"
        " VALUES (%s, %s, 'account_owner')",
        (account, user),
    )
    # Both halts start set (0001, 0002) and a risk-increasing approval is refused while either is;
    # cleared here inside the test's rolled-back transaction.
    _set(cur, "app.scope", "platform")
    cur.execute(
        "UPDATE halt_state SET halted = FALSE, level = NULL, reason = NULL"
        " WHERE account_id = %s OR account_id IS NULL",
        (account,),
    )
    _set(cur, "app.scope", "")
    return user, account


def _as_api(cur: Any, user: str, account: str) -> None:
    cur.execute("RESET ROLE")
    _set(cur, "app.user_id", user)
    _set(cur, "app.account_id", account)
    cur.execute('SET LOCAL ROLE "api_app"')


def _propose_and_approve(  # noqa: PLR0913
    cur: Any,
    user: str,
    account: str,
    *,
    strategy: str = "ema_rsi_trend",
    allocation: str = "0.25",
    increasing: bool,
    approve: bool = True,
) -> tuple[str, datetime | None]:
    _as_api(cur, user, account)
    cur.execute(
        "SELECT config_id FROM strategy_config_propose(%s, %s, %s, %s::jsonb, ARRAY['BTC/USDT'],"
        " %s::numeric, %s, %s)",
        (
            user,
            account,
            strategy,
            json.dumps({"stop_distance": "0.02"}),
            allocation,
            increasing,
            "a" * 64,
        ),
    )
    config = str(cur.fetchone()[0])
    effective_at = None
    if approve:
        cur.execute(
            "SELECT effective_at FROM strategy_config_approve(%s, %s, %s, %s, %s)",
            (user, account, config, "a" * 64, "b" * 64),
        )
        effective_at = cur.fetchone()[0]
    cur.execute("RESET ROLE")
    return config, effective_at


def _in_force_now(cur: Any, account: str, config: str) -> None:
    """Move ``config``'s approval 25 hours into the past (as the table owner), so it is in force."""
    cur.execute("RESET ROLE")
    _set(cur, "app.account_id", account)
    cur.execute(
        "UPDATE config_approvals SET approved_at = approved_at - interval '25 hours',"
        " effective_at = approved_at - interval '25 hours' WHERE config_id = %s",
        (config,),
    )


def _load(
    db: psycopg.Connection[Any], account: str, now: datetime
) -> tuple[dict[str, Any], list[Any]]:
    with db.cursor() as cur:
        cur.execute("RESET ROLE")
        cur.execute('SET LOCAL ROLE "trading_app"')
    return effective_configs(db, uuid.UUID(account), now)


def test_no_configuration_means_cash(db: psycopg.Connection[Any]) -> None:
    with db.cursor() as cur:
        _, account = _world(cur)
    assert _load(db, account, NOW) == ({}, [])


def test_an_unapproved_change_has_no_effect(db: psycopg.Connection[Any]) -> None:
    with db.cursor() as cur:
        user, account = _world(cur)
        _propose_and_approve(cur, user, account, increasing=False, approve=False)
    assert _load(db, account, datetime.now(UTC) + timedelta(days=30))[0] == {}


def test_a_risk_increase_waits_24_hours_with_a_frozen_clock(db: psycopg.Connection[Any]) -> None:
    with db.cursor() as cur:
        user, account = _world(cur)
        config, effective_at = _propose_and_approve(cur, user, account, increasing=True)
    assert effective_at is not None
    assert _load(db, account, effective_at - timedelta(seconds=1))[0] == {}
    in_force, _ = _load(db, account, effective_at)
    assert str(in_force["ema_rsi_trend"].config_id) == config
    assert in_force["ema_rsi_trend"].allocation == Decimal("0.25")


def test_the_latest_in_force_wins(db: psycopg.Connection[Any]) -> None:
    with db.cursor() as cur:
        user, account = _world(cur)
        _first, first_at = _propose_and_approve(cur, user, account, increasing=False)
        second, second_at = _propose_and_approve(
            cur, user, account, allocation="0.10", increasing=False
        )
    assert first_at is not None and second_at is not None
    in_force, _ = _load(db, account, second_at)
    assert str(in_force["ema_rsi_trend"].config_id) == second


def test_a_cancelled_increase_never_takes_effect(db: psycopg.Connection[Any]) -> None:
    with db.cursor() as cur:
        user, account = _world(cur)
        kept, _kept_at = _propose_and_approve(cur, user, account, increasing=False)
        _in_force_now(cur, account, kept)
        pending, pending_at = _propose_and_approve(
            cur, user, account, allocation="0.50", increasing=True
        )
        _as_api(cur, user, account)
        cur.execute("SELECT strategy_config_cancel(%s, %s, %s)", (user, account, pending))
        cancelled = cur.fetchone()
        assert cancelled is not None and cancelled[0] == "cancelled"
        cur.execute("RESET ROLE")
    assert pending_at is not None
    in_force, _ = _load(db, account, pending_at + timedelta(days=1))
    assert str(in_force["ema_rsi_trend"].config_id) == kept


def test_another_accounts_configuration_is_invisible(db: psycopg.Connection[Any]) -> None:
    with db.cursor() as cur:
        user, account = _world(cur)
        _propose_and_approve(cur, user, account, increasing=False)
        _, other = _world(cur)
    assert _load(db, other, datetime.now(UTC) + timedelta(days=2))[0] == {}


def test_an_invalid_newest_row_fails_closed_without_falling_back(
    db: psycopg.Connection[Any],
) -> None:
    with db.cursor() as cur:
        user, account = _world(cur)
        first, _ = _propose_and_approve(cur, user, account, increasing=False)
        _in_force_now(cur, account, first)
        # The same content against the first in force: not an increase, so in force at once.
        newest, newest_at = _propose_and_approve(cur, user, account, increasing=False)
        _set(cur, "app.account_id", account)  # the table owner corrupts the newest row
        cur.execute("UPDATE strategy_configs SET params = '{\"x\": 1}' WHERE id = %s", (newest,))
    assert newest_at is not None
    in_force, skipped = _load(db, account, newest_at)
    assert in_force == {} and [str(s) for s in skipped] == [newest]


def test_an_older_pending_increase_never_replaces_a_newer_reduction(
    db: psycopg.Connection[Any],
) -> None:
    """The second review of #197: v1 at 0.05 in force; v2 at 0.5 approved (pending 24 hours);
    v3 at 0.04 approved (at once). The loader returns v3 before and long after v2's effective_at."""
    with db.cursor() as cur:
        user, account = _world(cur)
        v1, _ = _propose_and_approve(cur, user, account, allocation="0.05", increasing=False)
        _in_force_now(cur, account, v1)
        _v2, v2_at = _propose_and_approve(cur, user, account, allocation="0.5", increasing=True)
        v3, _ = _propose_and_approve(cur, user, account, allocation="0.04", increasing=False)
    assert v2_at is not None
    for when in (
        v2_at - timedelta(seconds=1),
        v2_at,
        v2_at + timedelta(seconds=1),
        v2_at + timedelta(days=30),
    ):
        in_force, skipped = _load(db, account, when)
        assert str(in_force["ema_rsi_trend"].config_id) == v3, when
        assert in_force["ema_rsi_trend"].allocation == Decimal("0.04")
        assert skipped == []
