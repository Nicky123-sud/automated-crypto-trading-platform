"""Migration 0013 (S4-07a): the persistent halt through narrow functions.

Each test runs in a transaction that is rolled back, as the owner role ``DATABASE_URL`` names,
switching to ``risk_app``, ``api_app``, ``trading_app`` or PUBLIC with ``SET LOCAL ROLE``.
"""

from __future__ import annotations

import os
import uuid
from collections.abc import Iterator
from dataclasses import dataclass

import pytest
from sqlalchemy import Connection, create_engine, text
from sqlalchemy.exc import DBAPIError

from .test_invitations import INSUFFICIENT_PRIVILEGE, add_account, add_user

URL = os.environ.get("DATABASE_URL")
if not URL:
    if os.environ.get("REQUIRE_DB") == "1":
        raise RuntimeError("REQUIRE_DB=1 but DATABASE_URL is not set")
    pytest.skip("DATABASE_URL not set; database tests run in CI", allow_module_level=True)

DENIED = "permission denied"
REPORT = "Reconciled by hand against the exchange; cause understood."
SIGNATURES = {
    "risk_app": ("risk_halt_set(uuid, text, text)",),
    "api_app": (
        "account_emergency_stop(uuid, uuid, text)",
        "platform_emergency_stop(uuid, text)",
        "platform_clear_halt(uuid, uuid, text, text)",
        "platform_halts(uuid)",  # TD-64, read only
        "platform_accounts(uuid)",  # S2-24, read only
    ),
}
INTERNAL = "halt_apply(uuid, text, text, text, uuid)"


@dataclass(frozen=True)
class World:
    owner: str
    admin: str
    alice: str  # account owner of account_a
    carol: str  # account owner of account_b
    account_a: str
    account_b: str


def set_local(conn: Connection, name: str, value: str) -> None:
    conn.execute(text("SELECT set_config(:k, :v, true)"), {"k": name, "v": value})


def act_as(
    conn: Connection, role: str, user_id: str = "", account_id: str = "", scope: str = ""
) -> None:
    conn.execute(text("RESET ROLE"))
    set_local(conn, "app.user_id", user_id)
    set_local(conn, "app.account_id", account_id)
    set_local(conn, "app.scope", scope)
    conn.execute(text(f'SET LOCAL ROLE "{role}"'))


def one(conn: Connection, sql: str, **params: object) -> tuple[object, ...]:
    return tuple(conn.execute(text(sql), params).one())


def sqlstate(error: DBAPIError) -> str | None:
    return getattr(error.orig, "sqlstate", None)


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
    owner, _ = add_user(conn, "owner")
    admin, _ = add_user(conn, "admin")
    alice, _ = add_user(conn)
    carol, _ = add_user(conn)
    return World(owner, admin, alice, carol, add_account(conn, alice), add_account(conn, carol))


def halt_row(conn: Connection, account: str | None) -> tuple[object, ...]:
    """(halted, level, set_by) read as the table owner with the row's own scope set."""
    conn.execute(text("RESET ROLE"))
    set_local(conn, "app.account_id", account or "")
    set_local(conn, "app.scope", "" if account else "platform")
    return one(
        conn,
        "SELECT halted, level, set_by FROM halt_state WHERE account_id IS NOT DISTINCT FROM :a",
        a=account,
    )


def unhalt(conn: Connection, account: str | None) -> None:
    """Start a test from a cleared halt (the table owner may clear)."""
    conn.execute(text("RESET ROLE"))
    set_local(conn, "app.account_id", account or "")
    set_local(conn, "app.scope", "" if account else "platform")
    conn.execute(
        text(
            "UPDATE halt_state SET halted = FALSE, level = NULL, reason = NULL"
            " WHERE account_id IS NOT DISTINCT FROM :a"
        ),
        {"a": account},
    )


def count(conn: Connection, table: str, account: str | None, where: str = "TRUE") -> int:
    conn.execute(text("RESET ROLE"))
    set_local(conn, "app.account_id", account or "")
    set_local(conn, "app.scope", "" if account else "platform")
    sql = f"SELECT count(*) FROM {table} WHERE account_id IS NOT DISTINCT FROM :a AND {where}"  # noqa: S608
    return int(conn.execute(text(sql), {"a": account}).scalar_one())


def audit_row(conn: Connection, account: str, action: str) -> tuple[object, ...]:
    """(actor_user_id, details) of the one audit row for the account and action."""
    conn.execute(text("RESET ROLE"))
    set_local(conn, "app.account_id", account)
    return one(
        conn,
        "SELECT actor_user_id, details::text FROM audit_log WHERE account_id = :a AND action = :x",
        a=account,
        x=action,
    )


def risk_set(conn: Connection, account: str, level: str, session_account: str | None = None) -> str:
    act_as(conn, "risk_app", account_id=session_account or account)
    return str(one(conn, "SELECT risk_halt_set(:a, :l, 'daily loss limit')", a=account, l=level)[0])


# Grants -----------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("role", "signature"),
    [(role, sig) for role, sigs in SIGNATURES.items() for sig in sigs],
)
def test_each_function_is_executable_by_its_role_only(
    conn: Connection,
    role: str,
    signature: str,
) -> None:
    for grantee in ("risk_app", "api_app", "trading_app", "public"):
        (allowed,) = one(
            conn, "SELECT has_function_privilege(:r, :s, 'EXECUTE')", r=grantee, s=signature
        )
        assert allowed is (grantee == role), grantee


def test_the_internal_function_is_never_granted(conn: Connection) -> None:
    for grantee in ("risk_app", "api_app", "trading_app", "public"):
        (allowed,) = one(
            conn, "SELECT has_function_privilege(:r, :s, 'EXECUTE')", r=grantee, s=INTERNAL
        )
        assert allowed is False, grantee


@pytest.mark.parametrize(
    "signature", [s for sigs in SIGNATURES.values() for s in sigs] + [INTERNAL]
)
def test_functions_are_security_definer_with_a_fixed_search_path(
    conn: Connection,
    signature: str,
) -> None:
    definer, config = one(
        conn,
        "SELECT prosecdef, proconfig FROM pg_proc WHERE oid = CAST(:s AS regprocedure)",
        s=signature,
    )
    assert definer is True
    # Newer functions name pg_temp last, so that a temporary object can never come first.
    newer = signature in {"platform_halts(uuid)", "platform_accounts(uuid)"}
    path = "pg_catalog, public" + (", pg_temp" if newer else "")
    assert config == [f"search_path={path}"]


# The risk service -------------------------------------------------------------------------------


def test_risk_service_raises_l1_then_l2_and_never_lowers(conn: Connection, world: World) -> None:
    unhalt(conn, world.account_a)
    assert risk_set(conn, world.account_a, "L1") == "set"
    assert halt_row(conn, world.account_a)[:2] == (True, "L1")
    assert risk_set(conn, world.account_a, "L2") == "set"
    assert halt_row(conn, world.account_a)[:2] == (True, "L2")
    assert risk_set(conn, world.account_a, "L1") == "unchanged"
    assert halt_row(conn, world.account_a)[:2] == (True, "L2")


def test_a_repeated_halt_writes_no_new_rows(conn: Connection, world: World) -> None:
    unhalt(conn, world.account_a)
    assert risk_set(conn, world.account_a, "L2") == "set"
    events = count(conn, "risk_events", world.account_a, "event_type = 'halt_set'")
    audits = count(conn, "audit_log", world.account_a, "action = 'halt.set'")
    assert (events, audits) == (1, 1)
    assert risk_set(conn, world.account_a, "L2") == "unchanged"
    assert count(conn, "risk_events", world.account_a, "event_type = 'halt_set'") == events
    assert count(conn, "audit_log", world.account_a, "action = 'halt.set'") == audits


def test_the_risk_service_cannot_set_l3_or_halt_another_account(
    conn: Connection,
    world: World,
) -> None:
    unhalt(conn, world.account_a)
    unhalt(conn, world.account_b)
    act_as(conn, "risk_app", account_id=world.account_a)
    with pytest.raises(DBAPIError, match="L1 or L2 only") as refused, conn.begin_nested():
        conn.execute(text("SELECT risk_halt_set(:a, 'L3', 'x')"), {"a": world.account_a})
    assert sqlstate(refused.value) == "42501"
    with pytest.raises(DBAPIError, match="session account only") as other, conn.begin_nested():
        risk_set(conn, world.account_b, "L2", session_account=world.account_a)
    assert sqlstate(other.value) == "42501"
    assert halt_row(conn, world.account_b)[0] is False


@pytest.mark.parametrize(
    "statement",
    [
        "UPDATE halt_state SET halted = TRUE, level = 'L2' WHERE account_id = :a",
        "UPDATE halt_state SET level = 'L1' WHERE account_id = :a",  # lowering a set halt
        "UPDATE halt_state SET halted = FALSE WHERE account_id = :a",
        "UPDATE halt_state SET reason = 'x' WHERE account_id = :a",
    ],
)
def test_r1_the_risk_service_cannot_update_the_halt_directly(
    conn: Connection, world: World, statement: str
) -> None:
    """R1: 0013 revokes 0011's column UPDATE; the only path is risk_halt_set."""
    act_as(conn, "risk_app", account_id=world.account_a)
    with pytest.raises(DBAPIError, match=DENIED), conn.begin_nested():
        conn.execute(text(statement), {"a": world.account_a})
    (allowed,) = one(conn, "SELECT has_table_privilege('risk_app', 'halt_state', 'UPDATE')")
    assert allowed is False
    (columns,) = one(
        conn,
        "SELECT count(*) FROM information_schema.column_privileges"
        " WHERE grantee = 'risk_app' AND table_name = 'halt_state' AND privilege_type = 'UPDATE'",
    )
    assert columns == 0


def test_r1_the_risk_service_still_raises_a_halt_through_its_function(
    conn: Connection, world: World
) -> None:
    unhalt(conn, world.account_a)
    assert risk_set(conn, world.account_a, "L2") == "set"
    assert halt_row(conn, world.account_a) == (True, "L2", "risk service")
    act_as(conn, "risk_app", account_id=world.account_a)  # and it can still read the halt
    assert one(conn, "SELECT halted FROM halt_state WHERE account_id = :a", a=world.account_a) == (
        True,
    )


def test_the_risk_service_needs_a_reason(conn: Connection, world: World) -> None:
    unhalt(conn, world.account_a)
    act_as(conn, "risk_app", account_id=world.account_a)
    for reason in ("", "   ", "x" * 501):
        with pytest.raises(DBAPIError, match="reason"), conn.begin_nested():
            conn.execute(
                text("SELECT risk_halt_set(:a, 'L2', :r)"), {"a": world.account_a, "r": reason}
            )


def test_the_risk_service_cannot_call_the_other_functions(
    conn: Connection,
    world: World,
) -> None:
    act_as(conn, "risk_app", account_id=world.account_a)
    for sql in (
        "SELECT platform_clear_halt(:o, :a, :r, NULL)",
        "SELECT platform_emergency_stop(:o, 'x')",
        "SELECT account_emergency_stop(:o, :a, 'x')",
        "SELECT halt_apply(:a, 'L3', 'x', 'x', NULL)",
    ):
        with pytest.raises(DBAPIError, match=DENIED), conn.begin_nested():
            conn.execute(text(sql), {"o": world.owner, "a": world.account_a, "r": REPORT})


# Emergency stops --------------------------------------------------------------------------------


def test_account_owner_stops_their_account_only(conn: Connection, world: World) -> None:
    unhalt(conn, world.account_a)
    unhalt(conn, world.account_b)
    act_as(conn, "api_app", world.alice, world.account_a)
    assert one(
        conn,
        "SELECT account_emergency_stop(:u, :a, 'suspicious activity')",
        u=world.alice,
        a=world.account_a,
    ) == ("set",)
    assert halt_row(conn, world.account_a) == (True, "L2", "account owner")
    assert halt_row(conn, world.account_b)[0] is False  # account A's stop does not halt B
    assert halt_row(conn, None)[2] != "account owner"
    actor, details = audit_row(conn, world.account_a, "halt.set")
    assert actor == uuid.UUID(world.alice)
    assert '"level": "L2"' in str(details)


@pytest.mark.parametrize("who", ["carol", "admin", "owner"])
def test_only_the_accounts_own_owner_may_stop_the_account(
    conn: Connection,
    world: World,
    who: str,
) -> None:
    """Another account's owner, a platform admin and even the platform owner are not an owner of
    account A, and the session account must be the target."""
    unhalt(conn, world.account_a)
    actor = getattr(world, who)
    act_as(conn, "api_app", actor, world.account_a)
    with pytest.raises(DBAPIError, match="account owner only") as refused, conn.begin_nested():
        conn.execute(
            text("SELECT account_emergency_stop(:u, :a, 'x')"), {"u": actor, "a": world.account_a}
        )
    assert sqlstate(refused.value) == "42501"
    assert halt_row(conn, world.account_a)[0] is False


def test_account_stop_refuses_a_target_other_than_the_session_account(
    conn: Connection,
    world: World,
) -> None:
    unhalt(conn, world.account_b)
    act_as(conn, "api_app", world.alice, world.account_a)
    with pytest.raises(DBAPIError, match="session user and account"), conn.begin_nested():
        conn.execute(
            text("SELECT account_emergency_stop(:u, :a, 'x')"),
            {"u": world.alice, "a": world.account_b},
        )
    assert halt_row(conn, world.account_b)[0] is False


def test_account_stop_refuses_a_disabled_owner(conn: Connection, world: World) -> None:
    conn.execute(text("RESET ROLE"))
    conn.execute(text("UPDATE users SET disabled_at = now() WHERE id = :u"), {"u": world.alice})
    unhalt(conn, world.account_a)
    act_as(conn, "api_app", world.alice, world.account_a)
    with pytest.raises(DBAPIError, match="account owner only"), conn.begin_nested():
        conn.execute(
            text("SELECT account_emergency_stop(:u, :a, 'x')"),
            {"u": world.alice, "a": world.account_a},
        )


def test_only_the_platform_owner_stops_the_platform(conn: Connection, world: World) -> None:
    unhalt(conn, None)
    for actor in (world.alice, world.admin):
        act_as(conn, "api_app", actor, scope="platform")
        with pytest.raises(DBAPIError, match="platform owner only"), conn.begin_nested():
            conn.execute(text("SELECT platform_emergency_stop(:u, 'x')"), {"u": actor})
    assert halt_row(conn, None)[0] is False
    act_as(conn, "api_app", world.owner, scope="platform")
    assert one(conn, "SELECT platform_emergency_stop(:u, 'incident')", u=world.owner) == ("set",)
    assert halt_row(conn, None) == (True, "L2", "platform owner")
    assert one(conn, "SELECT platform_emergency_stop(:u, 'again')", u=world.owner) == ("unchanged",)


# Clearing ---------------------------------------------------------------------------------------


def clear(
    conn: Connection, world: World, actor: str, account: str | None, report: str = REPORT
) -> tuple[object, ...]:
    act_as(conn, "api_app", actor, scope="platform")
    return one(
        conn,
        "SELECT platform_clear_halt(:u, :a, :r, 'not available')",
        u=actor,
        a=account,
        r=report,
    )


def test_the_platform_owner_clears_an_account_halt_with_a_report(
    conn: Connection,
    world: World,
) -> None:
    assert halt_row(conn, world.account_a)[0] is True  # a new account starts halted
    assert clear(conn, world, world.owner, world.account_a) == ("cleared",)
    assert halt_row(conn, world.account_a)[:2] == (False, None)
    assert halt_row(conn, world.account_b)[0] is True  # another account stays halted
    actor, details = audit_row(conn, world.account_a, "halt.clear")
    assert actor == uuid.UUID(world.owner)
    assert REPORT in str(details)
    assert "not available" in str(details)
    assert count(conn, "risk_events", world.account_a, "event_type = 'halt_cleared'") == 1
    assert clear(conn, world, world.owner, world.account_a) == ("not_halted",)


def test_the_platform_owner_clears_the_platform_halt(conn: Connection, world: World) -> None:
    assert halt_row(conn, None)[0] is True
    assert clear(conn, world, world.owner, None) == ("cleared",)
    assert halt_row(conn, None)[0] is False


@pytest.mark.parametrize("who", ["alice", "carol", "admin"])
def test_nobody_but_the_platform_owner_clears(conn: Connection, world: World, who: str) -> None:
    with pytest.raises(DBAPIError, match="platform owner only") as refused, conn.begin_nested():
        clear(conn, world, getattr(world, who), world.account_a)
    assert sqlstate(refused.value) == "42501"
    assert halt_row(conn, world.account_a)[0] is True


@pytest.mark.parametrize("report", ["", "too short", " " * 40, "x" * 4001])
def test_a_clear_needs_an_incident_report(conn: Connection, world: World, report: str) -> None:
    with pytest.raises(DBAPIError, match="incident report") as refused, conn.begin_nested():
        clear(conn, world, world.owner, world.account_a, report)
    assert sqlstate(refused.value) == "22023"
    assert halt_row(conn, world.account_a)[0] is True


@pytest.mark.parametrize("role", ["trading_app", "risk_app", "api_app"])
def test_no_application_role_can_clear_directly(conn: Connection, world: World, role: str) -> None:
    """The 0002 guard: only the role that owns halt_state clears. A grant added by mistake would
    still not let the role clear (the guard fires on current_user)."""
    conn.execute(text("RESET ROLE"))
    conn.execute(text(f'GRANT UPDATE (halted) ON halt_state TO "{role}"'))  # rolled back
    act_as(conn, role, account_id=world.account_a, scope="platform")
    with (
        pytest.raises(DBAPIError, match="only the owner role may clear the halt"),
        conn.begin_nested(),
    ):
        conn.execute(
            text("UPDATE halt_state SET halted = FALSE WHERE account_id = :a"),
            {"a": world.account_a},
        )


def test_the_functions_do_not_leak_session_settings(conn: Connection, world: World) -> None:
    unhalt(conn, world.account_a)
    act_as(conn, "risk_app", account_id=world.account_a)
    conn.execute(text("SELECT risk_halt_set(:a, 'L2', 'x')"), {"a": world.account_a})
    assert one(conn, "SELECT current_setting('app.account_id'), current_setting('app.scope')") == (
        world.account_a,
        "",
    )
    unhalt(conn, None)
    act_as(conn, "api_app", world.owner, scope="platform")
    conn.execute(text("SELECT platform_emergency_stop(:u, 'x')"), {"u": world.owner})
    assert one(conn, "SELECT current_setting('app.account_id'), current_setting('app.scope')") == (
        "",
        "platform",
    )


# The platform owner's read of every halt (TD-64) --------------------------------------------------


def every_halt(conn: Connection, actor: str) -> dict[str | None, tuple[object, ...]]:
    rows = conn.execute(
        text("SELECT account_id, scope, halted, level, reason FROM platform_halts(:a)"),
        {"a": actor},
    )
    return {None if row[0] is None else str(row[0]): tuple(row[1:]) for row in rows}


def test_the_platform_owner_reads_every_halt(conn: Connection, world: World) -> None:
    for scope in (None, world.account_a, world.account_b):
        unhalt(conn, scope)
    assert risk_set(conn, world.account_b, "L1") == "set"
    act_as(conn, "api_app", world.owner)
    halts = every_halt(conn, world.owner)
    assert halts[None] == ("platform", False, None, None)
    assert halts[world.account_a] == ("account", False, None, None)
    assert halts[world.account_b] == ("account", True, "L1", "daily loss limit")
    (accounts,) = one(conn, "SELECT count(*) FROM accounts")
    assert len(halts) == int(str(accounts)) + 1  # no account is left out


def test_a_missing_halt_row_reads_as_unknown_and_is_never_left_out(
    conn: Connection, world: World
) -> None:
    for scope in (None, world.account_a):
        conn.execute(text("RESET ROLE"))
        set_local(conn, "app.account_id", scope or "")
        set_local(conn, "app.scope", "" if scope else "platform")
        conn.execute(
            text("DELETE FROM halt_state WHERE account_id IS NOT DISTINCT FROM :a"), {"a": scope}
        )
    act_as(conn, "api_app", world.owner)
    halts = every_halt(conn, world.owner)
    assert halts[None][1] is None
    assert halts[world.account_a][1] is None


def test_nobody_else_reads_every_halt(conn: Connection, world: World) -> None:
    for session, actor in (
        (world.admin, world.admin),
        (world.alice, world.alice),
        (world.alice, world.owner),  # naming the owner does not help
        ("", world.owner),
    ):
        act_as(conn, "api_app", session, world.account_a, "platform")
        with pytest.raises(DBAPIError) as refused, conn.begin_nested():
            every_halt(conn, actor)
        assert sqlstate(refused.value) == INSUFFICIENT_PRIVILEGE


def test_the_read_leaves_the_session_and_the_policies_as_they_were(
    conn: Connection, world: World
) -> None:
    act_as(conn, "api_app", world.owner, world.account_a, "platform")
    every_halt(conn, world.owner)
    assert one(conn, "SELECT current_setting('app.account_id'), current_setting('app.scope')") == (
        world.account_a,
        "platform",
    )
    act_as(conn, "api_app", world.owner)
    every_halt(conn, world.owner)
    assert one(conn, "SELECT count(*) FROM halt_state") == (0,)  # RLS still hides every row
    assert one(
        conn,
        "SELECT relrowsecurity, relforcerowsecurity FROM pg_class WHERE relname = 'halt_state'",
    ) == (True, True)


# The platform owner's read of every account (S2-24) -----------------------------------------------

EVERY_ACCOUNT = "SELECT account_id, status, owner_id, halted, level FROM platform_accounts(:a)"


def every_account(conn: Connection, actor: str) -> dict[str, tuple[object, ...]]:
    rows = conn.execute(text(EVERY_ACCOUNT), {"a": actor})
    return {str(row[0]): (row[1], str(row[2]), row[3], row[4]) for row in rows}


def test_the_platform_owner_reads_every_account(conn: Connection, world: World) -> None:
    unhalt(conn, world.account_a)
    assert risk_set(conn, world.account_a, "L1") == "set"
    act_as(conn, "api_app", world.owner, scope="platform")
    off = one(
        conn,
        "SELECT platform_set_account_status(:o, :a, 'disabled')",
        o=world.owner,
        a=world.account_b,
    )
    assert off == ("ok",)
    accounts = every_account(conn, world.owner)
    assert accounts[world.account_a] == ("active", world.alice, True, "L1")
    assert accounts[world.account_b] == ("disabled", world.carol, True, "L2")
    (total,) = one(conn, "SELECT count(*) FROM accounts")
    assert len(accounts) == int(str(total))
    # The read leaves the scope as it was: no account's rows are open afterwards.
    assert one(conn, "SELECT current_setting('app.account_id', true)") == ("",)


def test_an_account_without_a_halt_row_is_listed_as_unknown(conn: Connection, world: World) -> None:
    conn.execute(text("RESET ROLE"))
    set_local(conn, "app.account_id", world.account_a)
    conn.execute(text("DELETE FROM halt_state WHERE account_id = :a"), {"a": world.account_a})
    act_as(conn, "api_app", world.owner)
    assert every_account(conn, world.owner)[world.account_a][2:] == (None, None)


def test_nobody_else_reads_every_account(conn: Connection, world: World) -> None:
    for actor in (world.admin, world.alice):
        act_as(conn, "api_app", actor)
        with pytest.raises(DBAPIError) as refused, conn.begin_nested():
            every_account(conn, actor)
        assert sqlstate(refused.value) == "42501"
    act_as(conn, "api_app", world.alice)  # naming the owner does not help
    with pytest.raises(DBAPIError) as other, conn.begin_nested():
        every_account(conn, world.owner)
    assert sqlstate(other.value) == "42501"
