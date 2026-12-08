"""Migration 0007: device cookies and per-device attempts (TD-03, no unauthenticated lockout).

Each test runs in a transaction that is rolled back, as the owner role ``DATABASE_URL`` names,
switching to ``api_app``, ``trading_app`` or PUBLIC with ``SET LOCAL ROLE``.
"""

from __future__ import annotations

import os
import secrets
import uuid
from collections.abc import Iterator

import pytest
from sqlalchemy import Connection, create_engine, text
from sqlalchemy.exc import DBAPIError

URL = os.environ.get("DATABASE_URL")
if not URL:
    if os.environ.get("REQUIRE_DB") == "1":
        raise RuntimeError("REQUIRE_DB=1 but DATABASE_URL is not set")
    pytest.skip("DATABASE_URL not set; database tests run in CI", allow_module_level=True)

DENIED = "permission denied"


@pytest.fixture
def conn() -> Iterator[Connection]:
    assert URL is not None
    engine = create_engine(URL)
    with engine.connect() as connection:
        transaction = connection.begin()
        yield connection
        transaction.rollback()
    engine.dispose()


def user(conn: Connection) -> str:
    return str(
        conn.execute(
            text(
                "INSERT INTO users (email_hash, email_ct, email_nonce, password_hash)"
                " VALUES (encode(sha256(convert_to(:e, 'UTF8')), 'hex'),"
                " decode('01', 'hex'), decode(repeat('00', 12), 'hex'),"
                " 'not-a-real-hash') RETURNING id"
            ),
            {"e": f"{uuid.uuid4().hex}@example.invalid"},
        ).scalar_one()
    )


def act_as(conn: Connection, role: str, user_id: str = "") -> None:
    conn.execute(text("RESET ROLE"))
    conn.execute(text("SELECT set_config('app.user_id', :u, true)"), {"u": user_id})
    conn.execute(text(f'SET LOCAL ROLE "{role}"'))


def add_device(conn: Connection, user_id: str, *, days: int = 30) -> str:
    hashed = secrets.token_hex(32)
    act_as(conn, "api_app", user_id)
    conn.execute(
        text(
            "INSERT INTO login_devices (token_hash, user_id, expires_at)"
            " VALUES (:h, :u, now() + make_interval(days => :d))"
        ),
        {"h": hashed, "u": user_id, "d": days},
    )
    conn.execute(text("RESET ROLE"))
    return hashed


def valid(conn: Connection, hashed: str, user_id: str) -> bool:
    act_as(conn, "api_app")
    result = bool(
        conn.execute(
            text("SELECT auth_device_valid(:h, :u)"), {"h": hashed, "u": user_id}
        ).scalar_one()
    )
    conn.execute(text("RESET ROLE"))
    return result


def test_a_device_is_valid_only_for_its_user_until_revoked(conn: Connection) -> None:
    alice, bob = user(conn), user(conn)
    hashed = add_device(conn, alice)
    assert valid(conn, hashed, alice) is True
    assert valid(conn, hashed, bob) is False
    assert valid(conn, secrets.token_hex(32), alice) is False
    conn.execute(text("SELECT set_config('app.user_id', :u, true)"), {"u": alice})
    conn.execute(
        text("UPDATE login_devices SET revoked_at = now() WHERE token_hash = :h"), {"h": hashed}
    )
    assert valid(conn, hashed, alice) is False


def test_an_expired_device_is_not_valid(conn: Connection) -> None:
    alice = user(conn)
    hashed = add_device(conn, alice)
    conn.execute(text("SELECT set_config('app.user_id', :u, true)"), {"u": alice})
    conn.execute(
        text(
            "UPDATE login_devices SET created_at = now() - interval '31 days',"
            " expires_at = now() - interval '1 day' WHERE token_hash = :h"
        ),
        {"h": hashed},
    )
    assert valid(conn, hashed, alice) is False


def test_a_device_lives_at_most_thirty_days(conn: Connection) -> None:
    alice = user(conn)
    with pytest.raises(DBAPIError, match="check constraint"):
        add_device(conn, alice, days=31)


def test_api_app_inserts_only_its_own_users_devices_and_cannot_read_or_revoke(
    conn: Connection,
) -> None:
    alice, bob = user(conn), user(conn)
    act_as(conn, "api_app", alice)
    with pytest.raises(DBAPIError, match="row-level security"), conn.begin_nested():
        conn.execute(
            text(
                "INSERT INTO login_devices (token_hash, user_id, expires_at)"
                " VALUES (:h, :u, now() + interval '1 day')"
            ),
            {"h": secrets.token_hex(32), "u": bob},
        )
    for statement in (
        "SELECT * FROM login_devices",
        "UPDATE login_devices SET revoked_at = now()",
        "DELETE FROM login_devices",
    ):
        act_as(conn, "api_app", alice)
        with pytest.raises(DBAPIError, match=DENIED), conn.begin_nested():
            conn.execute(text(statement))


def test_trading_app_and_public_have_nothing(conn: Connection) -> None:
    for role in ("trading_app", "public"):
        for privilege in ("SELECT", "INSERT", "UPDATE", "DELETE"):
            allowed = conn.execute(
                text("SELECT has_table_privilege(:r, 'login_devices', :p)"),
                {"r": role, "p": privilege},
            ).scalar_one()
            assert allowed is False, (role, privilege)
        executable = conn.execute(
            text("SELECT has_function_privilege(:r, 'auth_device_valid(text, uuid)', 'EXECUTE')"),
            {"r": role},
        ).scalar_one()
        assert executable is False, role


def test_the_function_is_security_definer_with_a_fixed_search_path(conn: Connection) -> None:
    definer, config = conn.execute(
        text(
            "SELECT prosecdef, proconfig FROM pg_proc"
            " WHERE oid = 'auth_device_valid(text, uuid)'::regprocedure"
        )
    ).one()
    assert definer is True
    assert config == ["search_path=pg_catalog, public"]


def test_login_attempts_accept_a_device_hash_and_refuse_anything_else(conn: Connection) -> None:
    act_as(conn, "api_app")
    conn.execute(
        text(
            "INSERT INTO login_attempts (email_hash, ip_hash, success, device_hash)"
            " VALUES ('e', 'i', FALSE, :d)"
        ),
        {"d": secrets.token_hex(32)},
    )
    with pytest.raises(DBAPIError, match="check constraint"):
        conn.execute(
            text(
                "INSERT INTO login_attempts (email_hash, ip_hash, success, device_hash)"
                " VALUES ('e', 'i', FALSE, 'not-a-hash')"
            )
        )
