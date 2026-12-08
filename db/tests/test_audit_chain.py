"""Migration 0005: the hash-chained audit log, its trigger, backfill and verifier (S2-06).

Most tests run in a transaction that is rolled back, as the owner role that ``DATABASE_URL`` names
(a superuser in CI and compose). Tamper tests change rows as that superuser inside the transaction
and run the verifier on the same connection, so the shared chain is never left broken. The
migration and concurrency tests commit, then leave a valid chain behind.
"""

from __future__ import annotations

import hashlib
import json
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

from tradeapi.audit.verify import GENESIS, Broken, Intact, main, verify

URL = os.environ.get("DATABASE_URL")
if not URL:
    if os.environ.get("REQUIRE_DB") == "1":
        raise RuntimeError("REQUIRE_DB=1 but DATABASE_URL is not set")
    pytest.skip("DATABASE_URL not set; database tests run in CI", allow_module_level=True)

ALEMBIC_INI = os.path.join(os.path.dirname(os.path.dirname(__file__)), "alembic.ini")
RECORD = "SELECT record_auth_event(:u, :action, CAST(:details AS jsonb))"
DENIED = "permission denied"


def alembic_config() -> Config:
    return Config(ALEMBIC_INI)


@pytest.fixture
def conn() -> Iterator[Connection]:
    assert URL is not None
    engine = create_engine(URL)
    with engine.connect() as connection:
        transaction = connection.begin()
        yield connection
        transaction.rollback()
    engine.dispose()


def scalar(conn: Connection, sql: str, **params: object) -> object:
    return conn.execute(text(sql), params).scalar_one()


def raises(conn: Connection, match: str, sql: str, **params: object) -> None:
    savepoint = conn.begin_nested()
    with pytest.raises(DBAPIError, match=match):
        conn.execute(text(sql), params)
    savepoint.rollback()


def act_as(conn: Connection, role: str, **values: str) -> None:
    conn.execute(text("RESET ROLE"))
    for name in ("account_id", "user_id", "scope"):
        conn.execute(
            text("SELECT set_config(:k, :v, true)"), {"k": f"app.{name}", "v": values.get(name, "")}
        )
    conn.execute(text(f'SET LOCAL ROLE "{role}"'))


def owner(conn: Connection) -> None:
    conn.execute(text("RESET ROLE"))


def new_user(conn: Connection) -> str:
    return str(
        scalar(
            conn,
            "INSERT INTO users (email_hash, email_ct, email_nonce, password_hash)"
            " VALUES (encode(sha256(convert_to(:e, 'UTF8')), 'hex'),"
            " decode('01', 'hex'), decode(repeat('00', 12), 'hex'),"
            " 'not-a-real-hash') RETURNING id",
            e=f"{uuid.uuid4().hex}@example.invalid",
        )
    )


def insert_platform(conn: Connection, n: int, action: str = "test.event") -> list[int]:
    """n platform rows as trading_app; returns their chain_seq values."""
    act_as(conn, "trading_app", scope="platform")
    for i in range(n):
        conn.execute(
            text("INSERT INTO audit_log (actor, action, details) VALUES ('engine', :a, :d)"),
            {"a": action, "d": json.dumps({"i": i, "note": "x"})},
        )
    owner(conn)
    rows = conn.execute(
        text("SELECT chain_seq FROM audit_log WHERE action = :a ORDER BY chain_seq"), {"a": action}
    )
    return [int(r) for r in rows.scalars()]


def head(conn: Connection) -> tuple[int, bytes]:
    seq, digest = conn.execute(text("SELECT seq, hash FROM audit_chain_head")).one()
    return int(seq), bytes(digest)


# The chain is built by the database --------------------------------------------------------------


def test_the_current_chain_verifies(conn: Connection) -> None:
    result = verify(conn)
    assert isinstance(result, Intact), result
    assert result.rows >= 1  # at least the genesis row


def test_inserts_by_both_writers_chain_and_verify(conn: Connection) -> None:
    user = new_user(conn)
    before, _ = head(conn)
    seqs = insert_platform(conn, 5)
    act_as(conn, "api_app", user_id=user)
    for _ in range(5):
        conn.execute(text(RECORD), {"u": user, "action": "auth.login.success", "details": "{}"})
    owner(conn)
    assert seqs == list(range(before + 1, before + 6))
    assert head(conn)[0] == before + 10
    assert verify(conn) == Intact(before + 10)


def test_the_hash_is_sha256_of_prev_hash_and_the_canonical_row(conn: Connection) -> None:
    (seq,) = insert_platform(conn, 1)
    prev, stored, canonical, prior = conn.execute(
        text(
            "SELECT a.prev_hash, a.hash, audit_canonical(a.chain_seq, a.id, a.occurred_at,"
            " a.actor, a.action, a.actor_user_id, a.account_id, a.details),"
            " (SELECT p.hash FROM audit_log p WHERE p.chain_seq = a.chain_seq - 1)"
            " FROM audit_log a WHERE a.chain_seq = :s"
        ),
        {"s": seq},
    ).one()
    assert bytes(prev) == (bytes(prior) if prior is not None else GENESIS)
    assert bytes(stored) == hashlib.sha256(bytes(prev) + str(canonical).encode()).digest()
    fields = json.loads(str(canonical))
    assert fields[0] == seq and fields[3:5] == ["engine", "test.event"]
    assert fields[2].endswith("Z") and len(fields[2]) == len("2026-12-07T10:00:00.000000Z")


def test_the_canonical_form_covers_every_column(conn: Connection) -> None:
    base = (
        "SELECT audit_canonical(1, 2, '2026-12-07 10:00:00+00', 'a', 'b',"
        " '00000000-0000-0000-0000-000000000001', '00000000-0000-0000-0000-000000000002',"
        " '{\"k\": 1}')"
    )
    reference = scalar(conn, base)
    assert reference == (
        '[1, 2, "2026-12-07T10:00:00.000000Z", "a", "b",'
        ' "00000000-0000-0000-0000-000000000001", "00000000-0000-0000-0000-000000000002",'
        ' {"k": 1}]'
    )
    variants = [
        base.replace("(1, 2,", "(9, 2,"),
        base.replace("1, 2,", "1, 3,"),
        base.replace("10:00:00+00", "10:00:00.000001+00"),
        base.replace("'a', 'b'", "'z', 'b'"),
        base.replace("'a', 'b'", "'a', 'z'"),
        base.replace("0001'", "0003'"),
        base.replace("0002'", "0004'"),
        base.replace('{"k": 1}', '{"k": 2}'),
    ]
    for sql in variants:
        assert scalar(conn, sql) != reference, sql


def test_the_time_is_rendered_in_utc_whatever_the_session_zone(conn: Connection) -> None:
    sql = "SELECT audit_canonical(1, 1, '2026-12-07 10:00:00+03', 'a', 'b', NULL, NULL, '{}')"
    conn.execute(text("SET LOCAL TIME ZONE 'America/New_York'"))
    in_new_york = scalar(conn, sql)
    conn.execute(text("SET LOCAL TIME ZONE 'Africa/Nairobi'"))
    assert scalar(conn, sql) == in_new_york
    assert '"2026-12-07T07:00:00.000000Z"' in str(in_new_york)


@pytest.mark.parametrize(
    "statement",
    [
        "INSERT INTO audit_log (actor, action, chain_seq) VALUES ('x', 'y', 1)",
        "INSERT INTO audit_log (actor, action, prev_hash) VALUES ('x', 'y', '\\x00'::bytea)",
        "INSERT INTO audit_log (actor, action, hash) VALUES ('x', 'y', '\\x00'::bytea)",
    ],
)
def test_a_supplied_chain_column_is_refused(conn: Connection, statement: str) -> None:
    act_as(conn, "trading_app", scope="platform")
    raises(conn, "set by the database", statement)


@pytest.mark.parametrize(
    "details",
    ['{"amount": 1.5}', '{"a": {"b": [1, 2.25]}}', "[0.1]", '{"x": 1e-3}'],
)
def test_details_with_a_float_are_refused(conn: Connection, details: str) -> None:
    act_as(conn, "trading_app", scope="platform")
    raises(
        conn,
        "non-integer number",
        "INSERT INTO audit_log (actor, action, details) VALUES ('x', 'y', CAST(:d AS jsonb))",
        d=details,
    )


def test_integers_strings_and_money_as_text_are_accepted(conn: Connection) -> None:
    act_as(conn, "trading_app", scope="platform")
    conn.execute(
        text("INSERT INTO audit_log (actor, action, details) VALUES ('x', 'y', CAST(:d AS jsonb))"),
        {"d": '{"n": 3, "big": 12345678901234567890, "amount": "1.50", "ok": true, "z": null}'},
    )
    owner(conn)
    assert isinstance(verify(conn), Intact)


# Grants ------------------------------------------------------------------------------------------


@pytest.mark.parametrize("role", ["api_app", "trading_app"])
@pytest.mark.parametrize(
    "statement",
    [
        "UPDATE audit_log SET action = action",
        "DELETE FROM audit_log",
        "SELECT * FROM audit_chain_head",
        "UPDATE audit_chain_head SET seq = seq",
        "DELETE FROM audit_chain_head",
        "INSERT INTO audit_chain_head (seq, hash) VALUES (0, '\\x00')",
    ],
)
def test_application_roles_cannot_change_history_or_touch_the_head(
    conn: Connection, role: str, statement: str
) -> None:
    act_as(conn, role, scope="platform")
    raises(conn, DENIED, statement)


def test_the_head_table_has_no_grants_and_the_trigger_is_security_definer(
    conn: Connection,
) -> None:
    grants = conn.execute(
        text(
            "SELECT grantee FROM information_schema.role_table_grants"
            " WHERE table_name = 'audit_chain_head'"
            " AND grantee <> (SELECT pg_get_userbyid(relowner) FROM pg_class"
            "                 WHERE oid = 'audit_chain_head'::regclass)"
        )
    ).all()
    assert grants == []
    definer, config = conn.execute(
        text("SELECT prosecdef, proconfig FROM pg_proc WHERE proname = 'audit_chain'")
    ).one()
    assert definer is True
    assert config == ["search_path=pg_catalog, public"]


# record_auth_event and actor_user_id integrity ---------------------------------------------------


def test_record_auth_event_refuses_an_unknown_actor(conn: Connection) -> None:
    act_as(conn, "api_app")
    raises(conn, "foreign key", RECORD, u=str(uuid.uuid4()), action="auth.logout", details="{}")


def test_record_auth_event_refuses_an_actor_other_than_the_session_user(conn: Connection) -> None:
    alice, bob = new_user(conn), new_user(conn)
    act_as(conn, "api_app", user_id=alice)
    raises(conn, "must be the session user", RECORD, u=bob, action="auth.logout", details="{}")
    conn.execute(text(RECORD), {"u": alice, "action": "auth.logout", "details": "{}"})
    conn.execute(text(RECORD), {"u": None, "action": "auth.login.failure", "details": "{}"})


def test_record_auth_event_without_a_session_user_accepts_a_known_actor(conn: Connection) -> None:
    alice = new_user(conn)
    act_as(conn, "api_app")  # login runs before a session exists
    conn.execute(text(RECORD), {"u": alice, "action": "auth.login.failure", "details": "{}"})


def test_a_direct_insert_with_an_unknown_actor_is_refused(conn: Connection) -> None:
    act_as(conn, "trading_app", scope="platform")
    raises(
        conn,
        "foreign key",
        "INSERT INTO audit_log (actor, action, actor_user_id) VALUES ('x', 'y', :u)",
        u=str(uuid.uuid4()),
    )


def test_a_failed_insert_leaves_the_head_unchanged(conn: Connection) -> None:
    before = head(conn)
    act_as(conn, "trading_app", scope="platform")
    raises(
        conn,
        "foreign key",
        "INSERT INTO audit_log (actor, action, actor_user_id) VALUES ('x', 'y', :u)",
        u=str(uuid.uuid4()),
    )
    owner(conn)
    assert head(conn) == before
    assert isinstance(verify(conn), Intact)


# Tampering as the superuser is detected at the right row -----------------------------------------


@pytest.fixture
def chained(conn: Connection) -> list[int]:
    seqs = insert_platform(conn, 6, action=f"tamper.{secrets.token_hex(4)}")
    assert isinstance(verify(conn), Intact)
    return seqs


def tamper(conn: Connection, sql: str, **params: object) -> None:
    owner(conn)
    conn.execute(text("SELECT set_config('app.scope', 'platform', true)"))
    conn.execute(text(sql), params)


def test_an_edited_details_is_detected(conn: Connection, chained: list[int]) -> None:
    tamper(conn, "UPDATE audit_log SET details = '{\"i\": 99}' WHERE chain_seq = :s", s=chained[2])
    assert verify(conn) == Broken(chained[2], "edited")


def test_an_edited_actor_user_id_is_detected(conn: Connection, chained: list[int]) -> None:
    user = new_user(conn)
    tamper(
        conn, "UPDATE audit_log SET actor_user_id = :u WHERE chain_seq = :s", u=user, s=chained[1]
    )
    assert verify(conn) == Broken(chained[1], "edited")


def test_an_edited_row_with_a_recomputed_hash_breaks_the_next_link(
    conn: Connection, chained: list[int]
) -> None:
    target = chained[2]
    tamper(
        conn,
        "UPDATE audit_log SET action = 'forged', hash = sha256(prev_hash || convert_to("
        " audit_canonical(chain_seq, id, occurred_at, actor, 'forged', actor_user_id, account_id,"
        " details), 'UTF8')) WHERE chain_seq = :s",
        s=target,
    )
    assert verify(conn) == Broken(target + 1, "reordered")


def test_a_deleted_middle_row_is_detected(conn: Connection, chained: list[int]) -> None:
    tamper(conn, "DELETE FROM audit_log WHERE chain_seq = :s", s=chained[3])
    assert verify(conn) == Broken(chained[3], "missing")


def test_a_deleted_last_row_is_a_head_mismatch(conn: Connection, chained: list[int]) -> None:
    tamper(conn, "DELETE FROM audit_log WHERE chain_seq = :s", s=chained[-1])
    assert verify(conn) == Broken(chained[-1], "head_mismatch")


def test_swapped_chain_seq_is_detected(conn: Connection, chained: list[int]) -> None:
    a, b = chained[1], chained[4]
    tamper(
        conn,
        "UPDATE audit_log SET chain_seq = CASE chain_seq WHEN :a THEN -1 ELSE chain_seq END"
        " WHERE chain_seq = :a",
        a=a,
    )
    tamper(conn, "UPDATE audit_log SET chain_seq = :a WHERE chain_seq = :b", a=a, b=b)
    tamper(conn, "UPDATE audit_log SET chain_seq = :b WHERE chain_seq = -1", b=b)
    assert verify(conn) == Broken(a, "reordered")


def test_a_moved_head_is_detected(conn: Connection, chained: list[int]) -> None:
    tamper(conn, "UPDATE audit_chain_head SET hash = sha256('x')")
    assert verify(conn) == Broken(chained[-1], "head_mismatch")


# Concurrency (commits; leaves a valid chain) -----------------------------------------------------


def test_fifty_parallel_inserts_keep_a_linear_chain() -> None:
    assert URL is not None
    engine = create_engine(URL, pool_size=10, max_overflow=45)
    action = f"concurrency.{secrets.token_hex(4)}"
    errors: list[BaseException] = []
    start = threading.Barrier(50)

    def writer(i: int) -> None:
        try:
            with engine.begin() as c:
                c.execute(text("SELECT set_config('app.scope', 'platform', true)"))
                c.execute(text("SET LOCAL ROLE trading_app"))
                start.wait(timeout=60)
                c.execute(
                    text("INSERT INTO audit_log (actor, action, details) VALUES ('w', :a, :d)"),
                    {"a": action, "d": json.dumps({"i": i})},
                )
        except BaseException as exc:  # collected and asserted below
            errors.append(exc)

    threads = [threading.Thread(target=writer, args=(i,)) for i in range(50)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=120)
    try:
        assert errors == []
        with engine.connect() as c:
            seqs = [
                int(s)
                for s in c.execute(
                    text("SELECT chain_seq FROM audit_log WHERE action = :a ORDER BY chain_seq"),
                    {"a": action},
                ).scalars()
            ]
            assert len(seqs) == 50
            result = verify(c)
            assert isinstance(result, Intact), result
            assert result.rows >= seqs[-1]
    finally:
        engine.dispose()


# Migration: backfill, genesis and abort (commits; restores head) --------------------------------


def owner_run(sql: str, **params: object) -> list[tuple[object, ...]]:
    assert URL is not None
    engine = create_engine(URL)
    with engine.begin() as c:
        c.execute(text("SELECT set_config('app.scope', 'platform', true)"))
        result = c.execute(text(sql), params)
        rows = [tuple(r) for r in result] if result.returns_rows else []
    engine.dispose()
    return rows


def test_upgrade_backfills_existing_rows_then_writes_genesis() -> None:
    command.downgrade(alembic_config(), "0004")
    try:
        owner_run(
            "INSERT INTO audit_log (actor, action) VALUES ('pre', 'pre.one'), ('pre', 'pre.two')"
        )
        ((count_value, first, last),) = owner_run(
            "SELECT count(*), min(id), max(id) FROM audit_log"
        )
        count = int(str(count_value))
        command.upgrade(alembic_config(), "head")
        rows = owner_run(
            "SELECT chain_seq, action, details FROM audit_log ORDER BY chain_seq DESC LIMIT 3"
        )
        assert rows[0][1] == "audit.chain.genesis"
        assert rows[0][0] == count + 1
        assert rows[0][2] == {"backfilled_rows": count, "first_id": first, "last_id": last}
        assert [r[1] for r in rows[1:]] == ["pre.two", "pre.one"]
        ordered = owner_run(
            "SELECT id FROM audit_log WHERE chain_seq <= :n ORDER BY chain_seq", n=count
        )
        ids = [int(str(r[0])) for r in ordered]
        assert ids == sorted(ids)  # chained in id order
        assert main([]) == 0
    finally:
        command.upgrade(alembic_config(), "head")


def test_upgrade_aborts_on_a_dangling_actor_user_id() -> None:
    command.downgrade(alembic_config(), "0004")
    try:
        owner_run(
            "INSERT INTO audit_log (actor, action, actor_user_id) VALUES ('pre', 'dangling', :u)",
            u=str(uuid.uuid4()),
        )
        with pytest.raises(DBAPIError, match=r"1 row\(s\) whose actor_user_id matches no user"):
            command.upgrade(alembic_config(), "head")
        # Nothing changed: still at 0004, no chain columns.
        assert owner_run("SELECT version_num FROM alembic_version") == [("0004",)]
        columns = owner_run(
            "SELECT column_name FROM information_schema.columns"
            " WHERE table_name = 'audit_log' AND column_name = 'chain_seq'"
        )
        assert columns == []
    finally:
        owner_run("DELETE FROM audit_log WHERE action = 'dangling'")
        command.upgrade(alembic_config(), "head")


def test_the_cli_exit_codes(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main([]) == 0
    assert "audit chain intact:" in capsys.readouterr().out
    monkeypatch.delenv("DATABASE_URL")
    assert main([]) == 2
    monkeypatch.setenv(
        "DATABASE_URL", "postgresql+psycopg://nobody:placeholder-pw@127.0.0.1:1/none"
    )
    assert main([]) == 2
    err = capsys.readouterr().err
    assert "placeholder-pw" not in err and "cannot read the chain" in err


# TD-06: a held chain head makes a writer with lock_timeout fail fast, not hang -------------------


def test_a_writer_with_lock_timeout_fails_fast_while_the_head_is_held() -> None:
    import time  # noqa: PLC0415

    assert URL is not None
    engine = create_engine(URL)
    try:
        with engine.connect() as holder, engine.connect() as writer:
            held = holder.begin()
            holder.execute(text("SELECT seq FROM audit_chain_head FOR UPDATE"))
            tx = writer.begin()
            writer.execute(text("SELECT set_config('app.scope', 'platform', true)"))
            writer.execute(text("SET LOCAL lock_timeout = '2s'"))
            started = time.monotonic()
            with pytest.raises(DBAPIError) as raised:
                writer.execute(text("INSERT INTO audit_log (actor, action) VALUES ('td06', 'x')"))
            elapsed = time.monotonic() - started
            tx.rollback()
            held.rollback()
        assert getattr(raised.value.orig, "sqlstate", None) == "55P03"
        assert 1.5 <= elapsed < 3.5
        with engine.connect() as conn:
            assert isinstance(verify(conn), Intact)
    finally:
        engine.dispose()
