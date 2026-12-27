"""Migration 0032: the one-time password-reset link (TD-54). Each test is rolled back."""

from __future__ import annotations

import pytest
from sqlalchemy import Connection, text
from sqlalchemy.exc import DBAPIError

from .test_invitations import (  # noqa: F401 - `conn` and `world` are fixtures, re-exported
    DENIED,
    INSUFFICIENT_PRIVILEGE,
    World,
    act_as,
    conn,
    hexhash,
    one,
    set_local,
    sqlstate,
    world,
)

FUNCTIONS = (
    "platform_create_password_reset(uuid, uuid, text)",
    "auth_password_reset_user(text, text)",
    "auth_password_reset_failed(text)",
    "auth_reset_password(text, text, text)",
)
TRIGGER = "users_end_password_reset()"
USER = "SELECT result, user_id::text FROM auth_password_reset_user(:t, :e)"
RESET = "SELECT auth_reset_password(:t, :e, 'new-hash')"


def make(conn: Connection, actor: str, target: str, token: str) -> str:  # noqa: F811
    act_as(conn, "api_app", actor)
    row = one(
        conn,
        "SELECT result, expires_at - now() = interval '24 hours'"
        " FROM platform_create_password_reset(:a, :u, :t)",
        a=actor,
        u=target,
        t=token,
    )
    assert row[1] is (True if row[0] == "ok" else None)
    conn.execute(text("RESET ROLE"))
    return str(row[0])


def links(conn: Connection, user_id: str) -> int:  # noqa: F811
    conn.execute(text("RESET ROLE"))
    set_local(conn, "app.scope", "platform")
    count = one(conn, "SELECT count(*) FROM password_resets WHERE user_id = :u", u=user_id)[0]
    set_local(conn, "app.scope", "")
    return int(str(count))


@pytest.mark.parametrize("signature", (*FUNCTIONS, TRIGGER))
def test_functions_are_definer_with_a_fixed_path_and_only_for_the_api(
    conn: Connection,  # noqa: F811
    signature: str,
) -> None:
    assert one(
        conn,
        "SELECT prosecdef, proconfig FROM pg_proc WHERE oid = CAST(:s AS regprocedure)",
        s=signature,
    ) == (True, ["search_path=pg_catalog, public"])
    for role in ("api_app", "trading_app", "risk_app", "public"):
        allowed = one(conn, "SELECT has_function_privilege(:r, :s, 'EXECUTE')", r=role, s=signature)
        assert allowed == (role == "api_app" and signature != TRIGGER,), role


@pytest.mark.parametrize("role", ["api_app", "trading_app", "risk_app"])
def test_no_service_can_touch_the_table(conn: Connection, role: str) -> None:  # noqa: F811
    act_as(conn, role)
    for sql in ("SELECT * FROM password_resets", "DELETE FROM password_resets"):
        savepoint = conn.begin_nested()
        with pytest.raises(DBAPIError, match=DENIED):
            conn.execute(text(sql))
        savepoint.rollback()


def test_only_the_signed_in_platform_owner_makes_a_link(conn: Connection, world: World) -> None:  # noqa: F811
    for session, actor in ((world.admin, world.admin), (world.alice, world.owner), ("", "")):
        act_as(conn, "api_app", session)
        savepoint = conn.begin_nested()
        with pytest.raises(DBAPIError) as caught:
            conn.execute(
                text("SELECT platform_create_password_reset(CAST(NULLIF(:a, '') AS uuid), :u, :t)"),
                {"a": actor, "u": world.bob, "t": hexhash()},
            )
        assert sqlstate(caught.value) == INSUFFICIENT_PRIVILEGE
        savepoint.rollback()
    assert make(conn, world.owner, world.owner, hexhash()) == "platform_owner"
    assert links(conn, world.owner) == 0


def test_a_link_works_once_and_a_newer_one_replaces_it(conn: Connection, world: World) -> None:  # noqa: F811
    old, new = hexhash(), hexhash()
    assert make(conn, world.owner, world.alice, old) == "ok"
    assert make(conn, world.owner, world.alice, new) == "ok"
    act_as(conn, "api_app")
    assert one(conn, USER, t=old, e=world.alice_email_hash) == ("unknown", None)
    assert one(conn, USER, t=new, e=world.bob_email_hash) == ("email_mismatch", None)
    assert one(conn, USER, t=new, e=world.alice_email_hash) == ("ok", world.alice)
    assert one(conn, RESET, t=new, e=world.bob_email_hash) == (None,)
    assert one(conn, RESET, t=new, e=world.alice_email_hash) == (0,)
    assert one(conn, RESET, t=new, e=world.alice_email_hash) == (None,)
    conn.execute(text("RESET ROLE"))
    hashes = "SELECT password_hash FROM users WHERE id = :u"
    assert one(conn, hashes, u=world.alice) == ("new-hash",)
    assert one(conn, hashes, u=world.bob) == ("not-a-real-hash",)


def test_the_fifth_wrong_code_ends_the_link(conn: Connection, world: World) -> None:  # noqa: F811
    token = hexhash()
    make(conn, world.owner, world.alice, token)
    act_as(conn, "api_app")
    failed = "SELECT auth_password_reset_failed(:t)"
    assert [one(conn, failed, t=token)[0] for _ in range(6)] == [False] * 4 + [True, False]
    assert links(conn, world.alice) == 0


@pytest.mark.parametrize(
    "change",
    [
        "UPDATE users SET password_hash = 'other' WHERE id = :u",
        "UPDATE users SET disabled_at = now() WHERE id = :u",
        "SELECT erase_user_data(:u)",
    ],
)
def test_the_link_ends_when_the_login_changes_by_any_path(
    conn: Connection,  # noqa: F811
    world: World,  # noqa: F811
    change: str,
) -> None:
    make(conn, world.owner, world.bob, hexhash())
    make(conn, world.owner, world.alice, hexhash())
    conn.execute(text(change), {"u": world.bob})
    assert links(conn, world.bob) == 0
    assert links(conn, world.alice) == 1
    if "password_hash" not in change:
        refused = make(conn, world.owner, world.bob, hexhash())
        assert refused == ("erased" if "erase" in change else "disabled")
