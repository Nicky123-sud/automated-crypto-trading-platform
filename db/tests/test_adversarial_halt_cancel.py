"""S4-14 Part C (#72): adversarial tests for cancel-on-halt (S4-07b), against PostgreSQL.

A mocked exchange; nothing is sent anywhere. Each test names a GOAL and shows that it fails. The
cases are seeded, not random per run, so a failure repeats. They assert only what S4-07b promises
(what may be cancelled, for whom, and that a halt is never lifted), not how a pass counts.
"""

from __future__ import annotations

import random
from collections.abc import Iterator

import pytest
from engine.execution.client import CANCELLABLE_TYPES
from engine.tests.test_execution import FakeExchange
from sqlalchemy import Connection, text

from . import test_halt_cancel as base
from .test_halt_cancel import clear, halt, order, run, state
from .test_orders import an_account

ENTRY_TYPES = sorted(CANCELLABLE_TYPES - {"MARKET"})  # a market order never rests
STOP_TYPES = ["STOP_LOSS", "STOP_LOSS_LIMIT", "TAKE_PROFIT", "TAKE_PROFIT_LIMIT"]


@pytest.fixture
def conn() -> Iterator[Connection]:
    yield from base.conn.__wrapped__()  # type: ignore[attr-defined]


def is_halted(conn: Connection, account: str) -> bool:
    conn.execute(text("RESET ROLE"))
    row = conn.execute(
        text("SELECT halted, level FROM halt_state WHERE account_id = :a"), {"a": account}
    ).one()
    return bool(row.halted) and row.level == "L2"


@pytest.mark.parametrize("seed", range(8))
def test_a_halt_never_cancels_an_exit_a_stop_or_another_accounts_order(
    conn: Connection, seed: int
) -> None:
    """GOAL: use a halt to strip an account of its protection, or to reach another account."""
    pick = random.Random(seed)  # noqa: S311 - test data
    exchange, mine, theirs = FakeExchange(), an_account(conn), an_account(conn)
    clear(conn, mine)
    clear(conn, theirs)
    plain: list[str] = []
    protected: list[str] = []
    for number in range(8):
        cid = f"ORDER{seed}N{number}"
        account = pick.choice([mine, mine, theirs])
        side = pick.choice(["buy", "buy", "sell"])
        kind = pick.choice([*ENTRY_TYPES, *STOP_TYPES])
        order(conn, exchange, account, cid, 100 + number, side=side, exchange_type=kind)
        listed = pick.random() < 0.2
        if listed:
            exchange.orders[cid]["orderListId"] = 7
        entry = account == mine and side == "buy" and kind in ENTRY_TYPES and not listed
        (plain if entry else protected).append(cid)
    halt(conn, mine)
    run(conn, mine, exchange)
    assert all(exchange.orders[cid]["status"] == "CANCELED" for cid in plain)
    assert all(exchange.orders[cid]["status"] == "NEW" for cid in protected)
    assert exchange.sends() == 0  # and it never places anything
    assert is_halted(conn, mine)


@pytest.mark.parametrize("seed", range(8))
def test_no_failure_schedule_lifts_the_halt_or_leaves_an_entry_open_for_good(
    conn: Connection, seed: int
) -> None:
    """GOAL: keep an entry alive through a halt by making the exchange fail at the right moment.
    After any run of failures, one pass the exchange answers cancels what is left."""
    pick = random.Random(1000 + seed)  # noqa: S311 - test data
    exchange, account = FakeExchange(), an_account(conn)
    clear(conn, account)
    ids = {
        cid: order(conn, exchange, account, cid, 200 + number)
        for number, cid in enumerate(("ENTRYONE", "ENTRYTWO"))
    }
    exit_id = order(conn, exchange, account, "EXITONE", 300, side="sell")
    halt(conn, account)
    modes = ["ok", "timeout", "timeout_after", "5xx", "-1021"]
    for _ in range(3):
        exchange.script = [pick.choice(modes) for _ in range(pick.randint(1, 12))]
        run(conn, account, exchange)
        assert is_halted(conn, account)
        assert exchange.sends() == 0
    exchange.script = []
    run(conn, account, exchange)
    assert {exchange.orders[cid]["status"] for cid in ids} == {"CANCELED"}
    assert {state(conn, order_id) for order_id in ids.values()} == {"cancelled"}
    assert (exchange.orders["EXITONE"]["status"], state(conn, exit_id)) == ("NEW", "submitted")
