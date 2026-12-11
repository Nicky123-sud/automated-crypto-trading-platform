"""Audit-chain anchors: the writer, ``verify --anchors`` and their refusals (S7-04 Part A).

No database: a fake connection serves the chain, so every branch counts in the ``tradeapi``
coverage gate. The tamper drill against PostgreSQL is ``db/tests/test_audit_anchor_drill.py``.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

import pytest
from sqlalchemy.exc import OperationalError

from tradeapi.audit import anchor as anchor_module
from tradeapi.audit import verify as verify_module
from tradeapi.audit.anchor import OutputRefusedError, append, inside_git_work_tree, take
from tradeapi.audit.verify import (
    GENESIS,
    Anchor,
    Broken,
    Intact,
    MalformedAnchorError,
    parse_anchors,
    read_anchors,
    verify,
)

DAY = "2026-12-11"


def chain(n: int, tag: str = "row") -> list[tuple[int, bytes, bytes, str]]:
    rows, prev = [], GENESIS
    for seq in range(1, n + 1):
        canonical = f'[{seq}, "{tag}"]'
        digest = hashlib.sha256(prev + canonical.encode()).digest()
        rows.append((seq, prev, digest, canonical))
        prev = digest
    return rows


def head_of(rows: list[tuple[int, bytes, bytes, str]]) -> tuple[int, bytes]:
    return (rows[-1][0], rows[-1][2]) if rows else (0, GENESIS)


def anchor_at(rows: list[tuple[int, bytes, bytes, str]], seq: int) -> Anchor:
    return Anchor(DAY, seq, rows[seq - 1][2] if seq else GENESIS)


class Result:
    def __init__(self, rows: list[Any]) -> None:
        self._rows = rows

    def __iter__(self) -> Any:
        return iter(self._rows)

    def scalar_one_or_none(self) -> Any:
        return self._rows[0][0] if self._rows else None

    def one_or_none(self) -> Any:
        return self._rows[0] if self._rows else None

    def one(self) -> Any:
        assert len(self._rows) == 1
        return self._rows[0]


class FakeConn:
    def __init__(
        self, rows: list[Any], head: tuple[int, bytes] | None, *, bypass: bool = True
    ) -> None:
        self.rows, self.head, self.bypass = rows, head, bypass

    def execute(self, statement: Any) -> Result:
        sql = str(statement)
        if "pg_roles" in sql:
            return Result([(self.bypass,)])
        if "to_char(now()" in sql:
            return Result([(self.head[0], self.head[1], DAY)] if self.head else [])
        if "audit_chain_head" in sql:
            return Result([self.head] if self.head else [])
        return Result(self.rows)


Rows = list[tuple[int, bytes, bytes, str]]


def forged(rows: Rows, at: int) -> Rows:
    """Edit row ``at`` and recompute every later hash: what a superuser could do (S2-06 gap)."""
    out, prev = [], GENESIS
    for seq, _, _, canonical in rows:
        text_ = f'[{seq}, "forged"]' if seq == at else canonical
        digest = hashlib.sha256(prev + text_.encode()).digest()
        out.append((seq, prev, digest, text_))
        prev = digest
    return out


# verify with anchors -----------------------------------------------------------------------------


def test_matching_anchors_are_intact() -> None:
    rows = chain(6)
    anchors = [anchor_at(rows, 2), anchor_at(rows, 6), anchor_at(rows, 0)]
    assert verify(FakeConn(rows, head_of(rows)), anchors) == Intact(6)  # type: ignore[arg-type]


def test_a_recomputed_chain_verifies_alone_but_not_against_an_older_anchor() -> None:
    rows = chain(6)
    anchors = [anchor_at(rows, 4)]
    tampered = forged(rows, 2)
    conn = FakeConn(tampered, head_of(tampered))
    assert verify(conn) == Intact(6)  # type: ignore[arg-type]  # the S2-06 gap
    assert verify(conn, anchors) == Broken(4, "anchor_mismatch")  # type: ignore[arg-type]


def test_the_lowest_mismatching_anchor_is_reported() -> None:
    rows = chain(6)
    anchors = [anchor_at(rows, 5), anchor_at(rows, 1), anchor_at(rows, 3)]
    tampered = forged(rows, 2)
    assert verify(FakeConn(tampered, head_of(tampered)), anchors) == Broken(  # type: ignore[arg-type]
        3, "anchor_mismatch"
    )


def test_a_shorter_chain_is_beyond_the_head() -> None:
    rows = chain(6)
    anchors = [anchor_at(rows, 6)]
    short = rows[:4]
    assert verify(FakeConn(short, head_of(short)), anchors) == Broken(  # type: ignore[arg-type]
        5, "anchor_beyond_head"
    )


def test_a_chain_break_is_reported_before_the_anchors() -> None:
    rows = chain(4)
    broken = list(rows)
    seq, prev, digest, _ = broken[1]
    broken[1] = (seq, prev, digest, '[2, "edited"]')
    assert verify(FakeConn(broken, head_of(rows)), [anchor_at(rows, 4)]) == Broken(  # type: ignore[arg-type]
        2, "edited"
    )


def test_a_genesis_anchor_with_another_hash_mismatches() -> None:
    rows = chain(2)
    assert verify(FakeConn(rows, head_of(rows)), [Anchor(DAY, 0, b"\x01" * 32)]) == Broken(  # type: ignore[arg-type]
        0, "anchor_mismatch"
    )


# The anchor line format --------------------------------------------------------------------------


def test_a_line_round_trips() -> None:
    a = Anchor(DAY, 7, bytes(range(32)))
    assert a.line() == (
        '{"utc_date":"2026-12-11","chain_seq":7,"head_hash_hex":"' + bytes(range(32)).hex() + '"}'
    )
    assert parse_anchors([a.line()]) == [a]


GOOD = {"utc_date": DAY, "chain_seq": 3, "head_hash_hex": "ab" * 32}


@pytest.mark.parametrize(
    "line",
    [
        "",
        "not json",
        "[1, 2]",
        json.dumps({**GOOD, "extra": 1}),
        json.dumps({k: v for k, v in GOOD.items() if k != "chain_seq"}),
        json.dumps({**GOOD, "utc_date": "11-12-2026"}),
        json.dumps({**GOOD, "utc_date": "2026-02-30"}),
        json.dumps({**GOOD, "utc_date": 20261211}),
        json.dumps({**GOOD, "chain_seq": -1}),
        json.dumps({**GOOD, "chain_seq": True}),
        json.dumps({**GOOD, "chain_seq": 3.0}),
        json.dumps({**GOOD, "chain_seq": "3"}),
        json.dumps({**GOOD, "head_hash_hex": "AB" * 32}),
        json.dumps({**GOOD, "head_hash_hex": "ab" * 31}),
        json.dumps({**GOOD, "head_hash_hex": None}),
    ],
)
def test_a_malformed_line_is_refused_by_number_only(line: str) -> None:
    with pytest.raises(MalformedAnchorError) as raised:
        parse_anchors([json.dumps(GOOD), line])
    assert str(raised.value) == "anchor file line 2 is malformed"


def test_an_empty_anchor_list_is_refused() -> None:
    with pytest.raises(MalformedAnchorError, match="holds no anchor"):
        parse_anchors([])


def test_read_anchors_refuses_an_incomplete_last_line(tmp_path: Path) -> None:
    path = tmp_path / "anchors.jsonl"
    path.write_text(json.dumps(GOOD) + "\n" + json.dumps(GOOD), encoding="utf-8")
    with pytest.raises(MalformedAnchorError, match="line 2 is incomplete"):
        read_anchors(path)
    path.write_text("", encoding="utf-8")
    with pytest.raises(MalformedAnchorError, match="holds no anchor"):
        read_anchors(path)


# The writer --------------------------------------------------------------------------------------


def test_take_reads_the_head_of_an_intact_chain() -> None:
    rows = chain(3)
    assert take(FakeConn(rows, head_of(rows)), []) == Anchor(DAY, 3, rows[2][2])  # type: ignore[arg-type]


def test_take_refuses_a_chain_that_no_longer_matches_an_existing_anchor() -> None:
    rows = chain(5)
    tampered = forged(rows, 1)
    assert take(FakeConn(tampered, head_of(tampered)), [anchor_at(rows, 3)]) == Broken(  # type: ignore[arg-type]
        3, "anchor_mismatch"
    )


def test_append_adds_lines_and_never_rewrites(tmp_path: Path) -> None:
    path = tmp_path / "anchors.jsonl"
    first, second = Anchor(DAY, 1, b"\x01" * 32), Anchor("2026-12-12", 2, b"\x02" * 32)
    append(path, first)
    append(path, second)
    assert path.read_bytes() == (first.line() + "\n" + second.line() + "\n").encode()
    assert read_anchors(path) == [first, second]


def test_append_refuses_a_file_with_an_incomplete_last_line(tmp_path: Path) -> None:
    path = tmp_path / "anchors.jsonl"
    path.write_bytes(b'{"utc_date"')
    with pytest.raises(OutputRefusedError):
        append(path, Anchor(DAY, 1, b"\x01" * 32))
    assert path.read_bytes() == b'{"utc_date"'


def test_a_path_inside_a_git_work_tree_is_detected(tmp_path: Path) -> None:
    (tmp_path / "repo" / ".git").mkdir(parents=True)
    assert inside_git_work_tree(tmp_path / "repo" / "sub" / "anchors.jsonl")
    assert not inside_git_work_tree(tmp_path / "elsewhere" / "anchors.jsonl")
    assert inside_git_work_tree(Path(__file__))  # this repository


# The command lines -------------------------------------------------------------------------------


class FakeEngine:
    def __init__(self, conn: FakeConn) -> None:
        self.conn = conn
        self.disposed = False

    def connect(self) -> Any:
        conn = self.conn

        class Ctx:
            def __enter__(self) -> FakeConn:
                return conn

            def __exit__(self, *args: object) -> None:
                return None

        return Ctx()

    def dispose(self) -> None:
        self.disposed = True


def patch_engine(
    monkeypatch: pytest.MonkeyPatch, module: Any, conn: FakeConn | Exception
) -> list[dict[str, Any]]:
    monkeypatch.setenv("DATABASE_URL", "postgresql+psycopg://owner:placeholder-pw@db:5432/x")
    calls: list[dict[str, Any]] = []

    def create(url: str, **kwargs: Any) -> Any:
        calls.append(kwargs)
        if isinstance(conn, Exception):
            raise conn
        return FakeEngine(conn)

    monkeypatch.setattr(module, "create_engine", create)
    return calls


def test_cli_anchor_then_verify(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    rows = chain(4)
    out = tmp_path / "anchors.jsonl"
    calls = patch_engine(monkeypatch, anchor_module, FakeConn(rows, head_of(rows)))
    assert anchor_module.main(["--out", str(out)]) == 0
    assert calls == [{"isolation_level": "REPEATABLE READ"}]
    assert capsys.readouterr().out == "audit chain anchored at chain_seq 4\n"
    assert read_anchors(out) == [Anchor(DAY, 4, rows[3][2])]

    patch_engine(monkeypatch, verify_module, FakeConn(rows, head_of(rows)))
    assert verify_module.main(["--anchors", str(out)]) == 0
    assert capsys.readouterr().out == "audit chain intact: 4 rows; 1 anchors match\n"

    tampered = forged(rows, 2)
    patch_engine(monkeypatch, verify_module, FakeConn(tampered, head_of(tampered)))
    assert verify_module.main([]) == 0  # the S2-06 gap
    assert capsys.readouterr().out == "audit chain intact: 4 rows\n"
    assert verify_module.main(["--anchors", str(out)]) == 1
    assert capsys.readouterr().out == "audit chain broken at chain_seq 4: anchor_mismatch\n"

    patch_engine(monkeypatch, anchor_module, FakeConn(tampered, head_of(tampered)))
    assert anchor_module.main(["--out", str(out)]) == 1  # a tampered chain is never anchored
    assert capsys.readouterr().out == (
        "audit chain broken at chain_seq 4: anchor_mismatch; not anchored\n"
    )
    assert len(read_anchors(out)) == 1


def test_cli_verify_refuses_a_malformed_anchor_file_with_exit_2(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    path = tmp_path / "anchors.jsonl"
    path.write_text('{"secret-looking": "content"}\n', encoding="utf-8")
    patch_engine(monkeypatch, verify_module, FakeConn(chain(1), head_of(chain(1))))
    assert verify_module.main(["--anchors", str(path)]) == 2
    err = capsys.readouterr().err
    assert err == "audit verify: anchor file line 1 is malformed\n"
    assert verify_module.main(["--anchors", str(tmp_path / "missing.jsonl")]) == 2
    assert "cannot read the anchor file (FileNotFoundError)" in capsys.readouterr().err
    assert verify_module.main(["--unknown"]) == 2


def test_cli_anchor_refusals(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    assert anchor_module.main([]) == 2  # --out is required
    capsys.readouterr()
    assert anchor_module.main(["--out", str(Path(__file__).parent / "anchors.jsonl")]) == 2
    assert "inside a git work tree" in capsys.readouterr().err

    bad = tmp_path / "bad.jsonl"
    bad.write_text("nope\n", encoding="utf-8")
    assert anchor_module.main(["--out", str(bad)]) == 2
    assert capsys.readouterr().err == "audit anchor: refused: anchor file line 1 is malformed\n"

    folder = tmp_path / "a-folder"
    folder.mkdir()
    (folder / "x").write_text("", encoding="utf-8")
    assert anchor_module.main(["--out", str(folder)]) == 2
    assert "cannot read the anchor file" in capsys.readouterr().err

    out = tmp_path / "anchors.jsonl"
    monkeypatch.delenv("DATABASE_URL", raising=False)
    assert anchor_module.main(["--out", str(out)]) == 2
    assert "DATABASE_URL is not set" in capsys.readouterr().err

    patch_engine(monkeypatch, anchor_module, FakeConn([], None, bypass=False))
    assert anchor_module.main(["--out", str(out)]) == 2
    assert "bypass row-level security" in capsys.readouterr().err

    patch_engine(
        monkeypatch,
        anchor_module,
        OperationalError("connect", {}, Exception("placeholder-pw refused")),
    )
    assert anchor_module.main(["--out", str(out)]) == 2
    err = capsys.readouterr().err
    assert "placeholder-pw" not in err and "cannot read the chain (OperationalError)" in err
    assert not out.exists()


def test_cli_anchor_refuses_to_append_to_an_incomplete_file(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    rows = chain(2)
    out = tmp_path / "anchors.jsonl"
    patch_engine(monkeypatch, anchor_module, FakeConn(rows, head_of(rows)))

    def incomplete(path: Path, anchor: Anchor) -> None:
        raise OutputRefusedError("the anchor file's last line is incomplete")

    monkeypatch.setattr(anchor_module, "append", incomplete)
    assert anchor_module.main(["--out", str(out)]) == 2
    assert "refused: the anchor file's last line is incomplete" in capsys.readouterr().err

    def unwritable(path: Path, anchor: Anchor) -> None:
        raise PermissionError("denied")

    monkeypatch.setattr(anchor_module, "append", unwritable)
    assert anchor_module.main(["--out", str(out)]) == 2
    assert "cannot write the anchor file (PermissionError)" in capsys.readouterr().err
