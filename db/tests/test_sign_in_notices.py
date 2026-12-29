"""Migration 0049: a person's own sign-in notices (TD-31 Part C, #254, A82)."""

from __future__ import annotations

import json

import pytest
from sqlalchemy import Connection, text

from .test_invitations import (  # noqa: F401 - `conn` and `world` are fixtures, re-exported
    DENIED,
    URL,
    World,
    act_as,
    conn,
    one,
    world,
)
from .test_users_lookup import raises

pytestmark = pytest.mark.skipif(URL is None, reason="DATABASE_URL not set")

GRANTED = ("auth_own_notices()", "auth_own_notices_seen(timestamptz)")
PLAIN = {
    "auth.password.changed": "password_changed",
    "auth.password.reset": "password_reset",
    "auth.webauthn.registered": "key_added",
    "auth.webauthn.revoked": "key_removed",
    "auth.webauthn.recovery_reset": "keys_reset",
    "auth.webauthn.sign_count_regression": "key_copied",
}
REFUSED = ("auth.totp.failure", "auth.password.change_failed", "auth.password.reset_refused")


def event(conn: Connection, user: str, action: str, days_ago: float = 0, **details: object) -> str:  # noqa: F811
    """One audit row, as the owner role, at a time of its own; returns that time."""
    conn.execute(text("RESET ROLE"))
    conn.execute(text("SELECT set_config('app.scope', 'platform', true)"))
    row = one(
        conn,
        "INSERT INTO audit_log (actor, action, actor_user_id, details, occurred_at) VALUES"
        " ('api', :a, :u, CAST(:d AS jsonb), clock_timestamp() - make_interval(secs => :s))"
        " RETURNING occurred_at::text",
        a=action,
        u=user,
        d=json.dumps(details),
        s=days_ago * 86_400,
    )
    conn.execute(text("SELECT set_config('app.scope', '', true)"))
    return str(row[0])


def notices(conn: Connection, user: str) -> list[tuple[str, bool]]:  # noqa: F811
    act_as(conn, "api_app", user)
    rows = conn.execute(text("SELECT kind, seen FROM auth_own_notices()")).all()
    return [(str(kind), bool(seen)) for kind, seen in rows]


def seen(conn: Connection, user: str, newest: str) -> bool:  # noqa: F811
    act_as(conn, "api_app", user)
    sql = "SELECT auth_own_notices_seen(CAST(:n AS timestamptz))"
    return bool(one(conn, sql, n=newest)[0])


@pytest.mark.parametrize("signature", [*GRANTED, "sign_in_notices()"])
def test_the_functions_are_fixed_and_only_two_are_for_the_api(
    conn: Connection,  # noqa: F811
    signature: str,
) -> None:
    definer, config, api, public = one(
        conn,
        "SELECT prosecdef, proconfig, has_function_privilege('api_app', oid, 'EXECUTE'),"
        " has_function_privilege('risk_app', oid, 'EXECUTE')"
        " FROM pg_proc WHERE oid = CAST(:s AS regprocedure)",
        s=signature,
    )
    assert definer is True
    assert config == ["search_path=pg_catalog, public"]
    assert (api, public) == (signature in GRANTED, False)


@pytest.mark.parametrize(
    "statement",
    [
        "SELECT * FROM sign_in_notices_seen",
        "INSERT INTO sign_in_notices_seen (user_id, chain_seq) VALUES (:u, 1)",
        "UPDATE sign_in_notices_seen SET chain_seq = 0",
        "DELETE FROM sign_in_notices_seen",
        "SELECT * FROM sign_in_notices()",
    ],
)
def test_the_api_reaches_neither_the_table_nor_the_inner_function(
    conn: Connection,  # noqa: F811
    world: World,  # noqa: F811
    statement: str,
) -> None:
    act_as(conn, "api_app", world.alice)
    raises(conn, DENIED, statement, u=world.alice)


def test_every_kind_is_named_and_everything_else_left_out(conn: Connection, world: World) -> None:  # noqa: F811
    for action in PLAIN:
        event(conn, world.alice, action, days_ago=1)
    for action in REFUSED:
        event(conn, world.alice, action, stage="totp")  # an ordinary wrong code
        event(conn, world.alice, action, code_reused=True)
    for action in ("auth.login.success", "auth.login.failure", "auth.password.leaked_refused"):
        event(conn, world.alice, action, code_reused=True)
    expected = [("code_reused", False)] * 3 + [(k, False) for k in reversed(PLAIN.values())]
    assert notices(conn, world.alice) == expected


def test_nobody_sees_the_notices_of_another_person(conn: Connection, world: World) -> None:  # noqa: F811
    """Not a member of the same account, not the platform owner, not a request without a user."""
    conn.execute(
        text(
            "INSERT INTO account_memberships (account_id, user_id, role) VALUES (:a, :u, 'viewer')"
        ),
        {"a": world.account_a, "u": world.bob},
    )
    newest = event(conn, world.alice, "auth.password.changed")
    for other in (world.bob, world.owner, world.admin, ""):
        assert notices(conn, other) == []
        assert seen(conn, other, newest) is False
    assert notices(conn, world.alice) == [("password_changed", False)]


def test_an_erased_or_disabled_person_has_none(conn: Connection, world: World) -> None:  # noqa: F811
    disable = "UPDATE users SET disabled_at = now() WHERE id = :u"
    erase = (
        "UPDATE users SET erased_at = now(), disabled_at = now(), email_hash = NULL,"
        " email_ct = NULL, email_nonce = NULL WHERE id = :u"
    )
    for user, change in ((world.alice, disable), (world.bob, erase)):
        event(conn, user, "auth.password.changed")
        assert len(notices(conn, user)) == 1
        conn.execute(text("RESET ROLE"))
        conn.execute(
            text(change),
            {"u": user},
        )
        assert notices(conn, user) == []


def test_the_list_ends_after_ninety_days_and_fifty_notices(conn: Connection, world: World) -> None:  # noqa: F811
    event(conn, world.alice, "auth.password.reset", days_ago=91)
    event(conn, world.alice, "auth.webauthn.registered", days_ago=89)
    assert notices(conn, world.alice) == [("key_added", False)]
    for _ in range(51):
        event(conn, world.alice, "auth.password.changed")
    assert notices(conn, world.alice) == [("password_changed", False)] * 50


def test_many_used_codes_do_not_push_the_others_out(conn: Connection, world: World) -> None:  # noqa: F811
    event(conn, world.alice, "auth.password.changed")
    for _ in range(60):
        event(conn, world.alice, "auth.totp.failure", code_reused=True)
    assert notices(conn, world.alice) == [("code_reused", False)] * 10 + [
        ("password_changed", False)
    ]


def test_seen_moves_forward_only_and_removes_nothing(conn: Connection, world: World) -> None:  # noqa: F811
    first = event(conn, world.alice, "auth.webauthn.registered")
    second = event(conn, world.alice, "auth.password.changed")
    assert seen(conn, world.alice, second) is True
    assert notices(conn, world.alice) == [("password_changed", True), ("key_added", True)]
    assert seen(conn, world.alice, first) is True  # an older page: nothing goes back
    assert notices(conn, world.alice) == [("password_changed", True), ("key_added", True)]
    # Written while the person looked, with an earlier time: it is later in the chain.
    event(conn, world.alice, "auth.webauthn.revoked", days_ago=2)
    assert seen(conn, world.alice, second) is True
    assert notices(conn, world.alice)[0] == ("key_removed", False)
    assert seen(conn, world.alice, "2020-01-01T00:00:00Z") is False


def test_reading_leaves_the_requests_own_scope_as_it_was(conn: Connection, world: World) -> None:  # noqa: F811
    event(conn, world.alice, "auth.password.changed")
    notices(conn, world.alice)
    assert one(conn, "SELECT coalesce(current_setting('app.scope', true), '')") == ("",)
    assert one(conn, "SELECT count(*) FROM audit_log") == (0,)  # still no platform rows
