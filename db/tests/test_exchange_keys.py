"""S2-14a (0010): exchange keys are reachable only through their functions, for the session
account's owner only; deletion and the owner's erasure remove them and halt the account (A48)."""

from __future__ import annotations

import os
import uuid
from collections.abc import Iterator

import pytest
from sqlalchemy import Connection, create_engine, text
from sqlalchemy.exc import DBAPIError

from .test_crypto_shredding import act_as, add_user, set_local

URL = os.environ.get("DATABASE_URL")
if not URL:
    if os.environ.get("REQUIRE_DB") == "1":
        raise RuntimeError("REQUIRE_DB=1 but DATABASE_URL is not set")
    pytest.skip("DATABASE_URL not set; database tests run in CI", allow_module_level=True)

DENIED = "permission denied"
API_FUNCTIONS = (
    "account_note_key_submission(uuid, uuid)",
    "account_put_exchange_key(uuid, uuid, text, bytea, bytea, jsonb, timestamptz)",
    "account_exchange_key_status(uuid, uuid)",
    "account_delete_exchange_key(uuid, uuid)",
    "account_sealed_exchange_key(uuid)",
    "exchange_key_integrity_halt(uuid)",
)
INTERNAL = (
    "exchange_key_require_owner(uuid, uuid)",
    "exchange_key_halt(uuid, text, text)",
    "erase_exchange_keys(uuid)",
)
PUT = (
    "SELECT account_put_exchange_key(:a, :acc, 'abcd', decode(repeat('ab', 40), 'hex'),"
    " decode(repeat('00', 12), 'hex'), '{\"permissions\": [\"SPOT\"]}', now())"
)


@pytest.fixture
def conn() -> Iterator[Connection]:
    assert URL is not None
    engine = create_engine(URL)
    with engine.connect() as connection:
        transaction = connection.begin()
        yield connection
        transaction.rollback()
    engine.dispose()


def add_account(conn: Connection, owner: str) -> str:
    account = str(uuid.uuid4())
    conn.execute(text("RESET ROLE"))
    conn.execute(
        text("INSERT INTO accounts (id, display_name) VALUES (:a, 'probe')"), {"a": account}
    )
    set_local(conn, "app.account_id", account)
    conn.execute(
        text(
            "INSERT INTO account_memberships (account_id, user_id, role)"
            " VALUES (:a, :u, 'account_owner')"
        ),
        {"a": account, "u": owner},
    )
    return account


def as_owner(conn: Connection, owner: str, account: str) -> None:
    act_as(conn, "api_app", owner)
    set_local(conn, "app.account_id", account)


def key_rows(conn: Connection, account: str) -> int:
    conn.execute(text("RESET ROLE"))
    set_local(conn, "app.account_id", account)
    return int(
        conn.execute(
            text("SELECT count(*) FROM exchange_keys WHERE account_id = :a"), {"a": account}
        ).scalar_one()
    )


def halt(conn: Connection, account: str) -> tuple[object, ...] | None:
    conn.execute(text("RESET ROLE"))
    set_local(conn, "app.account_id", account)
    row = conn.execute(
        text("SELECT halted, level, reason FROM halt_state WHERE account_id = :a"), {"a": account}
    ).one_or_none()
    return tuple(row) if row is not None else None


def clear_halt(conn: Connection, account: str) -> None:
    """Clear the new account's initial halt (owner role), so a test sees which halt it sets."""
    conn.execute(text("RESET ROLE"))
    set_local(conn, "app.account_id", account)
    conn.execute(
        text(
            "UPDATE halt_state SET halted = FALSE, level = NULL, reason = NULL"
            " WHERE account_id = :a"
        ),
        {"a": account},
    )


# Grants and function properties ------------------------------------------------------------------


@pytest.mark.parametrize("signature", API_FUNCTIONS + INTERNAL)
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


@pytest.mark.parametrize("signature", INTERNAL)
def test_the_internal_functions_are_granted_to_nobody(conn: Connection, signature: str) -> None:
    for role in ("api_app", "trading_app", "public"):
        allowed = conn.execute(
            text("SELECT has_function_privilege(:r, :s, 'EXECUTE')"), {"r": role, "s": signature}
        ).scalar_one()
        assert allowed is False, role


@pytest.mark.parametrize("table", ["exchange_keys", "exchange_key_submissions"])
def test_no_application_role_can_touch_the_tables(conn: Connection, table: str) -> None:
    for role in ("api_app", "trading_app"):
        act_as(conn, role)
        with pytest.raises(DBAPIError, match=DENIED), conn.begin_nested():
            conn.execute(text(f"SELECT * FROM {table}"))  # noqa: S608 - fixed allow-list


@pytest.mark.parametrize("table", ["exchange_keys", "exchange_key_submissions"])
def test_rls_is_forced(conn: Connection, table: str) -> None:
    enabled, forced = conn.execute(
        text("SELECT relrowsecurity, relforcerowsecurity FROM pg_class WHERE relname = :t"),
        {"t": table},
    ).one()
    assert (enabled, forced) == (True, True)


# Account owner only, session account only ---------------------------------------------------------


def test_the_owner_stores_reads_and_replaces_the_key(conn: Connection) -> None:
    owner, _ = add_user(conn)
    account = add_account(conn, owner)
    as_owner(conn, owner, account)
    assert conn.execute(text(PUT), {"a": owner, "acc": account}).scalar_one() == "created"
    assert conn.execute(text(PUT), {"a": owner, "acc": account}).scalar_one() == "replaced"
    row = conn.execute(
        text("SELECT venue, key_hint, readable FROM account_exchange_key_status(:a, :acc)"),
        {"a": owner, "acc": account},
    ).one()
    assert tuple(row) == ("binance-spot-testnet", "abcd", True)


def test_another_accounts_key_cannot_be_reached(conn: Connection) -> None:
    alice, _ = add_user(conn)
    bob, _ = add_user(conn)
    alices, bobs = add_account(conn, alice), add_account(conn, bob)
    as_owner(conn, bob, bobs)
    conn.execute(text(PUT), {"a": bob, "acc": bobs})
    as_owner(conn, alice, alices)
    for sql in (
        PUT,
        "SELECT * FROM account_exchange_key_status(:a, :acc)",
        "SELECT account_delete_exchange_key(:a, :acc)",
        "SELECT account_note_key_submission(:a, :acc)",
    ):
        with pytest.raises(DBAPIError, match="session user and account"), conn.begin_nested():
            conn.execute(text(sql), {"a": alice, "acc": bobs})
    for sql in (
        "SELECT * FROM account_sealed_exchange_key(:acc)",
        "SELECT exchange_key_integrity_halt(:acc)",
    ):
        with pytest.raises(DBAPIError, match="the session account only"), conn.begin_nested():
            conn.execute(text(sql), {"acc": bobs})
    assert key_rows(conn, bobs) == 1


def test_a_viewer_cannot_store_or_delete(conn: Connection) -> None:
    owner, _ = add_user(conn)
    viewer, _ = add_user(conn)
    account = add_account(conn, owner)
    conn.execute(
        text(
            "INSERT INTO account_memberships (account_id, user_id, role) VALUES (:a, :u, 'viewer')"
        ),
        {"a": account, "u": viewer},
    )
    as_owner(conn, viewer, account)
    for sql in (PUT, "SELECT account_delete_exchange_key(:a, :acc)"):
        with pytest.raises(DBAPIError, match="account owner only"), conn.begin_nested():
            conn.execute(text(sql), {"a": viewer, "acc": account})


def test_submissions_are_counted_per_account_within_the_hour(conn: Connection) -> None:
    owner, _ = add_user(conn)
    account = add_account(conn, owner)
    as_owner(conn, owner, account)
    counts = [
        conn.execute(
            text("SELECT account_note_key_submission(:a, :acc)"), {"a": owner, "acc": account}
        ).scalar_one()
        for _ in range(3)
    ]
    assert counts == [1, 2, 3]


def test_deleting_halts_the_account_even_without_a_key(conn: Connection) -> None:
    owner, _ = add_user(conn)
    account = add_account(conn, owner)
    clear_halt(conn, account)
    as_owner(conn, owner, account)
    assert (
        conn.execute(
            text("SELECT account_delete_exchange_key(:a, :acc)"), {"a": owner, "acc": account}
        ).scalar_one()
        == "absent"
    )
    assert halt(conn, account) == (True, "L2", "exchange key removed by the account owner")


# Erasure (TD-07) ----------------------------------------------------------------------------------


def test_erasing_the_owner_removes_the_keys_and_halts_the_accounts(conn: Connection) -> None:
    platform_owner, _ = add_user(conn, "owner")
    target, _ = add_user(conn)
    account = add_account(conn, target)
    clear_halt(conn, account)
    as_owner(conn, target, account)
    conn.execute(text(PUT), {"a": target, "acc": account})
    conn.execute(text("RESET ROLE"))
    sealed_before = conn.execute(
        text("SELECT sealed FROM exchange_keys WHERE account_id = :a"), {"a": account}
    ).scalar_one()
    assert sealed_before is not None  # a backup could hold this copy ...
    act_as(conn, "api_app", platform_owner)
    result = conn.execute(
        text("SELECT result FROM platform_erase_user(:a, :t, :k)"),
        {"a": platform_owner, "t": target, "k": uuid.uuid4()},
    ).scalar_one()
    assert result == "ok"
    assert key_rows(conn, account) == 0
    assert halt(conn, account) == (True, "L2", "account owner erased")
    # ... but the owner's data key, the only key that opens it, is destroyed.
    conn.execute(text("RESET ROLE"))
    destroyed = conn.execute(
        text(
            "SELECT wrapped_dek IS NULL AND destroyed_at IS NOT NULL FROM user_data_keys"
            " WHERE user_id = :u"
        ),
        {"u": target},
    ).scalar_one()
    assert destroyed is True


def test_reapplying_erasures_after_a_restore_removes_restored_keys(conn: Connection) -> None:
    platform_owner, _ = add_user(conn, "owner")
    target, _ = add_user(conn)
    account = add_account(conn, target)
    act_as(conn, "api_app", platform_owner)
    conn.execute(
        text("SELECT result FROM platform_erase_user(:a, :t, :k)"),
        {"a": platform_owner, "t": target, "k": uuid.uuid4()},
    )
    # A restore brings an exchange key row back from before the erasure ...
    conn.execute(text("RESET ROLE"))
    set_local(conn, "app.account_id", account)
    conn.execute(
        text(
            "INSERT INTO exchange_keys (account_id, owner_user_id, venue, key_hint, sealed, nonce,"
            " permissions, checked_at) VALUES (:a, :u, 'binance-spot-testnet', 'abcd',"
            " decode(repeat('ab', 40), 'hex'), decode(repeat('00', 12), 'hex'), '{}', now())"
        ),
        {"a": account, "u": target},
    )
    # ... and the restore runbook's reapply_erasures() removes it again.
    assert conn.execute(text("SELECT reapply_erasures()")).scalar_one() >= 1
    assert key_rows(conn, account) == 0
