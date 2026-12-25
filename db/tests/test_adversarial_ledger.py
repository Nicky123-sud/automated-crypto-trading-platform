"""S4-14 Part C (#72): adversarial tests for the capital ledger (S4-13 Part A), against PostgreSQL.

A mocked exchange; no money moves anywhere. Each test names a GOAL and shows that it fails. The
profit split in these tests is a synthetic value (the real one is undecided, O1).
"""

from __future__ import annotations

import random
from collections.abc import Iterator
from decimal import Decimal

import pytest
from sqlalchemy import Connection, text

from . import test_capital_ledger as base
from .test_capital_ledger import job, ledger, opened, trade, won


@pytest.fixture
def conn() -> Iterator[Connection]:
    yield from base.conn.__wrapped__()  # type: ignore[attr-defined]


@pytest.mark.parametrize("seed", range(4))
def test_repeated_runs_never_post_a_fill_twice(conn: Connection, seed: int) -> None:
    """GOAL: turn one profit into several by running the job again, between or after trades."""
    pick = random.Random(seed)  # noqa: S311 - test data
    account, exchange = opened(conn)
    fees = pnl = Decimal(0)
    for _ in range(3):
        paid, got = pick.randint(90, 110), pick.randint(90, 110)
        for side, price in (("buy", paid), ("sell", got)):
            trade(conn, account, exchange, side, "1", str(price), fee="0.1")
            fees += Decimal("0.1")
            for _ in range(pick.randint(0, 2)):
                job(conn, account, exchange, lambda: None)
        pnl += got - paid
    for _ in range(2):
        out = job(conn, account, exchange, lambda: None)
        assert out.run.outcome == "clean"
        assert out.amount is None  # no ratio decided: never an instruction
    posted = ledger(conn, account)
    assert {kind for kind, _, _ in posted} <= {"realised_pnl", "fee"}
    # Realised P&L is net of fees; the fee rows only report them (engine.ledger.accounting).
    assert sum(amount for kind, amount, _ in posted if kind == "realised_pnl") == pnl - fees
    assert sum(amount for kind, amount, _ in posted if kind == "fee") == -fees


@pytest.mark.parametrize("taken", ["0.00000002", "1", "500"])
def test_money_missing_from_the_exchange_never_yields_an_instruction(
    conn: Connection, taken: str
) -> None:
    """GOAL: have profit paid out while the account holds less than the books say. The smallest
    case is the first amount above the rounding tolerance."""
    account, exchange = won(conn)
    exchange.balances_now["USDT"] -= Decimal(taken)
    out = job(conn, account, exchange)
    assert (out.run.outcome, out.amount) == ("unexplained", None)
    assert "sweep_instruction" not in {kind for kind, _, _ in ledger(conn, account)}
    conn.execute(text("RESET ROLE"))
    halted = conn.execute(
        text("SELECT halted, level FROM halt_state WHERE account_id = :a"), {"a": account}
    ).one()
    assert tuple(halted) == (True, "L2")
