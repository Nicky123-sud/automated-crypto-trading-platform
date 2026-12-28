"""S4-17 (#297): what the dashboard reads equals what the risk service enforces.

The dashboard's API may not import the risk service, so the two are compared here.
"""

from __future__ import annotations

from dataclasses import replace
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Any

import pytest
from engine.ledger import accounting
from riskengine import (
    capital,
    checks,
    daily_loss,
    equity,
    monitor,
    practice,
    reconciliation,
    snapshots,
)
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from test_practice_db import Practice, desk  # noqa: F401
from test_risk_service_db import owner, risk_url, set_scope  # noqa: F401

from tradeapi.risk_read import positions, store

D = Decimal
START = datetime(2026, 12, 26, tzinfo=UTC)


def seen(desk: Practice) -> dict[str, tuple[Decimal, Decimal, Decimal]]:  # noqa: F811
    with desk.owner.begin() as conn:
        set_scope(conn, desk.account)
        conn.execute(text("SET LOCAL ROLE api_app"))
        rows = conn.execute(
            text("SELECT symbol, held, pending, bid FROM practice_exposure(:a)"),
            {"a": desk.account},
        )
        return {r.symbol: (r.held, r.pending, r.bid) for r in rows}


def test_the_exposure_shown_is_the_exposure_the_caps_use(desk: Practice) -> None:  # noqa: F811
    bought = desk.buy()
    desk.feed()  # the next entry waits for the equity after this fill (TD-62)
    waiting = desk.ask("ETH/USDT")
    assert waiting["decision"] == "approve"

    async def enforced(conn: Any) -> Any:
        books = await practice.read_books(conn, desk.account)
        return practice.exposure(books, await practice.read_marks(conn), datetime.now(UTC))

    shown = {pair: held * bid + pending for pair, (held, pending, bid) in seen(desk).items()}
    assert {p: n for p, n in shown.items() if n} == dict(desk.run(enforced).open_notional)
    assert shown["BTC/USDT"] == D(bought["quantity"]) * 50000
    assert shown["ETH/USDT"] == D(waiting["quantity"]) * 2000

    with desk.owner.begin() as conn:  # past the reservation: no longer counted, by either
        set_scope(conn, desk.account)
        conn.execute(text("ALTER TABLE risk_approvals DISABLE TRIGGER USER"))
        conn.execute(
            text(
                "UPDATE risk_approvals SET decided_at = decided_at - CAST(:t AS interval)"
                " WHERE account_id = :a"
            ),
            {"a": desk.account, "t": practice.RESERVATION},
        )
        conn.execute(text("ALTER TABLE risk_approvals ENABLE TRIGGER USER"))
    assert seen(desk)["ETH/USDT"][1] == 0
    assert set(desk.run(enforced).open_notional) == {"BTC/USDT"}


def test_a_fills_report_is_not_a_list_of_open_orders(desk: Practice) -> None:  # noqa: F811
    """Only a complete list says that a stop is still open; a fill's report says nothing of it."""

    def orders_at() -> datetime | None:
        with desk.owner.begin() as conn:
            set_scope(conn, desk.account)
            conn.execute(text("SET LOCAL ROLE api_app"))
            found: datetime | None = conn.execute(
                text("SELECT orders_at FROM practice_watch(:a)"), {"a": desk.account}
            ).scalar_one()
            return found

    desk.buy()
    assert orders_at() is None
    listed = datetime.now(UTC)
    assert desk.report_open(at=listed.isoformat())[0] == 200
    assert orders_at() == listed
    desk.feed()
    desk.buy("ETH/USDT")
    assert orders_at() == listed
    ahead = datetime.now(UTC) + timedelta(seconds=30)  # the bot's clock may be ahead of ours
    assert desk.report_open(at=ahead.isoformat())[0] == 200
    taken = orders_at()
    assert taken is not None and listed < taken < ahead


@pytest.mark.parametrize(
    "call",
    [
        "SELECT * FROM practice_exposure(:a)",
        "SELECT * FROM practice_open_fills(:a)",
        "SELECT * FROM practice_watch(:a)",
        "SELECT * FROM risk_event_page(:a, 5)",
        "SELECT * FROM capital_postings(:a, NULL, NULL, 5)",
        "SELECT practice_cash(:a)",
    ],
)
def test_the_reads_refuse_another_account(desk: Practice, call: str) -> None:  # noqa: F811
    other = Practice(desk.owner, desk.url)
    with desk.owner.connect() as conn, conn.begin():
        set_scope(conn, desk.account)
        conn.execute(text("SET LOCAL ROLE api_app"))
        conn.execute(text(call), {"a": desk.account})  # its own: allowed
        with pytest.raises(DBAPIError) as refused:
            conn.execute(text(call), {"a": other.account})
    assert getattr(refused.value.orig, "sqlstate", None) == "42501"


def test_the_cash_shown_is_the_cash_in_the_books(desk: Practice) -> None:  # noqa: F811
    desk.buy()

    async def books(conn: Any) -> Any:
        return await practice.read_balances(conn, desk.account)

    held = {b.asset: b.total for b in desk.run(books)}
    with desk.owner.begin() as conn:
        set_scope(conn, desk.account)
        conn.execute(text("SET LOCAL ROLE api_app"))
        shown = conn.execute(text("SELECT practice_cash(:a)"), {"a": desk.account}).scalar_one()
    assert shown == held["USDT"]


def test_the_ages_are_the_risk_services_own() -> None:
    assert store.EQUITY_MAX_AGE == snapshots.EQUITY_MAX_AGE
    assert (store.MARK_MAX_AGE, store.MARK_AHEAD) == (equity.MARK_MAX_AGE, practice.MARK_AHEAD)
    assert store.START_OF_DAY_TOLERANCE == daily_loss.START_OF_DAY_TOLERANCE
    assert store.COMPARED_MAX_AGE == reconciliation.STALE_AFTER
    assert store.BOT_SILENT_AFTER == monitor.SILENT_AFTER
    assert store.FEE_RATE == checks.MIN_FEE_RATE  # what an approved entry reserves


def test_the_average_cost_is_the_ledgers_own() -> None:
    trades = [
        ("buy", "0.3", "50000.01"),
        ("sell", "0.1", "51000"),
        ("buy", "0.07", "49999.99"),
        ("sell", "0.2", "52000"),
    ]
    rows = [
        accounting.FillRow(
            id=n,
            pair="BTC/USDT",
            side="buy" if side == "buy" else "sell",
            quantity=D(quantity),
            price=D(price),
            fee=D(quantity) * D(price) * D("0.001"),
            fee_asset="USDT",
            filled_at=START + timedelta(minutes=n),
        )
        for n, (side, quantity, price) in enumerate(trades, 1)
    ]
    mine = [positions.Fill(r.pair, r.side, r.quantity, r.price, r.fee, r.filled_at) for r in rows]
    for count in range(1, len(rows) + 1):
        (shown,) = positions.open_positions(mine[:count])
        booked = accounting.replay(rows[:count]).positions["BTC"]
        assert (shown.quantity, shown.cost) == (booked.quantity, booked.cost)
    assert shown.opened_at == rows[0].filled_at
    with pytest.raises(positions.PositionError):
        positions.open_positions([replace(mine[0], side="sell")])


@pytest.mark.parametrize("drawdown", ["0.10", "0.05", "0.000001"])
@pytest.mark.parametrize("stored", ["900", "960"])
@pytest.mark.parametrize("fraction", [None, "0.10", "0.02"])
def test_the_floor_is_the_risk_services(drawdown: str, stored: str, fraction: str | None) -> None:
    high = D(1050)
    share = None if fraction is None else D(fraction)
    theirs = capital.CapitalState(D(1000), D(stored), high, share is not None, share)
    ratchet = None if share is None else high * (1 - share)
    mine = store.Capital("simulated", D(1000), D(stored), START, ratchet)
    assert mine.floor_in_use(D(drawdown)) == capital.effective_floor(theirs, D(drawdown))
