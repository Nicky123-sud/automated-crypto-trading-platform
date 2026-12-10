"""Migration 0015 (S4-03): equity snapshots and the capital floor, which never decreases.

Each test runs in a transaction that is rolled back, as the owner role ``DATABASE_URL`` names,
switching to ``api_app`` or ``risk_app`` with ``SET LOCAL ROLE``.
"""

from __future__ import annotations

import os
from collections.abc import Iterator
from dataclasses import dataclass
from decimal import Decimal

import pytest
from sqlalchemy import Connection, create_engine, text
from sqlalchemy.exc import DBAPIError

from .test_invitations import add_account, add_user

URL = os.environ.get("DATABASE_URL")
if not URL:
    if os.environ.get("REQUIRE_DB") == "1":
        raise RuntimeError("REQUIRE_DB=1 but DATABASE_URL is not set")
    pytest.skip("DATABASE_URL not set; database tests run in CI", allow_module_level=True)

DENIED = "permission denied"
NEVER_LOWER = "never decreases"
SET_STARTING = "SELECT capital_set_starting(:u, :a, CAST(:c AS numeric), :l)"
SET_RATCHET = "SELECT capital_set_ratchet(:u, :a, :on, CAST(:f AS numeric))"
API_FUNCTIONS = (
    "capital_set_starting(uuid, uuid, numeric, text)",
    "capital_set_ratchet(uuid, uuid, boolean, numeric)",
)
RISK_FUNCTION = "capital_observe(uuid, numeric)"


@dataclass(frozen=True)
class World:
    owner: str  # platform owner
    alice: str  # account owner of account
    account: str
    other: str  # another account


@pytest.fixture
def conn() -> Iterator[Connection]:
    assert URL is not None
    engine = create_engine(URL)
    with engine.connect() as connection:
        transaction = connection.begin()
        yield connection
        transaction.rollback()
    engine.dispose()


def set_local(conn: Connection, name: str, value: str) -> None:
    conn.execute(text("SELECT set_config(:k, :v, true)"), {"k": name, "v": value})


def act_as(conn: Connection, role: str, user_id: str = "", account_id: str = "") -> None:
    conn.execute(text("RESET ROLE"))
    set_local(conn, "app.user_id", user_id)
    set_local(conn, "app.account_id", account_id)
    set_local(conn, "app.scope", "platform" if role == "api_app" and not account_id else "")
    conn.execute(text(f'SET LOCAL ROLE "{role}"'))


def scalar(conn: Connection, sql: str, **params: object) -> object:
    return conn.execute(text(sql), params).scalar_one()


@pytest.fixture
def world(conn: Connection) -> World:
    owner, _ = add_user(conn, "owner")
    alice, _ = add_user(conn)
    carol, _ = add_user(conn)
    return World(owner, alice, add_account(conn, alice), add_account(conn, carol))


def set_starting(conn: Connection, world: World, amount: str = "1000") -> object:
    act_as(conn, "api_app", world.owner)
    return scalar(conn, SET_STARTING, u=world.owner, a=world.account, c=amount, l="testnet")


def state(conn: Connection, world: World) -> tuple[object, ...]:
    conn.execute(text("RESET ROLE"))
    set_local(conn, "app.account_id", world.account)
    return tuple(
        conn.execute(
            text(
                "SELECT starting_capital, floor, high_water_equity, ratchet_enabled,"
                " ratchet_fraction FROM capital_floor_state WHERE account_id = :a"
            ),
            {"a": world.account},
        ).one()
    )


def observe(conn: Connection, world: World, equity: str) -> object:
    act_as(conn, "risk_app", account_id=world.account)
    return scalar(
        conn, "SELECT capital_observe(:a, CAST(:e AS numeric))", a=world.account, e=equity
    )


# Grants ------------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("signature", "grantee"),
    [*((s, "api_app") for s in API_FUNCTIONS), (RISK_FUNCTION, "risk_app")],
)
def test_each_function_has_exactly_one_caller(
    conn: Connection, signature: str, grantee: str
) -> None:
    for role in ("api_app", "risk_app", "trading_app", "public"):
        allowed = scalar(
            conn, "SELECT has_function_privilege(:r, :s, 'EXECUTE')", r=role, s=signature
        )
        assert allowed is (role == grantee), role
    definer, config = conn.execute(
        text("SELECT prosecdef, proconfig FROM pg_proc WHERE oid = CAST(:s AS regprocedure)"),
        {"s": signature},
    ).one()
    assert definer is True and config == ["search_path=pg_catalog, public"]


@pytest.mark.parametrize(
    ("table", "role", "allowed"),
    [
        ("equity_snapshots", "risk_app", {"SELECT", "INSERT"}),
        ("equity_snapshots", "api_app", {"SELECT"}),
        ("equity_snapshots", "trading_app", set()),
        ("capital_floor_state", "risk_app", {"SELECT"}),
        ("capital_floor_state", "api_app", {"SELECT"}),
        ("capital_floor_state", "trading_app", set()),
    ],
)
def test_table_grants(conn: Connection, table: str, role: str, allowed: set[str]) -> None:
    for privilege in ("SELECT", "INSERT", "UPDATE", "DELETE"):
        granted = scalar(
            conn, "SELECT has_table_privilege(:r, :t, :p)", r=role, t=table, p=privilege
        )
        assert granted is (privilege in allowed), privilege


# Starting capital (decision 2) --------------------------------------------------------------------


def test_the_platform_owner_sets_c0_once_and_it_is_audited(conn: Connection, world: World) -> None:
    assert set_starting(conn, world, "1234.5") == "set"
    assert set_starting(conn, world, "9999") == "already_set"
    assert state(conn, world) == (
        Decimal("1234.5"),
        Decimal("1111.050"),
        Decimal("1234.5"),
        False,
        None,
    )
    conn.execute(text("RESET ROLE"))
    set_local(conn, "app.account_id", world.account)
    details = conn.execute(
        text(
            "SELECT details FROM audit_log WHERE account_id = :a"
            " AND action = 'capital.starting.set'"
        ),
        {"a": world.account},
    ).all()
    assert [d[0] for d in details] == [{"starting_capital": "1234.5", "label": "testnet"}]


@pytest.mark.parametrize("who", ["alice", "nobody"])
def test_only_the_platform_owner_sets_capital(conn: Connection, world: World, who: str) -> None:
    actor = world.alice if who == "alice" else world.owner
    act_as(conn, "api_app", world.alice)  # alice's session, whoever the actor claims to be
    with pytest.raises(DBAPIError, match=r"platform owner only|session user"), conn.begin_nested():
        conn.execute(text(SET_STARTING), {"u": actor, "a": world.account, "c": "1", "l": "testnet"})


def test_an_unknown_account_and_bad_values_are_refused(conn: Connection, world: World) -> None:
    act_as(conn, "api_app", world.owner)
    with pytest.raises(DBAPIError, match="no such account"), conn.begin_nested():
        conn.execute(
            text(SET_STARTING),
            {
                "u": world.owner,
                "a": "00000000-0000-0000-0000-000000000000",
                "c": "1",
                "l": "testnet",
            },
        )
    for amount, label in (("0", "testnet"), ("-5", "testnet"), ("100", "live")):
        with pytest.raises(DBAPIError, match="check constraint"), conn.begin_nested():
            conn.execute(
                text(SET_STARTING), {"u": world.owner, "a": world.account, "c": amount, "l": label}
            )


# The floor never decreases (decision 3, A45) ------------------------------------------------------


@pytest.mark.parametrize(
    ("assignment", "message"),
    [
        ("floor = floor - 0.01", NEVER_LOWER),
        ("high_water_equity = high_water_equity - 1", NEVER_LOWER),
        ("starting_capital = starting_capital + 1", "set once"),
        ("floor = starting_capital * 0.89", NEVER_LOWER),
    ],
)
def test_the_trigger_refuses_even_the_table_owner(
    conn: Connection, world: World, assignment: str, message: str
) -> None:
    set_starting(conn, world)
    conn.execute(text("RESET ROLE"))
    set_local(conn, "app.account_id", world.account)
    sql = "UPDATE capital_floor_state SET " + assignment + " WHERE account_id = :a"  # noqa: S608 - fixed list
    with pytest.raises(DBAPIError, match=message), conn.begin_nested():
        conn.execute(text(sql), {"a": world.account})
    with pytest.raises(DBAPIError, match="never deleted"), conn.begin_nested():
        conn.execute(
            text("DELETE FROM capital_floor_state WHERE account_id = :a"), {"a": world.account}
        )


def test_the_floor_check_holds_on_insert(conn: Connection, world: World) -> None:
    conn.execute(text("RESET ROLE"))
    set_local(conn, "app.account_id", world.account)
    with pytest.raises(DBAPIError, match="check constraint"), conn.begin_nested():
        conn.execute(
            text(
                "INSERT INTO capital_floor_state (account_id, starting_capital, label, floor,"
                " high_water_equity, set_by) VALUES (:a, 1000, 'testnet', 899.99, 1000, :u)"
            ),
            {"a": world.account, "u": world.owner},
        )


def test_the_ratchet_raises_and_disabling_it_keeps_the_floor(
    conn: Connection, world: World
) -> None:
    set_starting(conn, world)
    assert observe(conn, world, "2000") == Decimal("900.00")  # off by default: high water only
    act_as(conn, "api_app", world.owner)
    assert scalar(conn, SET_RATCHET, u=world.owner, a=world.account, on=True, f="0.10") == "set"
    assert observe(conn, world, "1500") == Decimal("1800.00")  # from the 2000 high water
    assert observe(conn, world, "1000") == Decimal("1800.00")  # never down
    act_as(conn, "api_app", world.owner)
    assert scalar(conn, SET_RATCHET, u=world.owner, a=world.account, on=False, f=None) == "set"
    assert state(conn, world)[1:4] == (Decimal("1800.00"), Decimal("2000"), False)
    assert observe(conn, world, "5000") == Decimal("1800.00")  # off again: the floor stays


def test_the_ratchet_fraction_is_capped_at_ten_percent(conn: Connection, world: World) -> None:
    set_starting(conn, world)
    act_as(conn, "api_app", world.owner)
    for fraction in ("0.1000001", "0", "-0.01"):
        with pytest.raises(DBAPIError, match="check constraint"), conn.begin_nested():
            conn.execute(
                text(SET_RATCHET), {"u": world.owner, "a": world.account, "on": True, "f": fraction}
            )
    with pytest.raises(DBAPIError, match="check constraint"), conn.begin_nested():
        conn.execute(
            text(SET_RATCHET), {"u": world.owner, "a": world.account, "on": True, "f": None}
        )


def test_a_ratchet_without_c0_is_refused(conn: Connection, world: World) -> None:
    act_as(conn, "api_app", world.owner)
    result = scalar(conn, SET_RATCHET, u=world.owner, a=world.account, on=True, f="0.05")
    assert result == "no_starting_capital"


def test_observe_is_the_session_accounts_only(conn: Connection, world: World) -> None:
    set_starting(conn, world)
    act_as(conn, "risk_app", account_id=world.other)
    with pytest.raises(DBAPIError, match="session account only"), conn.begin_nested():
        conn.execute(text("SELECT capital_observe(:a, 1)"), {"a": world.account})
    act_as(conn, "risk_app", account_id=world.account)
    with pytest.raises(DBAPIError, match="non-negative"), conn.begin_nested():
        conn.execute(text("SELECT capital_observe(:a, -1)"), {"a": world.account})
    act_as(conn, "risk_app", account_id=world.other)
    assert scalar(conn, "SELECT capital_observe(:a, 1)", a=world.other) is None  # no C0


# Snapshots ----------------------------------------------------------------------------------------


def test_one_start_of_day_per_utc_day_and_the_day_must_match(
    conn: Connection, world: World
) -> None:
    act_as(conn, "risk_app", account_id=world.account)
    insert = (
        "INSERT INTO equity_snapshots (account_id, kind, equity, taken_at, trading_day, source)"
        " VALUES (:a, :k, 1, CAST(:t AS timestamptz), CAST(:d AS date), 'testnet')"
    )
    rows = [
        ("start_of_day", "2026-12-10T23:59:59.999999+00:00", "2026-12-10"),
        ("start_of_day", "2026-12-11T00:00:00+00:00", "2026-12-11"),
        ("periodic", "2026-12-11T00:00:00+00:00", "2026-12-11"),
    ]
    for kind, at, day in rows:
        conn.execute(text(insert), {"a": world.account, "k": kind, "t": at, "d": day})
    for kind, at, day, error in (
        ("start_of_day", "2026-12-11T12:00:00+00:00", "2026-12-11", "duplicate key"),
        ("periodic", "2026-12-11T01:00:00+03:00", "2026-12-11", "check constraint"),  # 22:00 UTC
        ("periodic", "2026-12-11T01:00:00+00:00", "2026-12-11", None),
    ):
        if error is None:
            conn.execute(text(insert), {"a": world.account, "k": kind, "t": at, "d": day})
            continue
        with pytest.raises(DBAPIError, match=error), conn.begin_nested():
            conn.execute(text(insert), {"a": world.account, "k": kind, "t": at, "d": day})
    with pytest.raises(DBAPIError, match="check constraint"), conn.begin_nested():
        conn.execute(
            text(
                "INSERT INTO equity_snapshots (account_id, kind, equity, taken_at, trading_day,"
                " source) VALUES (:a, 'periodic', -1, now(), (now() AT TIME ZONE 'UTC')::date,"
                " 'testnet')"
            ),
            {"a": world.account},
        )
