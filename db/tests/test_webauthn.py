"""Migration 0006: WebAuthn keys and step-up challenges (S2-05, decision A39).

Transactions are rolled back, except the concurrency and migration tests, which clean up.
"""

from __future__ import annotations

import os
import secrets
import threading
import uuid
from collections.abc import Iterator

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import Connection, create_engine, text
from sqlalchemy.exc import DBAPIError

URL = os.environ.get("DATABASE_URL")
if not URL:
    if os.environ.get("REQUIRE_DB") == "1":
        raise RuntimeError("REQUIRE_DB=1 but DATABASE_URL is not set")
    pytest.skip("DATABASE_URL not set; database tests run in CI", allow_module_level=True)

ALEMBIC_INI = os.path.join(os.path.dirname(os.path.dirname(__file__)), "alembic.ini")
DENIED = "permission denied"
RLS = "row-level security"
CREDENTIAL = (
    "INSERT INTO webauthn_credentials (credential_id, user_id, public_key, label,"
    " backup_eligible, backup_state) VALUES (:c, :u, :k, :l, false, false)"
)
CHALLENGE = (
    "INSERT INTO webauthn_challenges (id, user_id, session_id_hash, account_id, purpose, action,"
    " payload_hash, challenge, expires_at)"
    " VALUES (:id, :u, :s, NULL, 'assert', 'owner.ping', :p, :ch, now() + interval '120 seconds')"
)
CONSUME = (
    "UPDATE webauthn_challenges SET used_at = now()"
    " WHERE id = :id AND used_at IS NULL AND expires_at > now() RETURNING challenge"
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


def new_user(conn: Connection) -> str:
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


def raises(conn: Connection, match: str, sql: str, **params: object) -> None:
    savepoint = conn.begin_nested()
    with pytest.raises(DBAPIError, match=match):
        conn.execute(text(sql), params)
    savepoint.rollback()


def add_key(conn: Connection, user: str, label: str = "primary") -> bytes:
    credential_id = secrets.token_bytes(32)
    act_as(conn, "api_app", user)
    conn.execute(
        text(CREDENTIAL),
        {"c": credential_id, "u": user, "k": secrets.token_bytes(77), "l": label},
    )
    return credential_id


def add_challenge(conn: Connection, user: str) -> str:
    challenge_id = str(uuid.uuid4())
    act_as(conn, "api_app", user)
    conn.execute(
        text(CHALLENGE),
        {
            "id": challenge_id,
            "u": user,
            "s": secrets.token_hex(32),
            "p": secrets.token_bytes(32),
            "ch": secrets.token_bytes(32),
        },
    )
    return challenge_id


# Row-level security: one user never sees or changes another's rows ------------------------------


def test_both_tables_force_rls_with_one_policy(conn: Connection) -> None:
    rows = conn.execute(
        text(
            "SELECT c.relname, c.relrowsecurity, c.relforcerowsecurity,"
            " (SELECT count(*) FROM pg_policy p WHERE p.polrelid = c.oid)"
            " FROM pg_class c WHERE c.relname IN ('webauthn_credentials', 'webauthn_challenges')"
            " ORDER BY 1"
        )
    ).all()
    assert [tuple(r) for r in rows] == [
        ("webauthn_challenges", True, True, 1),
        ("webauthn_credentials", True, True, 1),
    ]


def test_a_user_sees_only_their_own_keys_and_challenges(conn: Connection) -> None:
    alice, bob = new_user(conn), new_user(conn)
    add_key(conn, alice)
    add_key(conn, bob)
    add_challenge(conn, alice)
    add_challenge(conn, bob)
    act_as(conn, "api_app", alice)
    owners = conn.execute(text("SELECT DISTINCT user_id::text FROM webauthn_credentials"))
    assert list(owners.scalars()) == [alice]
    owners = conn.execute(text("SELECT DISTINCT user_id::text FROM webauthn_challenges"))
    assert list(owners.scalars()) == [alice]


def test_without_app_user_id_nothing_is_visible(conn: Connection) -> None:
    alice = new_user(conn)
    add_key(conn, alice)
    add_challenge(conn, alice)
    act_as(conn, "api_app")
    assert conn.execute(text("SELECT count(*) FROM webauthn_credentials")).scalar_one() == 0
    assert conn.execute(text("SELECT count(*) FROM webauthn_challenges")).scalar_one() == 0


def test_a_user_cannot_update_another_users_key_or_challenge(conn: Connection) -> None:
    alice, bob = new_user(conn), new_user(conn)
    key = add_key(conn, bob)
    challenge = add_challenge(conn, bob)
    act_as(conn, "api_app", alice)
    revoked = conn.execute(
        text(
            "UPDATE webauthn_credentials SET revoked_at = now(), revoked_reason = 'user'"
            " WHERE credential_id = :c"
        ),
        {"c": key},
    )
    assert revoked.rowcount == 0
    assert conn.execute(text(CONSUME), {"id": challenge}).first() is None


def test_a_user_cannot_insert_for_another_user(conn: Connection) -> None:
    alice, bob = new_user(conn), new_user(conn)
    act_as(conn, "api_app", alice)
    raises(
        conn,
        RLS,
        CREDENTIAL,
        c=secrets.token_bytes(32),
        u=bob,
        k=secrets.token_bytes(77),
        l="primary",
    )
    raises(
        conn,
        RLS,
        CHALLENGE,
        id=str(uuid.uuid4()),
        u=bob,
        s=secrets.token_hex(32),
        p=secrets.token_bytes(32),
        ch=secrets.token_bytes(32),
    )


# Grants ------------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "statement",
    [
        "UPDATE webauthn_credentials SET public_key = '\\x00'",
        "UPDATE webauthn_credentials SET credential_id = '\\x00'",
        "UPDATE webauthn_credentials SET user_id = gen_random_uuid()",
        "DELETE FROM webauthn_credentials",
        "UPDATE webauthn_challenges SET challenge = '\\x00'",
        "UPDATE webauthn_challenges SET payload_hash = '\\x00'",
        "DELETE FROM webauthn_challenges",
    ],
)
def test_api_app_cannot_rewrite_keys_or_challenges(conn: Connection, statement: str) -> None:
    alice = new_user(conn)
    act_as(conn, "api_app", alice)
    raises(conn, DENIED, statement)


@pytest.mark.parametrize(
    "statement",
    [
        "SELECT count(*) FROM webauthn_credentials",
        "SELECT count(*) FROM webauthn_challenges",
        "INSERT INTO webauthn_challenges (user_id, session_id_hash, purpose, action, payload_hash,"
        " challenge, expires_at) VALUES (gen_random_uuid(), 'x', 'assert', 'a', '\\x00', '\\x00',"
        " now())",
    ],
)
def test_trading_app_has_nothing_on_the_webauthn_tables(conn: Connection, statement: str) -> None:
    act_as(conn, "trading_app", str(uuid.uuid4()))
    raises(conn, DENIED, statement)


def test_api_app_may_update_only_the_allowed_columns(conn: Connection) -> None:
    alice = new_user(conn)
    key = add_key(conn, alice)
    act_as(conn, "api_app", alice)
    updated = conn.execute(
        text(
            "UPDATE webauthn_credentials SET sign_count = 5, last_used_at = now(),"
            " backup_state = true, revoked_at = now(), revoked_reason = 'user'"
            " WHERE credential_id = :c"
        ),
        {"c": key},
    )
    assert updated.rowcount == 1


# Constraints -------------------------------------------------------------------------------------


def test_labels_are_unique_among_active_keys_only(conn: Connection) -> None:
    alice = new_user(conn)
    first = add_key(conn, alice, "backup")
    raises(
        conn,
        "webauthn_credentials_active_label",
        CREDENTIAL,
        c=secrets.token_bytes(32),
        u=alice,
        k=secrets.token_bytes(77),
        l="backup",
    )
    conn.execute(
        text(
            "UPDATE webauthn_credentials SET revoked_at = now(), revoked_reason = 'user'"
            " WHERE credential_id = :c"
        ),
        {"c": first},
    )
    add_key(conn, alice, "backup")  # the revoked key's label is free again


@pytest.mark.parametrize(
    ("column", "value", "match"),
    [
        ("label", "", "check"),
        ("label", "x" * 41, "check"),
        ("credential_id", b"short", "webauthn_credentials_id_length_check"),
    ],
)
def test_credential_constraints(conn: Connection, column: str, value: object, match: str) -> None:
    alice = new_user(conn)
    act_as(conn, "api_app", alice)
    params: dict[str, object] = {
        "c": secrets.token_bytes(32),
        "u": alice,
        "k": secrets.token_bytes(77),
        "l": "primary",
    }
    params[{"label": "l", "credential_id": "c"}[column]] = value
    raises(conn, match, CREDENTIAL, **params)


def test_revocation_needs_both_columns(conn: Connection) -> None:
    alice = new_user(conn)
    key = add_key(conn, alice)
    raises(
        conn,
        "webauthn_credentials_revocation_check",
        "UPDATE webauthn_credentials SET revoked_at = now() WHERE credential_id = :c",
        c=key,
    )
    raises(
        conn,
        "revoked_reason_check",
        "UPDATE webauthn_credentials SET revoked_at = now(), revoked_reason = 'lost'"
        " WHERE credential_id = :c",
        c=key,
    )


def test_a_challenge_lives_at_most_120_seconds(conn: Connection) -> None:
    alice = new_user(conn)
    act_as(conn, "api_app", alice)
    raises(
        conn,
        "check",
        CHALLENGE.replace("120 seconds", "121 seconds"),
        id=str(uuid.uuid4()),
        u=alice,
        s=secrets.token_hex(32),
        p=secrets.token_bytes(32),
        ch=secrets.token_bytes(32),
    )


@pytest.mark.parametrize(
    ("name", "value"),
    [("p", b"\x00" * 31), ("ch", b"\x00" * 33), ("s", "not-a-hash")],
)
def test_challenge_sizes_are_enforced(conn: Connection, name: str, value: object) -> None:
    alice = new_user(conn)
    act_as(conn, "api_app", alice)
    params: dict[str, object] = {
        "id": str(uuid.uuid4()),
        "u": alice,
        "s": secrets.token_hex(32),
        "p": secrets.token_bytes(32),
        "ch": secrets.token_bytes(32),
    }
    params[name] = value
    raises(conn, "check", CHALLENGE, **params)


def test_a_challenge_is_consumed_once(conn: Connection) -> None:
    alice = new_user(conn)
    challenge = add_challenge(conn, alice)
    act_as(conn, "api_app", alice)
    assert conn.execute(text(CONSUME), {"id": challenge}).first() is not None
    assert conn.execute(text(CONSUME), {"id": challenge}).first() is None


def test_an_expired_challenge_cannot_be_consumed(conn: Connection) -> None:
    alice = new_user(conn)
    challenge = add_challenge(conn, alice)
    conn.execute(text("RESET ROLE"))
    conn.execute(
        text(
            "UPDATE webauthn_challenges SET created_at = now() - interval '3 minutes',"
            " expires_at = now() - interval '1 minute' WHERE id = :id"
        ),
        {"id": challenge},
    )
    act_as(conn, "api_app", alice)
    assert conn.execute(text(CONSUME), {"id": challenge}).first() is None


# Concurrency (commits; cleans up) ---------------------------------------------------------------


def test_two_concurrent_consumers_exactly_one_wins() -> None:
    assert URL is not None
    engine = create_engine(URL, pool_size=4)
    challenge = str(uuid.uuid4())
    with engine.begin() as setup:
        alice = new_user(setup)
        act_as(setup, "api_app", alice)
        setup.execute(
            text(CHALLENGE),
            {
                "id": challenge,
                "u": alice,
                "s": secrets.token_hex(32),
                "p": secrets.token_bytes(32),
                "ch": secrets.token_bytes(32),
            },
        )
    wins: list[bool] = []
    start = threading.Barrier(2)

    def consume() -> None:
        with engine.begin() as c:
            act_as(c, "api_app", alice)
            start.wait(timeout=30)
            wins.append(c.execute(text(CONSUME), {"id": challenge}).first() is not None)

    threads = [threading.Thread(target=consume) for _ in range(2)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=60)
    try:
        assert sorted(wins) == [False, True]
    finally:
        with engine.begin() as c:
            c.execute(text("DELETE FROM webauthn_challenges WHERE id = :id"), {"id": challenge})
        engine.dispose()


# Migration: the upgrade refuses existing rows (cleans up) ---------------------------------------


def test_upgrade_aborts_if_webauthn_credentials_has_rows() -> None:
    assert URL is not None
    config = Config(ALEMBIC_INI)
    command.downgrade(config, "0005")
    engine = create_engine(URL)
    try:
        with engine.begin() as c:
            # At 0005 users still has the plain email column (0009 replaces it, TD-07).
            user = c.execute(
                text(
                    "INSERT INTO users (email, password_hash) VALUES (:e, 'not-a-real-hash')"
                    " RETURNING id"
                ),
                {"e": f"{uuid.uuid4().hex}@example.invalid"},
            ).scalar_one()
            c.execute(
                text(
                    "INSERT INTO webauthn_credentials (credential_id, user_id, public_key)"
                    " VALUES (:c, :u, '\\x00')"
                ),
                {"c": secrets.token_bytes(32), "u": user},
            )
        with pytest.raises(DBAPIError, match=r"has 1 row\(s\); this migration expects none"):
            command.upgrade(config, "head")
        with engine.connect() as c:
            assert c.execute(text("SELECT version_num FROM alembic_version")).scalar_one() == "0005"
    finally:
        with engine.begin() as c:
            c.execute(text("DELETE FROM webauthn_credentials"))
        engine.dispose()
        command.upgrade(config, "head")
