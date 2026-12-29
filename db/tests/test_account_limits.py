"""Migration 0045 (TD-67, A76): an account's own risk limits, never looser than the platform's.

Each test runs in a transaction that is rolled back, except the two at once. "Later" is asked of
``account_risk_limits_in_force`` with a later moment, because the database clock cannot be moved.
"""

from __future__ import annotations

import random
from collections.abc import Iterator
from datetime import datetime, timedelta
from decimal import Decimal
from typing import Any

import pytest
from sqlalchemy import Connection, Engine, create_engine, text
from sqlalchemy.exc import DBAPIError

from .test_strategy_config import (
    ASSERTION,
    DENIED,
    URL,
    World,
    act_as,
    make_world,
    one,
    set_halt,
    set_local,
    side_by_side,
)

D = Decimal
PLATFORM = (D("0.005"), D("0.02"), D("0.10"))
SET = "SELECT result, version, effective_at FROM account_risk_limits_set(:u, :a, :r, :d, :m, :h)"
CANCEL = "SELECT account_risk_limits_cancel(:u, :a, :c)"
IN_FORCE = (
    "SELECT risk_per_trade, daily_loss_limit, max_drawdown FROM"
    " account_risk_limits_in_force(:a, CAST(:t AS timestamptz))"
)
DAY = timedelta(hours=24)


@pytest.fixture
def conn() -> Iterator[Connection]:
    assert URL is not None
    engine = create_engine(URL)
    with engine.connect() as connection:
        transaction = connection.begin()
        yield connection
        transaction.rollback()
    engine.dispose()


@pytest.fixture
def world(conn: Connection) -> World:
    return make_world(conn)


def choose(conn: Connection, world: World, *values: str, user: str = "") -> tuple[Any, ...]:
    act_as(conn, "api_app", user or world.alice, world.account_a)
    risk, daily, drawdown = values
    return one(
        conn, SET, u=user or world.alice, a=world.account_a,
        r=risk, d=daily, m=drawdown, h=ASSERTION,
    )  # fmt: skip


def in_force(conn: Connection, world: World, at: datetime | None = None) -> tuple[Any, ...]:
    act_as(conn, "risk_app", "", world.account_a)
    moment = at or one(conn, "SELECT clock_timestamp()")[0]
    return one(conn, IN_FORCE, a=world.account_a, t=moment)


def cancel(conn: Connection, world: World, version: object, *, user: str = "") -> object:
    act_as(conn, "api_app", user or world.alice, world.account_a)
    change = one(conn, "SELECT id FROM account_risk_limits WHERE version = :v", v=version)[0]
    return one(conn, CANCEL, u=user or world.alice, a=world.account_a, c=change)[0]


def owner_scope(conn: Connection, account: str) -> None:
    conn.execute(text("RESET ROLE"))
    set_local(conn, "app.account_id", account)


# The rows ----------------------------------------------------------------------------------------


def test_every_account_starts_with_the_platforms_values(conn: Connection, world: World) -> None:
    assert in_force(conn, world) == PLATFORM
    conn.execute(text("RESET ROLE"))
    accounts = [a for (a,) in conn.execute(text("SELECT id FROM accounts"))]
    for account in accounts:  # the ones from before the migration too
        set_local(conn, "app.account_id", str(account))
        first = "SELECT count(*) FROM account_risk_limits WHERE version = 1 AND account_id = :a"
        assert one(conn, first, a=account) == (1,)


def test_a_new_account_leaves_the_callers_scope_as_it_was(conn: Connection, world: World) -> None:
    set_local(conn, "app.account_id", world.account_b)
    conn.execute(text("INSERT INTO accounts (display_name) VALUES ('third')"))
    assert one(conn, "SELECT app_account_id()::text") == (world.account_b,)


@pytest.mark.parametrize(
    "values",
    [
        ("0.005001", "0.02", "0.10"),
        ("0.005", "0.020001", "0.10"),
        ("0.005", "0.02", "0.100001"),
        ("0", "0.02", "0.10"),
        ("0.005", "0", "0.10"),
        ("0.005", "0.02", "0"),
        ("-0.001", "0.02", "0.10"),
        ("NaN", "0.02", "0.10"),
        ("Infinity", "0.02", "0.10"),
        ("0.0000001", "0.02", "0.10"),
        (None, "0.02", "0.10"),
    ],
)
def test_the_database_itself_refuses_a_value_outside_the_range(
    conn: Connection, world: World, values: tuple[str, str, str]
) -> None:
    with pytest.raises(DBAPIError, match="violates"), conn.begin_nested():
        choose(conn, world, *values)
    owner_scope(conn, world.account_a)
    with pytest.raises(DBAPIError, match="violates"), conn.begin_nested():
        conn.execute(  # written directly, by the table's owner
            text(
                "UPDATE account_risk_limits SET risk_per_trade = :r, daily_loss_limit = :d,"
                " max_drawdown = :m"
            ),
            dict(zip("rdm", values, strict=True)),
        )
    assert in_force(conn, world) == PLATFORM


# Who may read and change -------------------------------------------------------------------------


@pytest.mark.parametrize("role", ["api_app", "risk_app", "trading_app", "feed_app"])
def test_no_role_writes_the_table(conn: Connection, world: World, role: str) -> None:
    act_as(conn, role, world.alice, world.account_a)
    for sql in (
        "INSERT INTO account_risk_limits (account_id) VALUES (app_account_id())",
        "UPDATE account_risk_limits SET cancelled_at = now()",
        "DELETE FROM account_risk_limits",
    ):
        with pytest.raises(DBAPIError, match=DENIED), conn.begin_nested():
            conn.execute(text(sql))


@pytest.mark.parametrize("role", ["risk_app", "trading_app", "feed_app"])
def test_only_the_api_may_change_limits(conn: Connection, world: World, role: str) -> None:
    act_as(conn, role, world.alice, world.account_a)
    nobody = {"u": world.alice, "a": world.account_a}
    with pytest.raises(DBAPIError, match=DENIED), conn.begin_nested():
        conn.execute(text(SET), nobody | {"r": "0.001", "d": "0.01", "m": "0.05", "h": ASSERTION})
    with pytest.raises(DBAPIError, match=DENIED), conn.begin_nested():
        conn.execute(text(CANCEL), nobody | {"c": world.account_a})


def test_only_the_account_owner_changes_or_cancels(conn: Connection, world: World) -> None:
    assert choose(conn, world, "0.001", "0.01", "0.05")[0] == "set"
    assert choose(conn, world, "0.005", "0.02", "0.10")[0] == "waiting"
    for user in (world.viewer, world.carol, world.owner):
        with pytest.raises(DBAPIError, match="account owner only"), conn.begin_nested():
            choose(conn, world, "0.002", "0.01", "0.05", user=user)
        with pytest.raises(DBAPIError, match="account owner only"), conn.begin_nested():
            cancel(conn, world, 3, user=user)
    act_as(conn, "api_app", world.alice, world.account_a)
    with pytest.raises(DBAPIError, match="session user and account"), conn.begin_nested():
        one(
            conn, SET, u=world.alice, a=world.account_b,
            r="0.001", d="0.01", m="0.05", h=ASSERTION,
        )  # fmt: skip


def test_another_accounts_limits_are_never_read_or_changed(conn: Connection, world: World) -> None:
    choose(conn, world, "0.001", "0.01", "0.05")
    waiting = choose(conn, world, "0.002", "0.01", "0.05")
    change = one(conn, "SELECT id FROM account_risk_limits WHERE version = :v", v=waiting[1])[0]
    for role in ("api_app", "risk_app"):
        act_as(conn, role, world.carol, world.account_b)
        assert one(conn, "SELECT count(*) FROM account_risk_limits") == (1,)
        found = conn.execute(text(IN_FORCE), {"a": world.account_a, "t": "infinity"})
        assert found.first() is None
        assert one(conn, IN_FORCE, a=world.account_b, t="infinity") == PLATFORM
    act_as(conn, "api_app", world.carol, world.account_b)
    assert one(conn, CANCEL, u=world.carol, a=world.account_b, c=change) == ("not_found",)


# Stricter now, looser later ----------------------------------------------------------------------


def test_a_stricter_choice_is_in_force_at_once(conn: Connection, world: World) -> None:
    result, version, effective = choose(conn, world, "0.004", "0.02", "0.10")
    assert (result, version) == ("set", 2)
    assert in_force(conn, world, effective) == (D("0.004"), D("0.02"), D("0.10"))
    assert choose(conn, world, "0.004", "0.02", "0.10")[0] == "set"  # the same is not looser


@pytest.mark.parametrize(
    "looser",
    [
        ("0.002001", "0.01", "0.05"),
        ("0.002", "0.010001", "0.05"),
        ("0.002", "0.01", "0.050001"),
        ("0.001", "0.001", "0.06"),  # one looser value holds back the two stricter ones
    ],
)
def test_one_looser_value_makes_the_whole_change_wait_24_hours(
    conn: Connection, world: World, looser: tuple[str, str, str]
) -> None:
    choose(conn, world, "0.002", "0.01", "0.05")
    before = in_force(conn, world)
    result, _, effective = choose(conn, world, *looser)
    set_at = one(conn, "SELECT set_at FROM account_risk_limits WHERE version = 3")[0]
    assert (result, effective - set_at) == ("waiting", DAY)
    assert in_force(conn, world) == before
    assert in_force(conn, world, effective - timedelta(seconds=1)) == before
    assert in_force(conn, world, effective + timedelta(seconds=1)) == tuple(map(D, looser))


def test_a_cancelled_change_never_takes_effect(conn: Connection, world: World) -> None:
    choose(conn, world, "0.002", "0.01", "0.05")
    before = in_force(conn, world)
    _, version, effective = choose(conn, world, "0.005", "0.02", "0.10")
    assert cancel(conn, world, version) == "cancelled"
    assert cancel(conn, world, version) == "already_cancelled"
    assert cancel(conn, world, 2) == "already_effective"
    assert in_force(conn, world, effective + DAY) == before


def test_a_newer_change_replaces_the_waiting_one(conn: Connection, world: World) -> None:
    choose(conn, world, "0.002", "0.01", "0.05")
    _, first, effective = choose(conn, world, "0.005", "0.02", "0.10")
    assert choose(conn, world, "0.001", "0.01", "0.05")[0] == "set"
    assert cancel(conn, world, first) == "already_replaced"
    assert in_force(conn, world, effective + DAY) == (D("0.001"), D("0.01"), D("0.05"))


@pytest.mark.parametrize(("account", "platform"), [(True, False), (False, True)])
def test_a_looser_change_is_refused_while_halted_and_a_stricter_one_is_not(
    conn: Connection, world: World, account: bool, platform: bool
) -> None:
    choose(conn, world, "0.002", "0.01", "0.05")
    _, waiting, _ = choose(conn, world, "0.003", "0.01", "0.05")
    set_halt(conn, world_account=world.account_a, account=account, platform=platform)
    assert choose(conn, world, "0.004", "0.01", "0.05") == ("halted", None, None)
    assert cancel(conn, world, waiting) == "cancelled"  # the refused change replaced nothing
    assert choose(conn, world, "0.001", "0.01", "0.05")[0] == "set"
    assert one(conn, "SELECT coalesce(current_setting('app.scope', true), '')") == ("",)


@pytest.mark.parametrize("seed", range(4))
def test_no_order_of_changes_ever_gives_a_looser_value(
    conn: Connection, world: World, seed: int
) -> None:
    """Any mix of changes, waits (the rows are moved back in time) and cancellations: never above
    the platform's values, and looser than the last one only after a change waited its 24 hours."""
    pick = random.Random(seed)  # noqa: S311 - test data
    before = in_force(conn, world)
    for _ in range(25):
        step = pick.choice(["choose", "choose", "wait", "cancel"])
        waited = step == "wait"
        if step == "choose":
            values = [str(most * pick.randint(1, 10) / 10) for most in PLATFORM]
            choose(conn, world, *values)
        elif step == "cancel":
            newest = one(conn, "SELECT max(version) FROM account_risk_limits")[0]
            cancel(conn, world, newest)
        else:
            owner_scope(conn, world.account_a)
            conn.execute(
                text(
                    "UPDATE account_risk_limits SET set_at = set_at - interval '1 day',"
                    " effective_at = effective_at - interval '1 day',"
                    " cancelled_at = cancelled_at - interval '1 day',"
                    " replaced_at = replaced_at - interval '1 day'"
                )
            )
        now = in_force(conn, world)
        assert all(0 < value <= most for value, most in zip(now, PLATFORM, strict=True))
        if not waited:
            assert all(value <= last for value, last in zip(now, before, strict=True))
        before = now


# Two at once -------------------------------------------------------------------------------------


@pytest.fixture
def committed() -> Iterator[tuple[Engine, World]]:
    assert URL is not None
    engine = create_engine(URL)
    with engine.begin() as setup:
        found = make_world(setup)
    yield engine, found
    with engine.begin() as after:
        set_halt(after, world_account=found.account_a, account=True, platform=True)
    engine.dispose()


def test_a_change_that_waited_for_another_is_compared_with_it(
    committed: tuple[Engine, World],
) -> None:
    """Stricter than the values before, looser than the ones just set: it must wait."""
    engine, world = committed
    first, second = side_by_side(
        engine,
        lambda conn: choose(conn, world, "0.001", "0.01", "0.05"),
        lambda conn: choose(conn, world, "0.003", "0.01", "0.05"),
    )
    assert (first[0], second[0]) == ("set", "waiting")
    with engine.begin() as conn:
        assert in_force(conn, world) == (D("0.001"), D("0.01"), D("0.05"))


# The audit log -----------------------------------------------------------------------------------


def test_every_change_and_cancellation_is_audited_once(conn: Connection, world: World) -> None:
    choose(conn, world, "0.002", "0.01", "0.05")
    choose(conn, world, "0.005", "0.02", "0.10")
    cancel(conn, world, 3)
    set_halt(conn, world_account=world.account_a, account=True, platform=False)
    assert choose(conn, world, "0.005", "0.02", "0.10")[0] == "halted"
    owner_scope(conn, world.account_a)
    rows = conn.execute(
        text(
            "SELECT action, actor_user_id::text, details FROM audit_log"
            " WHERE account_id = :a AND action LIKE 'risk.limits.%' ORDER BY id"
        ),
        {"a": world.account_a},
    ).all()
    assert [(r[0], r[1], r[2]["version"]) for r in rows] == [
        ("risk.limits.changed", world.alice, 2),
        ("risk.limits.changed", world.alice, 3),
        ("risk.limits.cancelled", world.alice, 3),
    ]
    assert rows[0][2]["risk_per_trade"] == "0.002"
    assert ASSERTION not in str(rows)
