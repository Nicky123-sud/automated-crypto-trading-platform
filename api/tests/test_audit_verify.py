"""The audit-chain verifier's logic and exit codes, without a database (S2-06).

The database tests (``db/tests/test_audit_chain.py``) tamper with real rows; these feed the
verifier a fake connection so every branch is covered in the ``tradeapi`` coverage gate.
"""

from __future__ import annotations

import hashlib
from typing import Any

import pytest
from sqlalchemy.exc import OperationalError

from tradeapi.audit import verify as module
from tradeapi.audit.verify import GENESIS, Broken, Intact, NotVerifiableError, verify


def chain(n: int) -> list[tuple[int, bytes, bytes, str]]:
    rows, prev = [], GENESIS
    for seq in range(1, n + 1):
        canonical = f'[{seq}, "row"]'
        digest = hashlib.sha256(prev + canonical.encode()).digest()
        rows.append((seq, prev, digest, canonical))
        prev = digest
    return rows


class Result:
    def __init__(self, rows: list[Any]) -> None:
        self._rows = rows

    def __iter__(self) -> Any:
        return iter(self._rows)

    def scalar_one_or_none(self) -> Any:
        return self._rows[0][0] if self._rows else None

    def one_or_none(self) -> Any:
        return self._rows[0] if self._rows else None


class FakeConn:
    def __init__(
        self, rows: list[Any], head: tuple[int, bytes] | None, *, bypass: bool = True
    ) -> None:
        self.rows, self.head, self.bypass = rows, head, bypass

    def execute(self, statement: Any) -> Result:
        sql = str(statement)
        if "pg_roles" in sql:
            return Result([(self.bypass,)])
        if "audit_chain_head" in sql:
            return Result([self.head] if self.head else [])
        return Result(self.rows)


def head_of(rows: list[tuple[int, bytes, bytes, str]]) -> tuple[int, bytes]:
    return (rows[-1][0], rows[-1][2]) if rows else (0, GENESIS)


def test_an_intact_chain() -> None:
    rows = chain(5)
    assert verify(FakeConn(rows, head_of(rows))) == Intact(5)  # type: ignore[arg-type]


def test_an_empty_chain_with_a_genesis_head_is_intact() -> None:
    assert verify(FakeConn([], (0, GENESIS))) == Intact(0)  # type: ignore[arg-type]


def test_a_gap_is_missing() -> None:
    rows = chain(5)
    del rows[2]
    assert verify(FakeConn(rows, head_of(rows))) == Broken(3, "missing")  # type: ignore[arg-type]


def test_a_wrong_link_is_reordered() -> None:
    rows = chain(4)
    seq, _, digest, canonical = rows[2]
    rows[2] = (seq, b"\x01" * 32, digest, canonical)
    assert verify(FakeConn(rows, head_of(rows))) == Broken(3, "reordered")  # type: ignore[arg-type]


def test_changed_content_is_edited() -> None:
    rows = chain(4)
    seq, prev, digest, _ = rows[1]
    rows[1] = (seq, prev, digest, '[2, "forged"]')
    assert verify(FakeConn(rows, head_of(rows))) == Broken(2, "edited")  # type: ignore[arg-type]


def test_a_head_ahead_of_the_rows_names_the_missing_last_row() -> None:
    rows = chain(4)
    head = head_of(rows)
    assert verify(FakeConn(rows[:-1], head)) == Broken(4, "head_mismatch")  # type: ignore[arg-type]


def test_a_head_with_another_hash_names_the_last_row() -> None:
    rows = chain(3)
    assert verify(FakeConn(rows, (3, b"\x02" * 32))) == Broken(3, "head_mismatch")  # type: ignore[arg-type]


def test_a_missing_head_is_a_mismatch() -> None:
    rows = chain(2)
    assert verify(FakeConn(rows, None)) == Broken(2, "head_mismatch")  # type: ignore[arg-type]


def test_a_role_bound_by_rls_cannot_verify() -> None:
    with pytest.raises(NotVerifiableError):
        verify(FakeConn(chain(1), None, bypass=False))  # type: ignore[arg-type]


# The command line --------------------------------------------------------------------------------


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


def run(
    monkeypatch: pytest.MonkeyPatch, conn: FakeConn | Exception
) -> tuple[int, FakeEngine | None]:
    monkeypatch.setenv("DATABASE_URL", "postgresql+psycopg://owner:placeholder-pw@db:5432/x")
    engine = FakeEngine(conn) if isinstance(conn, FakeConn) else None

    def create(url: str) -> Any:
        if engine is None:
            raise conn  # type: ignore[misc]
        return engine

    monkeypatch.setattr(module, "create_engine", create)
    return module.main([]), engine


def test_cli_intact_exits_0(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    rows = chain(3)
    code, engine = run(monkeypatch, FakeConn(rows, head_of(rows)))
    assert code == 0
    assert engine is not None and engine.disposed
    assert capsys.readouterr().out == "audit chain intact: 3 rows\n"


def test_cli_broken_exits_1(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    rows = chain(3)
    code, _ = run(monkeypatch, FakeConn(rows[:-1], head_of(rows)))
    assert code == 1
    assert capsys.readouterr().out == "audit chain broken at chain_seq 3: head_mismatch\n"


def test_cli_without_rls_bypass_exits_2(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    code, _ = run(monkeypatch, FakeConn([], None, bypass=False))
    assert code == 2
    assert "bypass row-level security" in capsys.readouterr().err


def test_cli_database_error_exits_2_without_echoing_the_url(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    code, _ = run(monkeypatch, OperationalError("connect", {}, Exception("placeholder-pw refused")))
    assert code == 2
    err = capsys.readouterr().err
    assert "placeholder-pw" not in err
    assert "cannot read the chain (OperationalError)" in err


def test_cli_without_database_url_exits_2(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.delenv("DATABASE_URL", raising=False)
    assert module.main([]) == 2
    assert "DATABASE_URL is not set" in capsys.readouterr().err
