"""Migration 0004: api_app has no direct read of users; two narrow lookups replace it (S2-04).

Each test runs in a transaction that is rolled back, as the owner role that ``DATABASE_URL`` names,
switching to ``api_app``, ``api_login``, ``trading_app`` or PUBLIC with ``SET LOCAL ROLE``.
"""

from __future__ import annotations

import hashlib
import os
import secrets
import uuid
from collections.abc import Iterator
from dataclasses import dataclass

import psycopg
import pytest
from sqlalchemy import Connection, create_engine, text
from sqlalchemy.exc import DBAPIError

from db import roles

URL = os.environ.get("DATABASE_URL")
if not URL:
    if os.environ.get("REQUIRE_DB") == "1":
        raise RuntimeError("REQUIRE_DB=1 but DATABASE_URL is not set")
    pytest.skip("DATABASE_URL not set; database tests run in CI", allow_module_level=True)

DENIED = "permission denied"
FUNCTIONS = (
    "auth_user_by_email_hash(text)",
    "auth_user_by_id(uuid)",
    "auth_lock_user(uuid, text)",  # 0030
    "auth_change_password(uuid, text, text)",  # 0031
)


@dataclass(frozen=True)
class Users:
    a: str
    a_email: str
    b: str
    disabled: str


@pytest.fixture
def conn() -> Iterator[Connection]:
    assert URL is not None
    engine = create_engine(URL)
    with engine.connect() as connection:
        transaction = connection.begin()
        yield connection
        transaction.rollback()
    engine.dispose()


def add_user(conn: Connection, *, role: str = "none", disabled: bool = False) -> tuple[str, str]:
    email = f"{uuid.uuid4().hex}@example.invalid"
    user_id = conn.execute(
        text(
            "INSERT INTO users (email_hash, email_ct, email_nonce, password_hash, platform_role,"
            " disabled_at)"
            " VALUES (encode(sha256(convert_to(:e, 'UTF8')), 'hex'), decode('01', 'hex'),"
            " decode(repeat('00', 12), 'hex'), 'not-a-real-hash', :r,"
            " CASE WHEN :d THEN now() END) RETURNING id"
        ),
        {"e": email, "r": role, "d": disabled},
    ).scalar_one()
    return str(user_id), hashlib.sha256(email.encode()).hexdigest()  # the blind index (TD-07)


@pytest.fixture
def users(conn: Connection) -> Users:
    a, a_email = add_user(conn, role="admin")
    b, _ = add_user(conn)
    disabled, _ = add_user(conn, disabled=True)
    return Users(a, a_email, b, disabled)


def act_as(conn: Connection, role: str, user_id: str = "") -> None:
    conn.execute(text("RESET ROLE"))
    conn.execute(text("SELECT set_config('app.user_id', :u, true)"), {"u": user_id})
    conn.execute(text(f'SET LOCAL ROLE "{role}"'))


def rows(conn: Connection, sql: str, **params: object) -> list[tuple[object, ...]]:
    return [tuple(r) for r in conn.execute(text(sql), params)]


def raises(conn: Connection, match: str, sql: str, **params: object) -> None:
    savepoint = conn.begin_nested()
    with pytest.raises(DBAPIError, match=match):
        conn.execute(text(sql), params)
    savepoint.rollback()


# Grants -----------------------------------------------------------------------------------------


def test_api_app_cannot_select_from_users(conn: Connection, users: Users) -> None:
    act_as(conn, "api_app", users.a)
    for sql in (
        "SELECT count(*) FROM users",
        "SELECT password_hash FROM users WHERE id = :u",
        "SELECT email_hash FROM users WHERE id = :u",
    ):
        raises(conn, DENIED, sql, u=users.a)


def test_api_app_has_no_privilege_on_users_at_all(conn: Connection) -> None:
    granted = rows(
        conn,
        "SELECT privilege_type FROM information_schema.role_table_grants"
        " WHERE grantee = 'api_app' AND table_name = 'users'",
    )
    columns = rows(
        conn,
        "SELECT column_name FROM information_schema.column_privileges"
        " WHERE grantee = 'api_app' AND table_name = 'users'",
    )
    assert granted == []
    assert columns == []


@pytest.mark.parametrize("function", FUNCTIONS)
def test_only_api_app_may_execute_the_lookups(conn: Connection, function: str) -> None:
    def can(role: str) -> bool:
        return bool(
            conn.execute(
                text("SELECT has_function_privilege(:r, :f, 'EXECUTE')"),
                {"r": role, "f": function},
            ).scalar_one()
        )

    assert can("api_app")
    assert not can("trading_app")
    assert not can("public")
    acl = conn.execute(
        text("SELECT proacl::text[] FROM pg_proc WHERE oid = to_regprocedure(:f)"),
        {"f": function},
    ).scalar_one()
    # An ACL entry with an empty grantee ("=X/owner") is PUBLIC; NULL would mean the default
    # (PUBLIC may execute).
    assert acl is not None
    assert not [entry for entry in acl if entry.startswith("=")], acl


@pytest.mark.parametrize("function", FUNCTIONS)
def test_lookups_are_security_definer_with_a_fixed_search_path(
    conn: Connection, function: str
) -> None:
    definer, config = conn.execute(
        text("SELECT prosecdef, proconfig FROM pg_proc WHERE oid = to_regprocedure(:f)"),
        {"f": function},
    ).one()
    assert definer is True
    assert config == ["search_path=pg_catalog, public"]


def test_trading_app_cannot_call_the_lookups(conn: Connection, users: Users) -> None:
    act_as(conn, "trading_app", users.a)
    raises(conn, DENIED, "SELECT * FROM auth_user_by_id(:u)", u=users.a)
    raises(conn, DENIED, "SELECT * FROM auth_user_by_email_hash(:e)", e=users.a_email)


def test_api_login_without_api_app_cannot_call_the_lookups(conn: Connection, users: Users) -> None:
    driver = conn.connection.driver_connection
    assert isinstance(driver, psycopg.Connection)
    with driver.cursor() as cur:
        roles.provision_api_login(cur, "probe-" + secrets.token_urlsafe(24))
    conn.execute(text("REVOKE api_app FROM api_login"))
    act_as(conn, "api_login", users.a)
    raises(conn, DENIED, "SELECT * FROM auth_user_by_id(:u)", u=users.a)
    raises(conn, DENIED, "SELECT * FROM auth_user_by_email_hash(:e)", e=users.a_email)


# auth_user_by_email_hash (TD-07: the blind index) -----------------------------------------------


def test_by_email_returns_one_row_with_the_hash(conn: Connection, users: Users) -> None:
    act_as(conn, "api_app")  # login runs before any session exists: no app.user_id
    found = rows(conn, "SELECT * FROM auth_user_by_email_hash(:e)", e=users.a_email)
    assert found == [(uuid.UUID(users.a), "not-a-real-hash", "admin", False)]


def test_by_email_unknown_gives_no_row(conn: Connection, users: Users) -> None:
    act_as(conn, "api_app")
    assert rows(conn, "SELECT * FROM auth_user_by_email_hash(repeat('f', 64))") == []
    assert rows(conn, "SELECT * FROM auth_user_by_email_hash(NULL)") == []


def test_by_email_is_exact_not_a_pattern(conn: Connection, users: Users) -> None:
    act_as(conn, "api_app")
    assert rows(conn, "SELECT * FROM auth_user_by_email_hash('%')") == []
    assert rows(conn, "SELECT * FROM auth_user_by_email_hash(:e)", e=users.a_email.upper()) == []


def test_by_email_reports_a_disabled_user(conn: Connection) -> None:
    user_id, email = add_user(conn, disabled=True)
    act_as(conn, "api_app")
    assert rows(conn, "SELECT id, disabled FROM auth_user_by_email_hash(:e)", e=email) == [
        (uuid.UUID(user_id), True)
    ]


# auth_user_by_id --------------------------------------------------------------------------------


def test_by_id_returns_the_signed_in_user_without_the_hash(conn: Connection, users: Users) -> None:
    act_as(conn, "api_app", users.a)
    result = conn.execute(text("SELECT * FROM auth_user_by_id(:u)"), {"u": users.a})
    assert list(result.keys()) == ["id", "email_hash", "platform_role", "disabled"]
    assert [tuple(r) for r in result] == [(uuid.UUID(users.a), users.a_email, "admin", False)]


def test_by_id_without_app_user_id_gives_no_row(conn: Connection, users: Users) -> None:
    act_as(conn, "api_app")
    assert rows(conn, "SELECT * FROM auth_user_by_id(:u)", u=users.a) == []


def test_by_id_for_another_user_gives_no_row(conn: Connection, users: Users) -> None:
    act_as(conn, "api_app", users.b)
    assert rows(conn, "SELECT * FROM auth_user_by_id(:u)", u=users.a) == []
    assert rows(conn, "SELECT * FROM auth_user_by_id(NULL)") == []


def test_by_id_reports_a_disabled_user(conn: Connection, users: Users) -> None:
    act_as(conn, "api_app", users.disabled)
    assert rows(conn, "SELECT disabled FROM auth_user_by_id(:u)", u=users.disabled) == [(True,)]


def test_a_malformed_app_user_id_fails_closed(conn: Connection, users: Users) -> None:
    act_as(conn, "api_app", "not-a-uuid")
    raises(
        conn, "invalid input syntax for type uuid", "SELECT * FROM auth_user_by_id(:u)", u=users.a
    )


# Unaffected paths --------------------------------------------------------------------------------


def test_api_app_can_still_create_a_session_for_a_user(conn: Connection, users: Users) -> None:
    """The sessions.user_id foreign key checks users as the table owner, not as api_app."""
    act_as(conn, "api_app", users.a)
    conn.execute(
        text(
            "INSERT INTO sessions (id_hash, user_id, role_context, expires_at)"
            " VALUES (:h, :u, 'viewer', now() + interval '1 hour')"
        ),
        {"h": secrets.token_hex(16), "u": users.a},
    )
    unknown = str(uuid.uuid4())
    act_as(conn, "api_app", unknown)  # so the sessions policy passes and the foreign key decides
    raises(
        conn,
        "foreign key",
        "INSERT INTO sessions (id_hash, user_id, role_context, expires_at)"
        " VALUES (:h, :u, 'viewer', now() + interval '1 hour')",
        h=secrets.token_hex(16),
        u=unknown,
    )


def test_an_erased_user_is_not_found_by_the_blind_index(conn: Connection) -> None:
    """TD-07: erasure clears the email HMAC, and the lookup also skips erased rows."""
    user_id, email_hash = add_user(conn)
    conn.execute(
        text(
            "UPDATE users SET email_hash = NULL, email_ct = NULL, email_nonce = NULL,"
            " erased_at = now() WHERE id = :u"
        ),
        {"u": user_id},
    )
    act_as(conn, "api_app")
    assert rows(conn, "SELECT * FROM auth_user_by_email_hash(:e)", e=email_hash) == []


# 0030 (TD-32): one change of a user's sign-in at a time ------------------------------------------


def test_the_sign_in_lock_says_whether_the_user_may_sign_in(conn: Connection, users: Users) -> None:
    act_as(conn, "api_app")
    lock = "SELECT auth_lock_user(:u, :h)"
    assert rows(conn, lock, u=users.a, h=None) == [(True,)]
    assert rows(conn, lock, u=users.a, h="not-a-real-hash") == [(True,)]
    assert rows(conn, lock, u=users.a, h="an older hash") == [(False,)]
    assert rows(conn, lock, u=users.disabled, h=None) == [(False,)]
    assert rows(conn, lock, u=str(uuid.uuid4()), h=None) == [(False,)]


# 0031 (TD-31): changing one's own password -------------------------------------------------------

CHANGE = "SELECT auth_change_password(:u, :o, 'new-hash')"


def stored_hash(conn: Connection, user_id: str) -> object:
    return rows(conn, "SELECT password_hash FROM users WHERE id = :u", u=user_id)[0][0]


def test_the_signed_in_user_changes_their_own_hash_and_ends_only_their_sessions(
    conn: Connection, users: Users
) -> None:
    for user_id in (users.a, users.a, users.b):
        act_as(conn, "api_app", user_id)
        conn.execute(
            text(
                "INSERT INTO sessions (id_hash, user_id, role_context, expires_at)"
                " VALUES (:h, :u, 'viewer', now() + interval '1 hour')"
            ),
            {"h": secrets.token_hex(32), "u": user_id},
        )
    act_as(conn, "api_app", users.a)
    assert rows(conn, CHANGE, u=users.a, o="not-a-real-hash") == [(2,)]
    live = "SELECT count(*) FROM sessions WHERE revoked_at IS NULL"
    assert rows(conn, live) == [(0,)]
    act_as(conn, "api_app", users.b)
    assert rows(conn, live) == [(1,)]
    conn.execute(text("RESET ROLE"))
    assert stored_hash(conn, users.a) == "new-hash"
    assert stored_hash(conn, users.b) == "not-a-real-hash"


@pytest.mark.parametrize("case", ["another user", "nobody", "an old hash", "disabled"])
def test_a_password_change_is_refused_and_changes_nothing(
    conn: Connection, users: Users, case: str
) -> None:
    target = users.disabled if case == "disabled" else users.a
    me = {"another user": users.b, "nobody": ""}.get(case, target)
    act_as(conn, "api_app", me)
    old = "stale" if case == "an old hash" else "not-a-real-hash"
    assert rows(conn, CHANGE, u=target, o=old) == [(None,)]
    conn.execute(text("RESET ROLE"))
    assert stored_hash(conn, target) == "not-a-real-hash"
