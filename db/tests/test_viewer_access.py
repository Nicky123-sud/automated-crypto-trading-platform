"""TD-68 (#448, migration 0043): the account owner's own list of who they gave access to."""

from __future__ import annotations

import uuid

import pytest
from sqlalchemy import Connection, text
from sqlalchemy.exc import DBAPIError

from .test_invitations import (  # noqa: F401 - conn and world are fixtures
    INSUFFICIENT_PRIVILEGE,
    World,
    act_as,
    add_user,
    conn,
    one,
    set_local,
    sqlstate,
    world,
)

NOBODY = "f" * 64
GRANT = (
    "SELECT result, viewer_id FROM account_viewer_grant(:u, :a, :h,"
    " decode('01', 'hex'), decode(repeat('00', 12), 'hex'))"
)
END = "SELECT result, viewer_id FROM account_viewer_end(:u, :a, CAST(:e AS uuid), :h)"
LIST = "SELECT id, email_ct IS NOT NULL, earlier FROM account_viewers(:u, :a)"
FUNCTIONS = (
    "account_viewer_grant(uuid, uuid, text, bytea, bytea)",
    "account_viewer_end(uuid, uuid, uuid, text)",
    "account_viewers(uuid, uuid)",
)


def owner(conn: Connection, world: World) -> None:  # noqa: F811
    act_as(conn, "api_app", world.alice, world.account_a)


def grant(conn: Connection, world: World, address: str) -> tuple[object, ...]:  # noqa: F811
    owner(conn, world)
    return one(conn, GRANT, u=world.alice, a=world.account_a, h=address)


def end(
    conn: Connection,  # noqa: F811
    world: World,  # noqa: F811
    entry: object = None,
    address: str | None = None,
) -> tuple[object, ...]:
    owner(conn, world)
    return one(conn, END, u=world.alice, a=world.account_a, e=entry, h=address)


def listed(conn: Connection, world: World) -> list[tuple[object, ...]]:  # noqa: F811
    owner(conn, world)
    rows = conn.execute(text(LIST), {"u": world.alice, "a": world.account_a})
    return [tuple(row) for row in rows]


def may_look(conn: Connection, world: World, viewer: str) -> bool:  # noqa: F811
    conn.execute(text("RESET ROLE"))
    sql = "SELECT count(*) FROM account_memberships WHERE account_id = :a AND user_id = :u"
    return one(conn, sql, a=world.account_a, u=viewer) == (1,)


def older_membership(conn: Connection, world: World) -> str:  # noqa: F811
    """What 0043 leaves for a membership from before it."""
    conn.execute(text("RESET ROLE"))
    conn.execute(
        text(
            "INSERT INTO account_memberships (account_id, user_id, role) VALUES (:a, :u, 'viewer')"
        ),
        {"a": world.account_a, "u": world.bob},
    )
    sql = (
        "INSERT INTO viewer_access (account_id, email_hash, viewer_id, earlier)"
        " VALUES (:a, :h, :u, true) RETURNING id"
    )
    return str(one(conn, sql, a=world.account_a, h=world.bob_email_hash, u=world.bob)[0])


def test_an_address_without_a_login_is_listed_like_any_other(
    conn: Connection,  # noqa: F811
    world: World,  # noqa: F811
) -> None:
    assert grant(conn, world, world.bob_email_hash) == ("ok", uuid.UUID(world.bob))
    assert grant(conn, world, NOBODY) == ("not_found", None)
    rows = listed(conn, world)
    assert [row[1:] for row in rows] == [(True, False), (True, False)]
    # Twice the same: still one line each, and the same lines.
    assert grant(conn, world, world.bob_email_hash)[0] == "unchanged"
    assert grant(conn, world, NOBODY)[0] == "not_found"
    assert {row[0] for row in listed(conn, world)} == {row[0] for row in rows}


def test_ones_own_address_is_not_listed(conn: Connection, world: World) -> None:  # noqa: F811
    assert grant(conn, world, world.alice_email_hash)[0] == "self"
    assert listed(conn, world) == []


@pytest.mark.parametrize("by", ["entry", "address"])
def test_ending_a_line_really_ends_the_membership(
    conn: Connection,  # noqa: F811
    world: World,  # noqa: F811
    by: str,
) -> None:
    grant(conn, world, world.bob_email_hash)
    assert may_look(conn, world, world.bob)
    entry = listed(conn, world)[0][0]
    how = {"entry": entry} if by == "entry" else {"address": world.bob_email_hash}
    assert end(conn, world, **how) == ("ok", uuid.UUID(world.bob))
    assert not may_look(conn, world, world.bob)
    assert listed(conn, world) == []
    assert end(conn, world, **how) == ("unchanged", None)


def test_ending_a_line_without_a_login_removes_it(
    conn: Connection,  # noqa: F811
    world: World,  # noqa: F811
) -> None:
    grant(conn, world, NOBODY)
    assert end(conn, world, entry=listed(conn, world)[0][0]) == ("unchanged", None)
    assert listed(conn, world) == []


def test_access_of_a_disabled_login_can_be_ended(
    conn: Connection,  # noqa: F811
    world: World,  # noqa: F811
) -> None:
    grant(conn, world, world.bob_email_hash)
    conn.execute(text("RESET ROLE"))
    conn.execute(text("UPDATE users SET disabled_at = now() WHERE id = :u"), {"u": world.bob})
    grant(conn, world, world.bob_email_hash)  # given again while disabled: the login stays known
    assert end(conn, world, address=world.bob_email_hash)[0] == "ok"
    assert not may_look(conn, world, world.bob)  # so nothing comes back if it is enabled again


def test_a_new_grant_never_changes_a_line_from_before(
    conn: Connection,  # noqa: F811
    world: World,  # noqa: F811
) -> None:
    entry = older_membership(conn, world)
    before = listed(conn, world)
    assert before == [(uuid.UUID(entry), False, True)]
    grant(conn, world, NOBODY)
    grant(conn, world, world.bob_email_hash)  # the very person behind it
    rows = listed(conn, world)
    assert len(rows) == 3 and before[0] in rows
    assert end(conn, world, entry=entry)[0] == "ok"
    assert not may_look(conn, world, world.bob)
    assert len(listed(conn, world)) == 1  # nothing says "may look" that may not


def test_erasure_removes_the_address_and_keeps_the_line(
    conn: Connection,  # noqa: F811
    world: World,  # noqa: F811
) -> None:
    grant(conn, world, NOBODY)
    grant(conn, world, world.bob_email_hash)
    act_as(conn, "api_app", world.owner)
    set_local(conn, "app.scope", "platform")
    erased = "SELECT result FROM platform_erase_user(:o, :u, gen_random_uuid())"
    assert one(conn, erased, o=world.owner, u=world.bob) == ("ok",)
    set_local(conn, "app.scope", "")
    assert {row[1] for row in listed(conn, world)} == {False, True}
    conn.execute(text("RESET ROLE"))
    left = "SELECT count(*) FROM viewer_access WHERE email_hash = :h"
    assert one(conn, left, h=world.bob_email_hash) == (0,)
    entry = next(row[0] for row in listed(conn, world) if not row[1])
    assert end(conn, world, entry=entry)[0] == "ok"


def test_erasure_reaches_an_address_that_got_a_login_later(
    conn: Connection,  # noqa: F811
    world: World,  # noqa: F811
) -> None:
    grant(conn, world, NOBODY)
    conn.execute(text("RESET ROLE"))
    late, late_hash = add_user(conn)
    conn.execute(
        text("UPDATE viewer_access SET email_hash = :h WHERE email_hash = :n"),
        {"h": late_hash, "n": NOBODY},
    )
    act_as(conn, "api_app", world.owner)
    set_local(conn, "app.scope", "platform")
    conn.execute(
        text("SELECT platform_erase_user(:o, :u, gen_random_uuid())"),
        {"o": world.owner, "u": late},
    )
    set_local(conn, "app.scope", "")
    assert [row[1] for row in listed(conn, world)] == [False]


# Other accounts, viewers and direct access -------------------------------------------------------


@pytest.mark.parametrize("sql", [GRANT, END, LIST], ids=["grant", "end", "list"])
@pytest.mark.parametrize("case", ["other_account", "no_member", "viewer", "someone_else"])
def test_only_the_account_owner_in_their_own_account(
    conn: Connection,  # noqa: F811
    world: World,  # noqa: F811
    sql: str,
    case: str,
) -> None:
    grant(conn, world, world.bob_email_hash)  # so bob is a viewer of account A
    as_user, in_account, actor, account = {
        "other_account": (world.alice, world.account_a, world.alice, world.account_b),
        "no_member": (world.alice, world.account_b, world.alice, world.account_b),
        "viewer": (world.bob, world.account_a, world.bob, world.account_a),
        "someone_else": (world.bob, world.account_a, world.alice, world.account_a),
    }[case]
    act_as(conn, "api_app", as_user, in_account)
    params = {"u": actor, "a": account, "h": world.bob_email_hash, "e": None}
    with pytest.raises(DBAPIError) as refused, conn.begin_nested():
        conn.execute(text(sql), {k: v for k, v in params.items() if f":{k}" in sql})
    assert sqlstate(refused.value) == INSUFFICIENT_PRIVILEGE
    assert may_look(conn, world, world.bob)


def test_a_line_of_another_account_cannot_be_ended(
    conn: Connection,  # noqa: F811
    world: World,  # noqa: F811
) -> None:
    conn.execute(text("RESET ROLE"))
    sql = "INSERT INTO viewer_access (account_id, email_hash) VALUES (:a, :h) RETURNING id"
    other = one(conn, sql, a=world.account_b, h=NOBODY)[0]
    assert end(conn, world, entry=other) == ("unchanged", None)
    assert end(conn, world, address=NOBODY) == ("unchanged", None)
    conn.execute(text("RESET ROLE"))
    assert one(conn, "SELECT count(*) FROM viewer_access WHERE id = :i", i=other) == (1,)


@pytest.mark.parametrize("signature", FUNCTIONS)
def test_only_the_api_may_call_them(conn: Connection, signature: str) -> None:  # noqa: F811
    sql = "SELECT has_function_privilege(:r, :s, 'EXECUTE')"
    for role, expected in (("api_app", True), ("trading_app", False), ("public", False)):
        assert one(conn, sql, r=role, s=signature) == (expected,), role
    owner_check = "viewer_access_require_owner(uuid, uuid)"
    assert one(conn, sql, r="api_app", s=owner_check) == (False,)


@pytest.mark.parametrize(
    "statement",
    [
        "SELECT * FROM viewer_access",
        "INSERT INTO viewer_access (account_id) VALUES (gen_random_uuid())",
        "UPDATE viewer_access SET earlier = false",
        "DELETE FROM viewer_access",
    ],
)
def test_the_api_has_no_right_on_the_table(conn: Connection, statement: str) -> None:  # noqa: F811
    act_as(conn, "api_app")
    with pytest.raises(DBAPIError, match="permission denied"), conn.begin_nested():
        conn.execute(text(statement))
