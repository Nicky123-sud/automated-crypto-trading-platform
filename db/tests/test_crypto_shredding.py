"""Migration 0009: per-user data keys, the blind index and erasure by crypto-shredding (TD-07).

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
API_FUNCTIONS = (
    "auth_user_by_email_hash(text)",
    "auth_user_by_id(uuid)",
    "auth_user_pii(uuid)",
    "auth_member_accounts(uuid)",
    "invitation_account_name(text)",
    "purge_invitation_names()",
    "platform_erase_user(uuid, uuid, uuid)",
)
OWNER_ONLY = ("erase_user_data(uuid)", "reapply_erasures()")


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


def act_as(conn: Connection, role: str, user_id: str = "") -> None:
    conn.execute(text("RESET ROLE"))
    set_local(conn, "app.user_id", user_id)
    conn.execute(text(f'SET LOCAL ROLE "{role}"'))


def add_user(conn: Connection, role: str = "none") -> tuple[str, str]:
    hashed = secrets.token_hex(32)
    user_id = str(
        conn.execute(
            text(
                "INSERT INTO users"
                " (email_hash, email_ct, email_nonce, password_hash, platform_role)"
                " VALUES (:h, decode('01', 'hex'), decode(repeat('00', 12), 'hex'), 'h', :r)"
                " RETURNING id"
            ),
            {"h": hashed, "r": role},
        ).scalar_one()
    )
    conn.execute(
        text(
            "INSERT INTO user_data_keys (user_id, wrapped_dek, nonce, kek_version)"
            " VALUES (:u, decode('02', 'hex'), decode(repeat('00', 12), 'hex'), 1)"
        ),
        {"u": user_id},
    )
    return user_id, hashed


# Grants and function properties ------------------------------------------------------------------


@pytest.mark.parametrize("signature", API_FUNCTIONS + OWNER_ONLY)
def test_functions_are_security_definer_with_a_fixed_search_path(
    conn: Connection, signature: str
) -> None:
    definer, config = conn.execute(
        text("SELECT prosecdef, proconfig FROM pg_proc WHERE oid = CAST(:s AS regprocedure)"),
        {"s": signature},
    ).one()
    assert definer is True
    assert config == ["search_path=pg_catalog, public"]


@pytest.mark.parametrize("signature", API_FUNCTIONS)
def test_only_api_app_may_execute_the_api_functions(conn: Connection, signature: str) -> None:
    for role, expected in (("api_app", True), ("trading_app", False), ("public", False)):
        allowed = conn.execute(
            text("SELECT has_function_privilege(:r, :s, 'EXECUTE')"), {"r": role, "s": signature}
        ).scalar_one()
        assert allowed is expected, role


@pytest.mark.parametrize("signature", OWNER_ONLY)
def test_the_raw_erasure_functions_are_for_the_owner_connection_only(
    conn: Connection, signature: str
) -> None:
    for role in ("api_app", "trading_app", "public"):
        allowed = conn.execute(
            text("SELECT has_function_privilege(:r, :s, 'EXECUTE')"), {"r": role, "s": signature}
        ).scalar_one()
        assert allowed is False, role


@pytest.mark.parametrize("table", ["user_data_keys", "erasure_ledger"])
def test_no_application_role_can_touch_the_keys_or_the_ledger(conn: Connection, table: str) -> None:
    for role in ("api_app", "trading_app"):
        act_as(conn, role)
        with pytest.raises(DBAPIError, match=DENIED), conn.begin_nested():
            conn.execute(text(f"SELECT * FROM {table}"))  # noqa: S608 - fixed allow-list


def test_api_app_reads_its_own_data_key_only(conn: Connection) -> None:
    alice, _ = add_user(conn)
    bob, _ = add_user(conn)
    act_as(conn, "api_app", alice)
    sql = "SELECT count(*) FROM auth_user_pii(:u)"
    assert conn.execute(text(sql), {"u": alice}).scalar_one() == 1
    assert conn.execute(text(sql), {"u": bob}).scalar_one() == 0
    act_as(conn, "api_app")  # no session user
    assert conn.execute(text(sql), {"u": alice}).scalar_one() == 0


# Audit details guard (condition 4) ---------------------------------------------------------------


@pytest.mark.parametrize(
    "key",
    [
        "email",
        "Email",
        "e_mail",
        "display_name",
        "name",
        "username",
        "ip",
        "client_ip",
        "phone",
        "address",
        "ip_address",
    ],
)
def test_audit_details_with_a_personal_data_key_are_refused(conn: Connection, key: str) -> None:
    set_local(conn, "app.scope", "platform")
    with pytest.raises(DBAPIError, match="must not hold personal data"):
        conn.execute(
            text(
                "INSERT INTO audit_log (account_id, actor, action, details)"
                " VALUES (NULL, 'probe', 'probe', jsonb_build_object(CAST(:k AS text), 'x'))"
            ),
            {"k": key},
        )


@pytest.mark.parametrize(
    "key",
    [
        "stage",
        "reason",
        "account",
        "invitation",
        "erasure_ref",
        "label",
        "email_hash",
        "ip_hash",
        "scope",
        "retry_after",
        "result",
    ],
)
def test_audit_details_with_other_keys_are_accepted(conn: Connection, key: str) -> None:
    set_local(conn, "app.scope", "platform")
    conn.execute(
        text(
            "INSERT INTO audit_log (account_id, actor, action, details)"
            " VALUES (NULL, 'probe', 'probe', jsonb_build_object(CAST(:k AS text), 'x'))"
        ),
        {"k": key},
    )


# Erasure ------------------------------------------------------------------------------------------


def test_erase_then_reapply_after_a_restore(conn: Connection) -> None:
    owner, _ = add_user(conn, "owner")
    target, hashed = add_user(conn)
    conn.execute(
        text("INSERT INTO login_attempts (email_hash, ip_hash, success) VALUES (:h, 'i', FALSE)"),
        {"h": hashed},
    )
    act_as(conn, "api_app", owner)
    result = conn.execute(
        text("SELECT result, erasure_ref FROM platform_erase_user(:a, :t, :k)"),
        {"a": owner, "t": target, "k": uuid.uuid4()},
    ).one()
    assert result[0] == "ok" and result[1] is not None
    conn.execute(text("RESET ROLE"))
    erased = conn.execute(
        text(
            "SELECT u.email_hash, u.email_ct, u.erased_at IS NOT NULL, k.wrapped_dek,"
            " k.destroyed_at IS NOT NULL FROM users u JOIN user_data_keys k ON k.user_id = u.id"
            " WHERE u.id = :u"
        ),
        {"u": target},
    ).one()
    assert tuple(erased) == (None, None, True, None, True)
    assert (
        conn.execute(
            text("SELECT count(*) FROM login_attempts WHERE email_hash = :h"), {"h": hashed}
        ).scalar_one()
        == 0
    )
    # A restore from a backup taken before the erasure brings the data back ...
    conn.execute(
        text(
            "UPDATE users SET email_hash = :h, email_ct = decode('01', 'hex'),"
            " email_nonce = decode(repeat('00', 12), 'hex'), erased_at = NULL WHERE id = :u"
        ),
        {"h": hashed, "u": target},
    )
    conn.execute(
        text(
            "UPDATE user_data_keys SET wrapped_dek = decode('02', 'hex'),"
            " nonce = decode(repeat('00', 12), 'hex'), destroyed_at = NULL WHERE user_id = :u"
        ),
        {"u": target},
    )
    # ... and the restore runbook erases it again from the ledger before the service starts.
    assert conn.execute(text("SELECT reapply_erasures()")).scalar_one() >= 1
    again = conn.execute(
        text(
            "SELECT u.email_hash, k.wrapped_dek FROM users u"
            " JOIN user_data_keys k ON k.user_id = u.id WHERE u.id = :u"
        ),
        {"u": target},
    ).one()
    assert tuple(again) == (None, None)


def test_a_non_owner_cannot_erase(conn: Connection) -> None:
    alice, _ = add_user(conn)
    target, _ = add_user(conn)
    act_as(conn, "api_app", alice)
    with pytest.raises(DBAPIError, match="platform owner only"):
        conn.execute(
            text("SELECT * FROM platform_erase_user(:a, :t, :k)"),
            {"a": alice, "t": target, "k": uuid.uuid4()},
        )


def test_pending_invitation_names_are_purged_once_used_or_expired(conn: Connection) -> None:
    owner, _ = add_user(conn, "owner")
    set_local(conn, "app.scope", "platform")
    for seconds in (-1, 3600):  # one expired, one still open
        conn.execute(
            text(
                "INSERT INTO invitations (email_hash, token_hash, invited_by, account_role,"
                " expires_at, account_display_name) VALUES (:e, :t, :o, 'account_owner',"
                " now() + make_interval(secs => :s), 'A name')"
            ),
            {"e": secrets.token_hex(32), "t": secrets.token_hex(32), "o": owner, "s": seconds},
        )
    act_as(conn, "api_app")
    assert conn.execute(text("SELECT purge_invitation_names()")).scalar_one() >= 1
    conn.execute(text("RESET ROLE"))
    set_local(conn, "app.scope", "platform")
    names = conn.execute(
        text(
            "SELECT expires_at > now(), account_display_name FROM invitations"
            " WHERE invited_by = :o ORDER BY expires_at"
        ),
        {"o": owner},
    ).all()
    assert [tuple(n) for n in names] == [(False, None), (True, "A name")]
