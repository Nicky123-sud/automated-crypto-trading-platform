"""Migration 0046: the one-time link for a lost authenticator (TD-70, #450).

Each test is rolled back, except the two-connection ones, which remove what they made.
"""

from __future__ import annotations

import secrets
import threading
import time

import pytest
from sqlalchemy import Connection, create_engine, text
from sqlalchemy.exc import DBAPIError

from .test_invitations import (  # noqa: F401 - `conn` and `world` are fixtures, re-exported
    DENIED,
    INSUFFICIENT_PRIVILEGE,
    URL,
    World,
    act_as,
    add_user,
    conn,
    hexhash,
    one,
    set_local,
    sqlstate,
    world,
)

GRANTED = (
    "platform_create_authenticator_reset(uuid, uuid, text)",
    "auth_authenticator_reset_user(text, text)",
    "auth_authenticator_reset_failed(text)",
    "auth_authenticator_reset_set_challenge(text, text, bytea)",
    "auth_authenticator_reset_take_challenge(text, text)",
    "auth_authenticator_reset_prepare(text, text, bytea, bytea, integer, bytea)",
    "auth_authenticator_reset_pending(text, text)",
    "auth_replace_authenticator(text, text, bigint)",
)
INTERNAL = (
    "login_link_too_soon(uuid, text)",
    "login_link_used(uuid, text)",
    "authenticator_key_proved(uuid, bytea)",
    "users_end_authenticator_reset()",
)
USER = "SELECT result, user_id::text FROM auth_authenticator_reset_user(:t, :e)"
PREPARE = "SELECT auth_authenticator_reset_prepare(:t, :e, 'sealed', :n, 1, :k)"
PENDING = "SELECT count(*) FROM auth_authenticator_reset_pending(:t, :e)"
REPLACE = "SELECT auth_replace_authenticator(:t, :e, 77)"
SET_CHALLENGE = "SELECT auth_authenticator_reset_set_challenge(:t, :e, :c)"
TAKE_CHALLENGE = "SELECT auth_authenticator_reset_take_challenge(:t, :e)"
REVOKE_KEY = (
    "UPDATE webauthn_credentials SET revoked_at = now(), revoked_reason = 'user'"
    " WHERE user_id = :u AND credential_id = :k"
)
NONCE = bytes(12)
KINDS = {"password": "password_resets", "authenticator": "authenticator_resets"}


def make(conn: Connection, actor: str, target: str, kind: str = "authenticator") -> tuple[str, str]:  # noqa: F811
    """(result, the token hash) of a new link of this kind, made as the API makes it."""
    token = hexhash()
    act_as(conn, "api_app", actor)
    result = one(
        conn,
        f"SELECT result FROM platform_create_{kind}_reset(:a, :u, :t)",  # noqa: S608
        a=actor,
        u=target,
        t=token,
    )
    conn.execute(text("RESET ROLE"))
    return str(result[0]), token


def links(conn: Connection, user_id: str) -> set[str]:  # noqa: F811
    """Which kinds of link are open for this user."""
    conn.execute(text("RESET ROLE"))
    set_local(conn, "app.scope", "platform")
    found = {
        kind
        for kind, table in KINDS.items()
        if one(conn, f"SELECT count(*) FROM {table} WHERE user_id = :u", u=user_id)  # noqa: S608
        != (0,)
    }
    set_local(conn, "app.scope", "")
    return found


def add_key(conn: Connection, user_id: str) -> bytes:  # noqa: F811
    key = secrets.token_bytes(32)
    conn.execute(text("RESET ROLE"))
    set_local(conn, "app.user_id", user_id)
    conn.execute(
        text(
            "INSERT INTO webauthn_credentials (credential_id, user_id, public_key, label,"
            " backup_eligible, backup_state) VALUES (:c, :u, 'pk', :l, false, false)"
        ),
        {"c": key, "u": user_id, "l": key.hex()[:8]},
    )
    return key


def owner_does(conn: Connection, sql: str, user_id: str, **params: object) -> None:  # noqa: F811
    """A statement of the table owner about this user's rows."""
    conn.execute(text("RESET ROLE"))
    set_local(conn, "app.user_id", user_id)
    set_local(conn, "app.scope", "platform")
    conn.execute(text(sql), {"u": user_id, **params})
    set_local(conn, "app.scope", "")


def add_totp(conn: Connection, user_id: str) -> None:  # noqa: F811
    owner_does(
        conn,
        "INSERT INTO totp_secrets (user_id, ciphertext, nonce, key_version, last_used_step)"
        " VALUES (:u, 'old', decode(repeat('00', 12), 'hex'), 1, 999)",
        user_id,
    )


@pytest.mark.parametrize("signature", (*GRANTED, *INTERNAL))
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
        assert allowed == (role == "api_app" and signature in GRANTED,), role


@pytest.mark.parametrize("role", ["api_app", "trading_app", "risk_app"])
@pytest.mark.parametrize("table", ["authenticator_resets", "login_link_uses"])
def test_no_service_can_touch_the_tables(conn: Connection, role: str, table: str) -> None:  # noqa: F811
    act_as(conn, role)
    for sql in (f"SELECT * FROM {table}", f"DELETE FROM {table}"):  # noqa: S608
        savepoint = conn.begin_nested()
        with pytest.raises(DBAPIError, match=DENIED):
            conn.execute(text(sql))
        savepoint.rollback()


def test_the_api_still_cannot_write_an_authenticator_itself(conn: Connection, world: World) -> None:  # noqa: F811
    add_totp(conn, world.alice)
    act_as(conn, "api_app", world.alice)
    for column, value in (("ciphertext", "'x'"), ("replaced_at", "now()")):
        savepoint = conn.begin_nested()
        with pytest.raises(DBAPIError, match=DENIED):
            conn.execute(text(f"UPDATE totp_secrets SET {column} = {value}"))  # noqa: S608
        savepoint.rollback()


def test_only_the_signed_in_platform_owner_makes_a_link(conn: Connection, world: World) -> None:  # noqa: F811
    for session, actor in ((world.admin, world.admin), (world.alice, world.owner), ("", "")):
        act_as(conn, "api_app", session)
        savepoint = conn.begin_nested()
        with pytest.raises(DBAPIError) as caught:
            conn.execute(
                text(
                    "SELECT platform_create_authenticator_reset("
                    "CAST(NULLIF(:a, '') AS uuid), :u, :t)"
                ),
                {"a": actor, "u": world.bob, "t": hexhash()},
            )
        assert sqlstate(caught.value) == INSUFFICIENT_PRIVILEGE
        savepoint.rollback()
    assert make(conn, world.owner, world.owner)[0] == "platform_owner"
    assert links(conn, world.owner) == set()


def test_a_link_works_for_one_hour_by_the_database_clock(conn: Connection, world: World) -> None:  # noqa: F811
    _, token = make(conn, world.owner, world.alice)
    set_local(conn, "app.scope", "platform")
    life = "SELECT expires_at - created_at = interval '1 hour' FROM authenticator_resets"
    assert one(conn, f"{life} WHERE user_id = :u", u=world.alice) == (True,)
    for left, result in (("1 second", "ok"), ("0 seconds", "expired")):
        owner_does(
            conn,
            "UPDATE authenticator_resets SET created_at = now() - interval '1 hour',"
            " expires_at = now() + CAST(:left AS interval) WHERE user_id = :u",
            world.alice,
            left=left,
        )
        act_as(conn, "api_app")
        assert one(conn, USER, t=token, e=world.alice_email_hash)[0] == result
    ready = one(conn, PREPARE, t=token, e=world.alice_email_hash, n=NONCE, k=None)
    assert ready == (False,)


def test_a_link_works_once_and_replaces_the_authenticator(conn: Connection, world: World) -> None:  # noqa: F811
    for user in (world.alice, world.bob):
        add_totp(conn, user)
    _, old = make(conn, world.owner, world.alice)
    _, new = make(conn, world.owner, world.alice)
    act_as(conn, "api_app")
    alice = {"e": world.alice_email_hash}
    assert one(conn, USER, t=old, **alice) == ("unknown", None)
    assert one(conn, USER, t=new, e=world.bob_email_hash) == ("email_mismatch", None)
    assert one(conn, USER, t=new, **alice) == ("ok", world.alice)
    assert one(conn, REPLACE, t=new, **alice) == (None,)  # nothing is prepared yet
    assert one(conn, PREPARE, t=new, n=NONCE, k=None, **alice) == (True,)
    assert one(conn, REPLACE, t=new, e=world.bob_email_hash) == (None,)
    assert one(conn, REPLACE, t=new, **alice) == (0,)
    assert one(conn, REPLACE, t=new, **alice) == (None,)
    assert links(conn, world.alice) == set()
    row = (
        "SELECT ciphertext, last_used_step, replaced_at = now() FROM totp_secrets WHERE user_id=:u"
    )
    for user, expected in ((world.alice, (b"sealed", 77, True)), (world.bob, (b"old", 999, None))):
        set_local(conn, "app.user_id", user)
        assert one(conn, row, u=user) == expected


def test_a_login_with_a_key_needs_that_key(conn: Connection, world: World) -> None:  # noqa: F811
    """The database refuses too, at each of the three steps, whatever the API claims."""
    foreign, own, revoked = (add_key(conn, u) for u in (world.bob, world.alice, world.alice))
    owner_does(conn, REVOKE_KEY, world.alice, k=revoked)
    _, token = make(conn, world.owner, world.alice)
    alice = {"t": token, "e": world.alice_email_hash}
    act_as(conn, "api_app")
    for key in (None, foreign, revoked, secrets.token_bytes(32)):
        assert one(conn, PREPARE, n=NONCE, k=key, **alice) == (False,)
    assert one(conn, PREPARE, n=NONCE, k=own, **alice) == (True,)
    assert one(conn, PENDING, **alice) == (1,)
    # The key is revoked and another one registered in between: it has to be proved again.
    add_key(conn, world.alice)
    owner_does(conn, REVOKE_KEY, world.alice, k=own)
    act_as(conn, "api_app")
    assert one(conn, PENDING, **alice) == (0,)
    assert one(conn, REPLACE, **alice) == (None,)


def test_a_key_registered_after_the_secret_was_shown_is_needed_too(
    conn: Connection,  # noqa: F811
    world: World,  # noqa: F811
) -> None:
    _, token = make(conn, world.owner, world.alice)
    alice = {"t": token, "e": world.alice_email_hash}
    act_as(conn, "api_app")
    assert one(conn, PREPARE, n=NONCE, k=None, **alice) == (True,)
    add_key(conn, world.alice)
    act_as(conn, "api_app")
    assert one(conn, REPLACE, **alice) == (None,)


def test_the_challenge_belongs_to_the_link_and_is_good_once(conn: Connection, world: World) -> None:  # noqa: F811
    _, token = make(conn, world.owner, world.alice)
    alice = {"t": token, "e": world.alice_email_hash}
    first, second = secrets.token_bytes(32), secrets.token_bytes(32)
    act_as(conn, "api_app")
    assert one(conn, TAKE_CHALLENGE, **alice) == (None,)
    assert one(conn, SET_CHALLENGE, c=first, t=token, e=world.bob_email_hash) == (False,)
    assert one(conn, SET_CHALLENGE, c=first, **alice) == (True,)
    assert one(conn, SET_CHALLENGE, c=second, **alice) == (True,)
    assert one(conn, TAKE_CHALLENGE, t=token, e=world.bob_email_hash) == (None,)
    assert one(conn, TAKE_CHALLENGE, **alice) == (second,)
    assert one(conn, TAKE_CHALLENGE, **alice) == (None,)
    assert one(conn, SET_CHALLENGE, c=first, **alice) == (True,)
    owner_does(
        conn,
        "UPDATE authenticator_resets SET challenge_expires_at = now() WHERE user_id = :u",
        world.alice,
    )
    act_as(conn, "api_app")
    assert one(conn, TAKE_CHALLENGE, **alice) == (None,)
    # It is in no table that another confirmation reads.
    conn.execute(text("RESET ROLE"))
    set_local(conn, "app.user_id", world.alice)
    assert one(
        conn, "SELECT count(*) FROM webauthn_challenges WHERE user_id=:u", u=world.alice
    ) == (0,)


def test_the_fifth_wrong_try_ends_the_link(conn: Connection, world: World) -> None:  # noqa: F811
    _, token = make(conn, world.owner, world.alice)
    act_as(conn, "api_app")
    failed = "SELECT auth_authenticator_reset_failed(:t)"
    assert [one(conn, failed, t=token)[0] for _ in range(6)] == [False] * 4 + [True, False]
    assert links(conn, world.alice) == set()


@pytest.mark.parametrize(("first", "second"), [tuple(KINDS), tuple(reversed(KINDS))])
def test_the_two_kinds_of_link_never_exist_together(
    conn: Connection,  # noqa: F811
    world: World,  # noqa: F811
    first: str,
    second: str,
) -> None:
    make(conn, world.owner, world.bob, first)
    assert make(conn, world.owner, world.alice, first)[0] == "ok"
    assert make(conn, world.owner, world.alice, second)[0] == "ok"
    assert links(conn, world.alice) == {second}
    assert links(conn, world.bob) == {first}  # somebody else's link stays


@pytest.mark.parametrize(("used", "other"), [tuple(KINDS), tuple(reversed(KINDS))])
def test_a_day_lies_between_using_one_link_and_making_the_other(
    conn: Connection,  # noqa: F811
    world: World,  # noqa: F811
    used: str,
    other: str,
) -> None:
    _, token = make(conn, world.owner, world.alice, used)
    alice = {"t": token, "e": world.alice_email_hash}
    act_as(conn, "api_app")
    if used == "password":
        assert one(conn, "SELECT auth_reset_password(:t, :e, 'new')", **alice) == (0,)
    else:
        assert one(conn, PREPARE, n=NONCE, k=None, **alice) == (True,)
        assert one(conn, REPLACE, **alice) == (0,)
    assert make(conn, world.owner, world.alice, other)[0] == "too_soon"
    assert make(conn, world.owner, world.bob, other)[0] == "ok"
    assert make(conn, world.owner, world.alice, used)[0] == "ok"  # the same kind again is fine
    for ago, result in (("23:59:59", "too_soon"), ("24:00:01", "ok")):
        owner_does(
            conn,
            f"UPDATE login_link_uses SET {used}_used_at = now() - CAST(:ago AS interval)"  # noqa: S608
            " WHERE user_id = :u",
            world.alice,
            ago=ago,
        )
        assert make(conn, world.owner, world.alice, other)[0] == result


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
    owner_does(
        conn,
        "INSERT INTO login_link_uses (user_id, authenticator_used_at) VALUES (:u, now())",
        world.bob,
    )
    make(conn, world.owner, world.bob)
    make(conn, world.owner, world.alice)
    conn.execute(text(change), {"u": world.bob})
    assert links(conn, world.bob) == set()
    assert links(conn, world.alice) == {"authenticator"}
    set_local(conn, "app.scope", "platform")
    kept = one(conn, "SELECT count(*) FROM login_link_uses WHERE user_id = :u", u=world.bob)
    assert kept == (0 if "erase" in change else 1,)
    set_local(conn, "app.scope", "")
    if "password_hash" not in change:
        refused = make(conn, world.owner, world.bob)[0]
        assert refused == ("erased" if "erase" in change else "disabled")


@pytest.mark.parametrize("rival", ["a second use", "a password link"])
def test_two_calls_at_once_take_turns(rival: str) -> None:
    """While a link is being used, the same link or a new password link has to wait, and then
    finds that it came too late."""
    assert URL is not None
    engine = create_engine(URL)
    with engine.begin() as setup:
        owner, _ = add_user(setup, "owner")
        alice, alice_hash = add_user(setup)
        _, token = make(setup, owner, alice)
        details = {"t": token, "e": alice_hash}
        assert one(setup, PREPARE, n=NONCE, k=None, **details) == (True,)
    outcome: list[object] = []

    def second() -> None:
        with engine.begin() as other:
            if rival == "a second use":
                act_as(other, "api_app")
                outcome.append(one(other, REPLACE, **details)[0])
            else:
                outcome.append(make(other, owner, alice, "password")[0])

    worker = threading.Thread(target=second)
    try:
        with engine.begin() as first:
            act_as(first, "api_app")
            assert one(first, REPLACE, **details) == (0,)
            worker.start()
            waiting = (
                "SELECT count(*) FROM pg_stat_activity WHERE wait_event_type = 'Lock'"
                " AND (query LIKE '%auth_replace_authenticator%'"
                " OR query LIKE '%platform_create_password_reset%') AND pid <> pg_backend_pid()"
            )
            with engine.connect().execution_options(isolation_level="AUTOCOMMIT") as watch:
                for _ in range(100):
                    if one(watch, waiting)[0]:
                        break
                    time.sleep(0.05)
                else:
                    pytest.fail("the second call did not wait for the first")
        worker.join(timeout=10)
        assert outcome == [None if rival == "a second use" else "too_soon"]
        with engine.begin() as after:
            assert links(after, alice) == set()
    finally:
        with engine.begin() as clean:
            for table in ("password_resets", "authenticator_resets", "login_link_uses"):
                owner_does(clean, f"DELETE FROM {table} WHERE user_id = :u", alice)  # noqa: S608
            owner_does(clean, "DELETE FROM totp_secrets WHERE user_id = :u", alice)
            clean.execute(text("DELETE FROM users WHERE id IN (:x, :y)"), {"x": alice, "y": owner})
        engine.dispose()
