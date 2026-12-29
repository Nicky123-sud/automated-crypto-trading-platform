"""Migration 0008: invitations and user administration through narrow functions (S2-13a).

Each test runs in a transaction that is rolled back, as the owner role ``DATABASE_URL`` names,
switching to ``api_app``, ``trading_app`` or PUBLIC with ``SET LOCAL ROLE``. The race test commits
on two connections and removes what it created.
"""

from __future__ import annotations

import hashlib
import os
import secrets
import threading
import uuid
from collections.abc import Iterator
from dataclasses import dataclass

import pytest
from sqlalchemy import Connection, create_engine, text
from sqlalchemy.exc import DBAPIError

URL = os.environ.get("DATABASE_URL")
if not URL:
    if os.environ.get("REQUIRE_DB") == "1":
        raise RuntimeError("REQUIRE_DB=1 but DATABASE_URL is not set")
    pytest.skip("DATABASE_URL not set; database tests run in CI", allow_module_level=True)

DENIED = "permission denied"
INSUFFICIENT_PRIVILEGE = "42501"
GRANTED = (
    "platform_create_invitation(uuid, text, text, text)",
    "accept_invitation(text, text, bytea, bytea, text, uuid, uuid, bytea, bytea, integer, bytea,"
    " bytea, integer, bytea, bytea)",
    "platform_set_user_disabled(uuid, uuid, boolean)",
    "platform_set_account_status(uuid, uuid, text)",
    "platform_users(uuid)",
    "record_admin_event(uuid, uuid, text, jsonb)",
    "platform_invitations(uuid)",  # S2-25
    "platform_withdraw_invitation(uuid, uuid)",
)
NEWER = GRANTED[-2:]  # these name pg_temp last, so that a temporary object can never come first
# TD-68 (0043): called by account_viewer_grant only, so no access is given without a record of it.
SET_VIEWER = "account_set_viewer(uuid, uuid, text, boolean)"
FUNCTIONS = (*GRANTED, SET_VIEWER, "app_require_platform_owner(uuid)")


def hexhash() -> str:
    return secrets.token_hex(32)


@dataclass(frozen=True)
class World:
    owner: str  # platform owner
    admin: str  # platform admin (not owner)
    alice: str  # account owner of account_a
    alice_email_hash: str
    bob: str  # plain user, no account
    bob_email_hash: str
    account_a: str
    account_b: str  # owned by someone else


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


def add_user(conn: Connection, role: str = "none") -> tuple[str, str]:
    email = f"{uuid.uuid4().hex}@example.invalid"
    user_id = conn.execute(
        text(
            "INSERT INTO users (email_hash, email_ct, email_nonce, password_hash, platform_role)"
            " VALUES (encode(sha256(convert_to(:e, 'UTF8')), 'hex'), decode('01', 'hex'),"
            " decode(repeat('00', 12), 'hex'), 'not-a-real-hash', :r) RETURNING id"
        ),
        {"e": email, "r": role},
    ).scalar_one()
    return str(user_id), hashlib.sha256(email.encode()).hexdigest()  # the blind index (TD-07)


def add_account(conn: Connection, owner: str) -> str:
    account = str(
        conn.execute(
            text("INSERT INTO accounts (display_name) VALUES (:n) RETURNING id"),
            {"n": f"acct-{uuid.uuid4().hex[:8]}"},
        ).scalar_one()
    )
    set_local(conn, "app.account_id", account)
    conn.execute(
        text(
            "INSERT INTO account_memberships (account_id, user_id, role)"
            " VALUES (:a, :u, 'account_owner')"
        ),
        {"a": account, "u": owner},
    )
    set_local(conn, "app.account_id", "")
    return account


@pytest.fixture
def world(conn: Connection) -> World:
    owner, _ = add_user(conn, "owner")
    admin, _ = add_user(conn, "admin")
    alice, alice_email_hash = add_user(conn)
    bob, bob_email_hash = add_user(conn)
    carol, _ = add_user(conn)
    return World(
        owner=owner,
        admin=admin,
        alice=alice,
        alice_email_hash=alice_email_hash,
        bob=bob,
        bob_email_hash=bob_email_hash,
        account_a=add_account(conn, alice),
        account_b=add_account(conn, carol),
    )


def act_as(conn: Connection, role: str, user_id: str = "", account_id: str = "") -> None:
    conn.execute(text("RESET ROLE"))
    set_local(conn, "app.user_id", user_id)
    set_local(conn, "app.account_id", account_id)
    conn.execute(text(f'SET LOCAL ROLE "{role}"'))


def one(conn: Connection, sql: str, **params: object) -> tuple[object, ...]:
    return tuple(conn.execute(text(sql), params).one())


def sqlstate(error: DBAPIError) -> str | None:
    return getattr(error.orig, "sqlstate", None)


def invite(conn: Connection, world: World, email_hash: str, token_hash: str) -> str:
    act_as(conn, "api_app", world.owner)
    row = one(
        conn,
        "SELECT invitation_id FROM platform_create_invitation(:o, :e, :t, 'New account')",
        o=world.owner,
        e=email_hash,
        t=token_hash,
    )
    conn.execute(text("RESET ROLE"))
    return str(row[0])


# TD-07 (0009): placeholder sealed values (the database stores them, the API seals them).
NONCE = "decode(repeat('00', 12), 'hex')"
ACCEPT = (
    "SELECT result, user_id, account_id FROM accept_invitation(:t, :eh,"
    " decode('01', 'hex'), decode(repeat('00', 12), 'hex'), 'not-a-real-hash', :u, :a,"
    " decode('00', 'hex'), decode('00', 'hex'), 1,"
    " decode('02', 'hex'), decode(repeat('00', 12), 'hex'), 1,"
    " decode('03', 'hex'), decode(repeat('00', 12), 'hex'))"
)


def accept(conn: Connection, token_hash: str, email_hash: str) -> tuple[object, ...]:
    act_as(conn, "api_app")
    return one(conn, ACCEPT, t=token_hash, eh=email_hash, u=uuid.uuid4(), a=uuid.uuid4())


# Grants and function properties ------------------------------------------------------------------


@pytest.mark.parametrize("signature", FUNCTIONS)
def test_functions_are_security_definer_with_a_fixed_search_path(
    conn: Connection, signature: str
) -> None:
    definer, config = one(
        conn,
        "SELECT prosecdef, proconfig FROM pg_proc WHERE oid = CAST(:s AS regprocedure)",
        s=signature,
    )
    assert definer is True
    path = "pg_catalog, public" + (", pg_temp" if signature in NEWER else "")
    assert config == [f"search_path={path}"]


@pytest.mark.parametrize("signature", GRANTED)
def test_only_api_app_may_execute(conn: Connection, signature: str) -> None:
    for role, expected in (("api_app", True), ("trading_app", False), ("public", False)):
        allowed = one(conn, "SELECT has_function_privilege(:r, :s, 'EXECUTE')", r=role, s=signature)
        assert allowed == (expected,), role


def test_the_owner_check_is_not_callable_by_the_api(conn: Connection) -> None:
    allowed = one(
        conn,
        "SELECT has_function_privilege('api_app', 'app_require_platform_owner(uuid)', 'EXECUTE')",
    )
    assert allowed == (False,)


@pytest.mark.parametrize(
    "statement",
    [
        "SELECT * FROM invitations",
        "INSERT INTO invitations (email_hash, token_hash, invited_by, account_role, expires_at)"
        " VALUES ('x', 'y', gen_random_uuid(), 'viewer', now())",
        "UPDATE invitations SET used_at = now()",
        "INSERT INTO users (email_hash, password_hash) VALUES (repeat('a', 64), 'h')",
        "UPDATE users SET disabled_at = now()",
        "UPDATE accounts SET status = 'disabled'",
        "DELETE FROM account_memberships",
    ],
)
def test_api_app_has_no_direct_access_to_these_tables(conn: Connection, statement: str) -> None:
    act_as(conn, "api_app")
    with pytest.raises(DBAPIError, match=DENIED):
        conn.execute(text(statement))


# Invitations -------------------------------------------------------------------------------------


def test_only_the_platform_owner_may_invite(conn: Connection, world: World) -> None:
    for user in (world.admin, world.alice):
        act_as(conn, "api_app", user)
        with pytest.raises(DBAPIError) as refused, conn.begin_nested():
            conn.execute(
                text("SELECT * FROM platform_create_invitation(:u, :e, :t, 'x')"),
                {"u": user, "e": hexhash(), "t": hexhash()},
            )
        assert sqlstate(refused.value) == INSUFFICIENT_PRIVILEGE


def test_the_actor_must_be_the_session_user(conn: Connection, world: World) -> None:
    act_as(conn, "api_app", world.alice)  # session user alice, claiming to be the owner
    with pytest.raises(DBAPIError) as refused:
        conn.execute(
            text("SELECT * FROM platform_create_invitation(:u, :e, :t, 'x')"),
            {"u": world.owner, "e": hexhash(), "t": hexhash()},
        )
    assert sqlstate(refused.value) == INSUFFICIENT_PRIVILEGE


def test_an_invitation_expires_after_72_hours_and_is_for_an_account_owner(
    conn: Connection, world: World
) -> None:
    invitation = invite(conn, world, hexhash(), hexhash())
    hours, role, name = one(
        conn,
        "SELECT extract(epoch FROM expires_at - created_at) / 3600, account_role,"
        " account_display_name FROM invitations WHERE id = :i",
        i=invitation,
    )
    assert float(str(hours)) == 72.0
    assert (role, name) == ("account_owner", "New account")


def test_malformed_hashes_are_refused(conn: Connection, world: World) -> None:
    act_as(conn, "api_app", world.owner)
    with pytest.raises(DBAPIError, match="64 lower-case hex"):
        conn.execute(
            text("SELECT * FROM platform_create_invitation(:u, 'not-hex', :t, 'x')"),
            {"u": world.owner, "t": hexhash()},
        )


def test_acceptance_creates_the_user_account_membership_and_halt(
    conn: Connection, world: World
) -> None:
    email_hash, token_hash = hexhash(), hexhash()
    invitation = invite(conn, world, email_hash, token_hash)
    result, user_id, account_id = accept(conn, token_hash, email_hash)
    conn.execute(text("RESET ROLE"))
    assert result == "ok"
    set_local(conn, "app.account_id", str(account_id))
    assert one(
        conn,
        "SELECT m.role, m.granted_by, a.display_name, a.status FROM account_memberships m"
        " JOIN accounts a ON a.id = m.account_id WHERE m.account_id = :a AND m.user_id = :u",
        a=account_id,
        u=user_id,
    ) == ("account_owner", uuid.UUID(world.owner), None, "active")  # TD-07: the name is sealed
    assert one(
        conn,
        "SELECT display_name_key_user, account_display_name IS NULL FROM accounts, invitations"
        " WHERE accounts.id = :a AND invitations.id = :i",
        a=account_id,
        i=invitation,
    ) == (user_id, True)  # sealed under the new owner's key; the pending name is cleared
    assert one(conn, "SELECT halted FROM halt_state WHERE account_id = :a", a=account_id) == (True,)
    assert one(conn, "SELECT count(*) FROM totp_secrets WHERE user_id = :u", u=user_id) == (1,)
    assert one(
        conn,
        "SELECT used_at IS NOT NULL, used_by, account_id FROM invitations WHERE id = :i",
        i=invitation,
    ) == (True, user_id, account_id)


@pytest.mark.parametrize("case", ["used", "expired", "unknown", "email_mismatch"])
def test_a_refused_acceptance_creates_nothing(conn: Connection, world: World, case: str) -> None:
    email_hash, token_hash = hexhash(), hexhash()
    invite(conn, world, email_hash, token_hash)
    if case == "used":
        assert accept(conn, token_hash, email_hash)[0] == "ok"
    if case == "expired":
        conn.execute(text("RESET ROLE"))
        conn.execute(
            text(
                "UPDATE invitations SET expires_at = now() - interval '1 second'"
                " WHERE token_hash = :t"
            ),
            {"t": token_hash},
        )
    conn.execute(text("RESET ROLE"))
    users_before = one(conn, "SELECT count(*) FROM users")
    accounts_before = one(conn, "SELECT count(*) FROM accounts")
    token = hexhash() if case == "unknown" else token_hash
    email = hexhash() if case == "email_mismatch" else email_hash
    assert accept(conn, token, email)[0] == case
    conn.execute(text("RESET ROLE"))
    assert one(conn, "SELECT count(*) FROM users") == users_before
    assert one(conn, "SELECT count(*) FROM accounts") == accounts_before


def test_an_email_already_in_use_is_refused(conn: Connection, world: World) -> None:
    token_hash = hexhash()
    invite(conn, world, world.bob_email_hash, token_hash)  # an invitation for bob's email
    assert accept(conn, token_hash, world.bob_email_hash)[0] == "email_taken"


def test_two_concurrent_acceptances_of_one_token_give_exactly_one_user() -> None:
    """Committed on two connections: the second waits for the first's row lock, then sees it
    used."""
    assert URL is not None
    engine = create_engine(URL)
    email_hash, token_hash = hexhash(), hexhash()
    with engine.begin() as setup:
        owner, _ = add_user(setup, "owner")
        set_local(setup, "app.user_id", owner)
        setup.execute(
            text("SELECT * FROM platform_create_invitation(:o, :e, :t, 'Race')"),
            {"o": owner, "e": email_hash, "t": token_hash},
        )
    results: list[str] = []
    created: list[object] = []
    first = engine.connect()
    second = engine.connect()
    try:
        tx1 = first.begin()
        r1 = accept(first, token_hash, email_hash)  # holds the row lock until commit
        results.append(str(r1[0]))
        created.append(r1[1])

        def contender() -> None:
            with second.begin():
                r2 = accept(second, token_hash, email_hash)
                results.append(str(r2[0]))
                created.append(r2[1])

        thread = threading.Thread(target=contender)
        thread.start()
        thread.join(timeout=1)
        assert thread.is_alive(), "the second acceptance should wait for the first's lock"
        tx1.commit()
        thread.join(timeout=10)
        assert not thread.is_alive()
    finally:
        first.close()
        second.close()
    try:
        assert sorted(results) == ["ok", "used"]
        assert sum(1 for c in created if c is not None) == 1
    finally:
        _cleanup_race(token_hash, owner)
        engine.dispose()


# Open invitations and withdrawal (S2-25) ----------------------------------------------------------

WITHDRAW = "SELECT platform_withdraw_invitation(:o, :i)"


def withdraw(conn: Connection, owner: str, invitation: str) -> object:
    act_as(conn, "api_app", owner)
    result = one(conn, WITHDRAW, o=owner, i=invitation)[0]
    conn.execute(text("RESET ROLE"))
    return result


def open_invitations(conn: Connection, owner: str) -> set[str]:
    act_as(conn, "api_app", owner)
    rows = conn.execute(text("SELECT id FROM platform_invitations(:o)"), {"o": owner})
    found = {str(row[0]) for row in rows}
    conn.execute(text("RESET ROLE"))
    return found


def test_a_withdrawn_invitation_is_unknown_and_keeps_nothing(
    conn: Connection, world: World
) -> None:
    email_hash, token_hash = hexhash(), hexhash()
    invitation = invite(conn, world, email_hash, token_hash)
    assert invitation in open_invitations(conn, world.owner)
    assert withdraw(conn, world.owner, invitation) == "ok"
    assert invitation not in open_invitations(conn, world.owner)
    assert accept(conn, token_hash, email_hash) == ("unknown", None, None)
    conn.execute(text("RESET ROLE"))
    set_local(conn, "app.scope", "platform")
    row = one(
        conn,
        "SELECT withdrawn_at IS NOT NULL, account_display_name, email_hash, token_hash = :t"
        " FROM invitations WHERE id = :i",
        t=token_hash,
        i=invitation,
    )
    assert row == (True, None, None, False)
    assert withdraw(conn, world.owner, invitation) == "unchanged"


def test_a_used_an_expired_and_an_unknown_invitation_are_not_withdrawn(
    conn: Connection, world: World
) -> None:
    email_hash, token_hash = hexhash(), hexhash()
    used = invite(conn, world, email_hash, token_hash)
    assert accept(conn, token_hash, email_hash)[0] == "ok"
    assert withdraw(conn, world.owner, used) == "used"
    expired = invite(conn, world, hexhash(), hexhash())
    set_local(conn, "app.scope", "platform")
    conn.execute(
        text("UPDATE invitations SET expires_at = now() WHERE id = :i"),
        {"i": expired},
    )
    assert withdraw(conn, world.owner, expired) == "unchanged"
    assert withdraw(conn, world.owner, str(uuid.uuid4())) == "not_found"
    assert not {used, expired} & open_invitations(conn, world.owner)


def test_only_the_platform_owner_lists_or_withdraws(conn: Connection, world: World) -> None:
    invitation = invite(conn, world, hexhash(), hexhash())
    # Each as themself, and Alice also naming the owner.
    for session, actor in (
        (world.admin, world.admin),
        (world.alice, world.alice),
        (world.alice, world.owner),
    ):
        for statement in ("SELECT * FROM platform_invitations(:o)", WITHDRAW):
            act_as(conn, "api_app", session)
            with pytest.raises(DBAPIError) as refused, conn.begin_nested():
                conn.execute(text(statement), {"o": actor, "i": invitation})
            assert sqlstate(refused.value) == INSUFFICIENT_PRIVILEGE
    assert invitation in open_invitations(conn, world.owner)


@pytest.mark.parametrize("winner", ["withdrawal", "acceptance"])
def test_a_withdrawal_and_an_acceptance_at_once_have_one_winner(winner: str) -> None:
    """Committed on two connections: the second waits for the first's row lock, then sees it."""
    assert URL is not None
    engine = create_engine(URL)
    email_hash, token_hash = hexhash(), hexhash()
    with engine.begin() as setup:
        owner, _ = add_user(setup, "owner")
        set_local(setup, "app.user_id", owner)
        row = one(
            setup,
            "SELECT invitation_id FROM platform_create_invitation(:o, :e, :t, 'Race')",
            o=owner,
            e=email_hash,
            t=token_hash,
        )
        invitation = str(row[0])
    results: dict[str, object] = {}

    def run(which: str, conn: Connection) -> None:
        if which == "withdrawal":
            results[which] = withdraw(conn, owner, invitation)
        else:
            results[which] = accept(conn, token_hash, email_hash)[0]

    loser = "acceptance" if winner == "withdrawal" else "withdrawal"
    try:
        with engine.connect() as first, engine.connect() as second:
            tx1 = first.begin()
            tx2 = second.begin()
            second.execute(text("SELECT now()"))  # the loser's transaction is not the later one
            run(winner, first)
            thread = threading.Thread(target=run, args=(loser, second))
            thread.start()
            thread.join(timeout=1)
            assert thread.is_alive(), "the second should wait for the first's lock"
            tx1.commit()
            thread.join(timeout=10)
            assert not thread.is_alive()
            tx2.commit()
        expected = {"withdrawal": "ok", "acceptance": "unknown"}
        if winner == "acceptance":
            expected = {"withdrawal": "used", "acceptance": "ok"}
        assert results == expected
    finally:
        if winner == "acceptance":
            _cleanup_race(token_hash, owner)
        else:
            with engine.begin() as c:
                set_local(c, "app.scope", "platform")
                c.execute(text("DELETE FROM invitations WHERE id = :i"), {"i": invitation})
                c.execute(text("DELETE FROM users WHERE id = :o"), {"o": owner})
        engine.dispose()


def _cleanup_race(token_hash: str, owner: str) -> None:
    """Remove the committed race rows (no audit row references them)."""
    assert URL is not None
    eng = create_engine(URL)
    with eng.begin() as c:
        c.execute(text("SELECT set_config('row_security', 'off', true)"))
        row = c.execute(
            text("SELECT used_by, account_id, id FROM invitations WHERE token_hash = :t"),
            {"t": token_hash},
        ).one()
        user_id, account_id, invitation_id = row
        c.execute(text("DELETE FROM invitations WHERE id = :i"), {"i": invitation_id})
        set_local(c, "app.account_id", str(account_id))
        c.execute(text("DELETE FROM account_memberships WHERE account_id = :a"), {"a": account_id})
        c.execute(text("DELETE FROM account_risk_limits WHERE account_id = :a"), {"a": account_id})
        c.execute(text("DELETE FROM halt_state WHERE account_id = :a"), {"a": account_id})
        c.execute(text("DELETE FROM totp_secrets WHERE user_id = :u"), {"u": user_id})
        c.execute(text("DELETE FROM user_data_keys WHERE user_id = :u"), {"u": user_id})  # TD-07
        c.execute(text("DELETE FROM accounts WHERE id = :a"), {"a": account_id})
        c.execute(text("DELETE FROM users WHERE id IN (:u, :o)"), {"u": user_id, "o": owner})
    eng.dispose()


# Users and accounts ------------------------------------------------------------------------------


def test_disabling_a_user_revokes_every_live_session(conn: Connection, world: World) -> None:
    set_local(conn, "app.user_id", world.bob)
    for _ in range(2):
        conn.execute(
            text(
                "INSERT INTO sessions (id_hash, user_id, role_context, expires_at)"
                " VALUES (:h, :u, 'viewer', now() + interval '1 hour')"
            ),
            {"h": hexhash(), "u": world.bob},
        )
    act_as(conn, "api_app", world.owner)
    result = one(
        conn, "SELECT * FROM platform_set_user_disabled(:o, :t, true)", o=world.owner, t=world.bob
    )
    assert result == ("ok", 2)
    conn.execute(text("RESET ROLE"))
    set_local(conn, "app.user_id", world.bob)
    assert one(
        conn, "SELECT count(*) FROM sessions WHERE user_id = :u AND revoked_at IS NULL", u=world.bob
    ) == (0,)
    assert one(conn, "SELECT disabled_at IS NOT NULL FROM users WHERE id = :u", u=world.bob) == (
        True,
    )
    act_as(conn, "api_app", world.owner)
    assert one(
        conn, "SELECT * FROM platform_set_user_disabled(:o, :t, false)", o=world.owner, t=world.bob
    ) == ("ok", 0)


@pytest.mark.parametrize("target", ["self", "platform_owner", "not_found"])
def test_some_users_cannot_be_disabled(conn: Connection, world: World, target: str) -> None:
    other_owner, _ = add_user(conn, "owner")
    ids = {"self": world.owner, "platform_owner": other_owner, "not_found": str(uuid.uuid4())}
    act_as(conn, "api_app", world.owner)
    result = one(
        conn,
        "SELECT result FROM platform_set_user_disabled(:o, :t, true)",
        o=world.owner,
        t=ids[target],
    )
    assert result == (target,)


@pytest.mark.parametrize(
    ("before", "after"),
    [
        ((False, None), ("L2", "account disabled by the platform owner")),
        ((True, "L1"), ("L2", None)),
        ((True, "L3"), ("L3", "kept")),
    ],
)
def test_disabling_an_account_sets_its_halt_and_never_lowers_it(
    conn: Connection, world: World, before: tuple[bool, str | None], after: tuple[str, str | None]
) -> None:
    set_local(conn, "app.account_id", world.account_a)
    conn.execute(
        text(
            "UPDATE halt_state SET halted = :h, level = :l, reason = 'kept' WHERE account_id = :a"
        ),
        {"h": before[0], "l": before[1], "a": world.account_a},
    )
    act_as(conn, "api_app", world.owner)
    assert one(
        conn,
        "SELECT platform_set_account_status(:o, :a, 'disabled')",
        o=world.owner,
        a=world.account_a,
    ) == ("ok",)
    assert one(
        conn,
        "SELECT platform_set_account_status(:o, :a, 'active')",
        o=world.owner,
        a=world.account_a,
    ) == ("ok",)
    conn.execute(text("RESET ROLE"))
    set_local(conn, "app.account_id", world.account_a)
    halted, level, reason = one(
        conn,
        "SELECT halted, level, reason FROM halt_state WHERE account_id = :a",
        a=world.account_a,
    )
    assert halted is True  # enabling the account again never clears the halt
    assert level == after[0]
    if after[1] == "kept":
        assert reason == "kept"
    elif after[1] is not None:
        assert reason == after[1]


def test_platform_users_lists_status_only_for_the_owner(conn: Connection, world: World) -> None:
    act_as(conn, "api_app", world.owner)
    columns = list(
        conn.execute(text("SELECT * FROM platform_users(:o)"), {"o": world.owner}).keys()
    )
    assert columns == [  # TD-07: the email only sealed, with the user's wrapped data key
        "id",
        "email_ct",
        "email_nonce",
        "wrapped_dek",
        "dek_nonce",
        "kek_version",
        "platform_role",
        "disabled",
        "erased",
        "created_at",
    ]
    act_as(conn, "api_app", world.admin)
    with pytest.raises(DBAPIError) as refused:
        conn.execute(text("SELECT * FROM platform_users(:a)"), {"a": world.admin})
    assert sqlstate(refused.value) == INSUFFICIENT_PRIVILEGE


# Viewers (cross-account) -------------------------------------------------------------------------


def as_function_owner(conn: Connection, user_id: str, account_id: str) -> None:
    """As ``account_viewer_grant`` calls it (0043): the caller's settings, the owner's role."""
    conn.execute(text("RESET ROLE"))
    set_local(conn, "app.user_id", user_id)
    set_local(conn, "app.account_id", account_id)


def test_the_api_cannot_give_access_without_a_record_of_it(conn: Connection) -> None:
    allowed = one(conn, "SELECT has_function_privilege('api_app', :s, 'EXECUTE')", s=SET_VIEWER)
    assert allowed == (False,)


def test_the_account_owner_grants_and_revokes_a_viewer(conn: Connection, world: World) -> None:
    as_function_owner(conn, world.alice, world.account_a)
    sql = "SELECT result, viewer_id FROM account_set_viewer(:u, :a, :e, :g)"
    params = {"u": world.alice, "a": world.account_a, "e": world.bob_email_hash}
    assert one(conn, sql, **params, g=True) == ("ok", uuid.UUID(world.bob))
    assert one(conn, sql, **params, g=True) == ("unchanged", uuid.UUID(world.bob))
    assert one(
        conn,
        "SELECT role FROM account_memberships WHERE user_id = :b AND account_id = :a",
        b=world.bob,
        a=world.account_a,
    ) == ("viewer",)
    assert one(conn, sql, **params, g=False) == ("ok", uuid.UUID(world.bob))
    assert one(conn, sql, **params, g=False) == ("unchanged", uuid.UUID(world.bob))


def test_a_viewer_cannot_be_granted_on_another_account(conn: Connection, world: World) -> None:
    sql = "SELECT * FROM account_set_viewer(:u, :a, :e, true)"
    # Session account A, asking for account B: refused before anything is read.
    as_function_owner(conn, world.alice, world.account_a)
    with pytest.raises(DBAPIError) as refused, conn.begin_nested():
        conn.execute(text(sql), {"u": world.alice, "a": world.account_b, "e": world.bob_email_hash})
    assert sqlstate(refused.value) == INSUFFICIENT_PRIVILEGE
    # Session account B, where alice has no membership: refused too.
    as_function_owner(conn, world.alice, world.account_b)
    with pytest.raises(DBAPIError) as refused, conn.begin_nested():
        conn.execute(text(sql), {"u": world.alice, "a": world.account_b, "e": world.bob_email_hash})
    assert sqlstate(refused.value) == INSUFFICIENT_PRIVILEGE


@pytest.mark.parametrize("case", ["self", "not_found"])
def test_some_viewer_grants_are_refused(conn: Connection, world: World, case: str) -> None:
    # ("account_owner" cannot be reached: an account has one owner, who is the actor.)
    emails = {"self": world.alice_email_hash, "not_found": "f" * 64}
    as_function_owner(conn, world.alice, world.account_a)
    result = one(
        conn,
        "SELECT result FROM account_set_viewer(:u, :a, :e, true)",
        u=world.alice,
        a=world.account_a,
        e=emails[case],
    )
    assert result == (case,)


# Audit -------------------------------------------------------------------------------------------


def test_record_admin_event_writes_platform_and_account_rows(
    conn: Connection, world: World
) -> None:
    act_as(conn, "api_app", world.owner)
    conn.execute(
        text("SELECT record_admin_event(:u, NULL, 'admin.user.disabled', '{}')"), {"u": world.owner}
    )
    act_as(conn, "api_app", world.alice, world.account_a)
    conn.execute(
        text("SELECT record_admin_event(:u, :a, 'account.viewer.granted', '{}')"),
        {"u": world.alice, "a": world.account_a},
    )
    conn.execute(text("RESET ROLE"))
    set_local(conn, "app.scope", "platform")
    set_local(conn, "app.account_id", world.account_a)
    rows = conn.execute(
        text(
            "SELECT action, account_id FROM audit_log WHERE actor_user_id IN (:o, :a)"
            " ORDER BY chain_seq"
        ),
        {"o": world.owner, "a": world.alice},
    ).all()
    assert [tuple(r) for r in rows] == [
        ("admin.user.disabled", None),
        ("account.viewer.granted", uuid.UUID(world.account_a)),
    ]


@pytest.mark.parametrize(
    ("actor", "account", "action"),
    [
        ("alice", None, "auth.login.success"),  # not an admin or account action
        ("owner", None, "admin.user.disabled"),  # actor is not the session user (alice)
        ("alice", "account_b", "account.viewer.granted"),  # not the session account
        ("alice", None, "account.viewer.granted"),  # account.* needs an account
    ],
)
def test_record_admin_event_refuses(
    conn: Connection, world: World, actor: str, account: str | None, action: str
) -> None:
    act_as(conn, "api_app", world.alice, world.account_a)
    with pytest.raises(DBAPIError):
        conn.execute(
            text("SELECT record_admin_event(:u, :a, :x, '{}')"),
            {
                "u": getattr(world, actor),
                "a": getattr(world, account) if account else None,
                "x": action,
            },
        )


def test_invitation_rows_are_platform_rows_under_forced_rls(conn: Connection, world: World) -> None:
    """A role with SELECT but no BYPASSRLS sees invitations only with app.scope = platform."""
    invite(conn, world, hexhash(), hexhash())
    probe = f"probe_{uuid.uuid4().hex[:12]}"
    conn.execute(text(f'CREATE ROLE "{probe}" NOLOGIN NOBYPASSRLS'))
    conn.execute(text(f'GRANT SELECT ON invitations TO "{probe}"'))
    act_as(conn, probe)
    set_local(conn, "app.scope", "")
    assert one(conn, "SELECT count(*) FROM invitations") == (0,)
    set_local(conn, "app.scope", "platform")
    assert int(str(one(conn, "SELECT count(*) FROM invitations")[0])) >= 1
