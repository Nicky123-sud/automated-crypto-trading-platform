"""S7-04 Part A: the tamper drill against PostgreSQL, with anchors kept outside the database.

As in ``test_audit_chain.py``, every test runs in a transaction that is rolled back, as the owner
role ``DATABASE_URL`` names (a superuser in CI and compose), so the shared chain is never left
broken. Anchor files go to pytest's temporary directory, outside the repository.
"""

from __future__ import annotations

import hashlib
import json
import os
import secrets
from collections.abc import Iterator
from pathlib import Path

import pytest
from sqlalchemy import Connection, create_engine, text

from tradeapi.audit.anchor import append, take
from tradeapi.audit.verify import Anchor, Broken, Intact, main, read_anchors, verify

URL = os.environ.get("DATABASE_URL")
if not URL:
    if os.environ.get("REQUIRE_DB") == "1":
        raise RuntimeError("REQUIRE_DB=1 but DATABASE_URL is not set")
    pytest.skip("DATABASE_URL not set; database tests run in CI", allow_module_level=True)


@pytest.fixture
def conn() -> Iterator[Connection]:
    assert URL is not None
    engine = create_engine(URL)
    with engine.connect() as connection:
        transaction = connection.begin()
        yield connection
        transaction.rollback()
    engine.dispose()


def superuser(conn: Connection) -> None:
    conn.execute(text("RESET ROLE"))
    conn.execute(text("SELECT set_config('app.scope', 'platform', true)"))


def write_rows(conn: Connection, n: int) -> list[int]:
    """n platform rows written the normal way (trading_app; the trigger chains them)."""
    action = f"drill.{secrets.token_hex(4)}"
    conn.execute(text("RESET ROLE"))
    conn.execute(text("SELECT set_config('app.scope', 'platform', true)"))
    conn.execute(text('SET LOCAL ROLE "trading_app"'))
    for i in range(n):
        conn.execute(
            text("INSERT INTO audit_log (actor, action, details) VALUES ('engine', :a, :d)"),
            {"a": action, "d": json.dumps({"i": i})},
        )
    superuser(conn)
    seqs = conn.execute(
        text("SELECT chain_seq FROM audit_log WHERE action = :a ORDER BY chain_seq"), {"a": action}
    )
    return [int(s) for s in seqs.scalars()]


def anchor_now(conn: Connection, path: Path) -> Anchor:
    anchors = read_anchors(path) if path.exists() else []
    taken = take(conn, anchors)
    assert isinstance(taken, Anchor), taken
    append(path, taken)
    return taken


def recompute_from(conn: Connection, start: int) -> None:
    """As a superuser: rehash every row from ``start`` on and move the head (the S2-06 gap)."""
    previous = bytes(
        conn.execute(
            text("SELECT hash FROM audit_log WHERE chain_seq = :s"), {"s": start - 1}
        ).scalar_one()
    )
    rows = conn.execute(
        text(
            "SELECT chain_seq, audit_canonical(chain_seq, id, occurred_at, actor, action,"
            " actor_user_id, account_id, details) FROM audit_log WHERE chain_seq >= :s"
            " ORDER BY chain_seq"
        ),
        {"s": start},
    ).all()
    last = start - 1
    for seq, canonical in rows:
        digest = hashlib.sha256(previous + str(canonical).encode("utf-8")).digest()
        conn.execute(
            text("UPDATE audit_log SET prev_hash = :p, hash = :h WHERE chain_seq = :s"),
            {"p": previous, "h": digest, "s": seq},
        )
        previous, last = digest, int(seq)
    conn.execute(
        text("UPDATE audit_chain_head SET seq = :s, hash = :h WHERE id = 1"),
        {"s": last, "h": previous},
    )


def test_the_drill_an_edit_with_a_recomputed_chain_is_caught_only_by_the_anchor(
    conn: Connection, tmp_path: Path
) -> None:
    anchors_file = tmp_path / "anchors.jsonl"
    seqs = write_rows(conn, 6)
    taken = anchor_now(conn, anchors_file)
    assert taken.chain_seq == seqs[-1]
    later = write_rows(conn, 2)  # the chain keeps growing after the anchor

    target = seqs[2]
    superuser(conn)
    conn.execute(
        text("UPDATE audit_log SET details = '{\"i\": 99}' WHERE chain_seq = :s"), {"s": target}
    )
    recompute_from(conn, target)

    # S2-06 alone cannot see it: every link and the head are consistent again.
    assert verify(conn) == Intact(later[-1])
    # The anchor taken before the edit can.
    assert verify(conn, read_anchors(anchors_file)) == Broken(taken.chain_seq, "anchor_mismatch")
    # And the writer refuses to anchor the forged chain.
    assert take(conn, read_anchors(anchors_file)) == Broken(taken.chain_seq, "anchor_mismatch")


def test_an_untouched_chain_matches_its_anchors(conn: Connection, tmp_path: Path) -> None:
    anchors_file = tmp_path / "anchors.jsonl"
    write_rows(conn, 3)
    first = anchor_now(conn, anchors_file)
    more = write_rows(conn, 3)
    second = anchor_now(conn, anchors_file)
    assert second.chain_seq == more[-1] > first.chain_seq
    assert read_anchors(anchors_file) == [first, second]
    assert verify(conn, read_anchors(anchors_file)) == Intact(more[-1])


def test_a_deleted_tail_is_beyond_the_head(conn: Connection, tmp_path: Path) -> None:
    anchors_file = tmp_path / "anchors.jsonl"
    seqs = write_rows(conn, 5)
    taken = anchor_now(conn, anchors_file)
    superuser(conn)
    conn.execute(text("DELETE FROM audit_log WHERE chain_seq >= :s"), {"s": seqs[3]})
    conn.execute(
        text(
            "UPDATE audit_chain_head SET seq = l.chain_seq, hash = l.hash FROM"
            " (SELECT chain_seq, hash FROM audit_log ORDER BY chain_seq DESC LIMIT 1) l"
            " WHERE id = 1"
        )
    )
    assert verify(conn) == Intact(seqs[2])  # the head was moved back with the rows
    assert verify(conn, read_anchors(anchors_file)) == Broken(seqs[3], "anchor_beyond_head")
    assert taken.chain_seq == seqs[-1]


def test_a_malformed_anchor_line_exits_2(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    anchors_file = tmp_path / "anchors.jsonl"
    anchors_file.write_text('{"utc_date": "2026-12-11", "chain_seq": "one"}\n', encoding="utf-8")
    assert main(["--anchors", str(anchors_file)]) == 2
    assert capsys.readouterr().err == "audit verify: anchor file line 1 is malformed\n"
