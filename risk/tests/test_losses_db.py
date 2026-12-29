"""S4-28 (#426), ADR-019 question 5 against PostgreSQL: a strategy's losses count from the owner's
approval, and only a new approval ends its pause. Fills go through the service's own route and
equity through the feed's own steps. The thresholds are synthetic; none is a proposal.
"""

from __future__ import annotations

import uuid
from collections.abc import Iterator
from datetime import UTC, datetime, time, timedelta
from decimal import Decimal

import pytest
from risk_signing import TEST_KEY, paper, signing_client
from riskengine import configuration, losses
from riskengine.app import create_app
from riskengine.checks import PreTrade
from riskengine.gate import parse
from sqlalchemy import Engine
from sqlalchemy.ext.asyncio import AsyncConnection
from test_configuration_db import STRATEGY, Account
from test_practice_db import FILTERS, LIMITS, Practice
from test_risk_service_db import owner, risk_url, set_scope  # noqa: F401

D = Decimal
PAIR = "BTC/USDT"
GATE = parse(
    {
        "approved": True,
        "strategy_pause": {
            "max_loss_fraction_of_allocation": "0.02",
            "max_consecutive_losses": "2",
        },
    }
)
PAUSE = {"strategy_paused", "strategy_pause_input_unavailable", "strategy_pause_error"}


@pytest.fixture
def desk(owner: Engine, risk_url: str) -> Iterator[Practice]:  # noqa: F811
    yield Practice(owner, risk_url).start()


@pytest.fixture
def account(desk: Practice) -> Account:
    return Account(desk.owner, desk.account)


def approve(account: Account, allocation: str = "0.25", *, ago: str = "0 seconds") -> str:
    """A new version in force since ``ago``, by default from now on."""
    config = account.in_force(allocation, pairs=(PAIR, "ETH/USDT"))
    account.run(
        "UPDATE config_approvals SET approved_at = clock_timestamp() - interval '9 days',"
        " effective_at = clock_timestamp() - CAST(:t AS interval)"
        " WHERE config_id = :c",
        c=config,
        t=ago,
    )
    ((version,),) = account.run("SELECT version FROM strategy_configs WHERE id = :c", c=config)
    return str(version)


def measured(desk: Practice, version: str) -> tuple[Decimal | None, int | None]:
    async def work(conn: AsyncConnection) -> PreTrade:
        found = await configuration.in_force(conn, desk.account, datetime.now(UTC))
        named = next((c for c in found.configurations if str(c.version) == version), None)
        return await losses.measured(conn, PreTrade(), desk.account, named)

    inputs = desk.run(work).gate_inputs
    return inputs.allocation_loss_fraction, inputs.consecutive_losses


def pause(desk: Practice, version: str) -> set[str]:
    """What the running service says about the pause, with everything else as in production."""
    client = signing_client(
        create_app(
            desk.engine,
            TEST_KEY,
            environment=paper,
            limits=LIMITS,
            practice_filters=FILTERS,
            gate=GATE,
        )
    )
    price = D(desk.prices[PAIR])
    answer = client.post(
        "/v1/approvals",
        json={
            "request_id": str(uuid.uuid4()),
            "account_id": str(desk.account),
            "strategy": STRATEGY,
            "config_version": version,
            "symbol": PAIR,
            "side": "buy",
            "entry_price": str(price),
            "stop_price": str(price * D("0.97")),
            "signal_ts": datetime.now(UTC).isoformat(),
        },
    ).json()
    assert answer["decision"] == "refuse"
    assert "strategy_approved_input_unavailable" in answer["reasons"], answer  # reached the gate
    return PAUSE & set(answer["reasons"])


def trade(desk: Practice, version: str, exit_price: str, strategy: str = STRATEGY) -> str:
    """Buy at 50,000 and, unless ``exit_price`` is empty, sell all. The quantity."""
    desk.prices[PAIR] = "50000"
    desk.feed()
    answer = desk.ask(strategy=strategy, config_version=version)
    assert answer["decision"] == "approve", answer
    quantity = answer["quantity"]
    fill = {"client_order_id": answer["client_order_id"], "side": "buy", "quantity": quantity}
    assert desk.report(**fill, price="50000")[0] == 200
    if exit_price:
        close(desk, quantity, exit_price)
    desk.feed()
    return str(quantity)


def close(desk: Practice, quantity: str, price: str) -> None:
    desk.prices[PAIR] = price
    desk.feed()
    assert desk.report(side="sell", quantity=quantity, price=price)[0] == 200
    desk.feed()


def test_a_new_approval_starts_at_nothing_lost(desk: Practice, account: Account) -> None:
    version = approve(account)
    assert measured(desk, version) == (None, None)  # no equity since the start yet
    assert pause(desk, version) == {"strategy_pause_input_unavailable"}
    desk.feed()
    assert measured(desk, version) == (D(0), 0)
    assert pause(desk, version) == set()


def test_an_open_loss_counts_at_the_bid(desk: Practice, account: Account) -> None:
    version = approve(account)
    desk.feed()
    quantity = D(trade(desk, version, ""))
    desk.prices[PAIR] = "49000"
    desk.feed()
    lost = quantity * 1000 + quantity * 50000 * D("0.001")  # the fall and the buy's fee
    assert measured(desk, version) == (lost / 2500, 0)


def test_only_a_new_approval_ends_the_pause(desk: Practice, account: Account) -> None:
    version = approve(account)
    desk.feed()
    trade(desk, version, "")
    desk.prices[PAIR] = "48000"
    desk.feed()
    assert pause(desk, version) == {"strategy_paused"}
    desk.prices[PAIR] = "56000"  # the price comes back, and far above
    desk.feed()
    assert pause(desk, version) == {"strategy_paused"}
    again = approve(account, "0.24")
    desk.feed()
    assert pause(desk, again) == set()


def test_losses_in_a_row_pause_and_a_win_does_not_end_it(desk: Practice, account: Account) -> None:
    version = approve(account, "0.30")
    desk.feed()
    trade(desk, version, "49900")
    assert measured(desk, version)[1] == 1 and pause(desk, version) == set()
    trade(desk, version, "49900")
    assert measured(desk, version)[1] == 2 and pause(desk, version) == {"strategy_paused"}
    trade(desk, version, "51000")
    assert measured(desk, version)[1] == 2 and pause(desk, version) == {"strategy_paused"}
    again = approve(account, "0.29")
    desk.feed()
    assert measured(desk, again) == (D(0), 0)


def test_a_loss_while_the_feed_was_off_at_the_start_counts(
    desk: Practice, account: Account
) -> None:
    version = approve(account)
    desk.feed()
    quantity = D(trade(desk, version, ""))
    held = measured(desk, version)[0]
    again = approve(account, "0.24")
    desk.prices[PAIR] = "49000"  # before the feed's first value after the start
    desk.feed()
    fell = measured(desk, again)[0]
    assert held is not None and fell is not None
    assert abs(fell - quantity * 1000 / 2400) < D("0.0001")


def test_another_strategys_position_makes_it_unknown(desk: Practice, account: Account) -> None:
    quantity = trade(desk, "1", "", strategy="another_one")
    version = approve(account)
    desk.feed()
    assert pause(desk, version) == {"strategy_pause_input_unavailable"}
    close(desk, quantity, "51000")
    assert pause(desk, version) == {"strategy_pause_input_unavailable"}
    again = approve(account, "0.24")
    desk.feed()
    assert pause(desk, again) == set()


def test_a_version_that_is_not_in_force_has_no_count(desk: Practice, account: Account) -> None:
    version = approve(account)
    desk.feed()
    assert pause(desk, str(int(version) + 1)) == {"strategy_pause_input_unavailable"}


def test_one_accounts_losses_are_not_anothers(desk: Practice, account: Account) -> None:
    other = Practice(desk.owner, desk.url).start()
    theirs = approve(Account(desk.owner, other.account))
    other.feed()
    version = approve(account)
    desk.feed()
    trade(desk, version, "48000")
    assert measured(desk, version)[1] == 1
    assert measured(other, theirs) == (D(0), 0)


def test_a_testnet_account_has_no_count(owner: Engine, risk_url: str) -> None:  # noqa: F811
    desk = Practice(owner, risk_url, "testnet")
    seen: list[PreTrade] = []

    def watch(pre: PreTrade) -> PreTrade:
        seen.append(pre)
        return pre

    app = create_app(
        desk.engine,
        TEST_KEY,
        environment=paper,
        limits=LIMITS,
        practice_filters=FILTERS,
        gate=GATE,
        adjust=watch,
    )
    desk.client = signing_client(app)
    desk.ask()
    assert seen[0].gate_inputs.consecutive_losses is None
    assert seen[0].gate_inputs.allocation_loss_fraction is None


def test_the_lowest_equity_is_found_on_every_day_since_the_start(
    desk: Practice, account: Account
) -> None:
    """The first day from its own values, later days from the lowest of each."""
    version = approve(account, ago="3 days")
    ((start,),) = account.run(
        "SELECT max(effective_at) FROM config_approvals WHERE account_id = :a"
    )
    midnight = datetime.combine(start.astimezone(UTC).date(), time(), tzinfo=UTC)

    def add(at: datetime, equity: int) -> None:
        account.run(
            "INSERT INTO equity_snapshots (account_id, kind, equity, taken_at, trading_day, source)"
            " VALUES (:a, 'periodic', :e, :t, :d, 'simulated')",
            e=equity,
            t=at,
            d=at.date(),
        )

    add(start - timedelta(seconds=1), 9000)  # before the start: only what it began with
    add(start, 10000)
    assert measured(desk, version) == (D(0), 0)
    add(start + timedelta(microseconds=1), 9990)
    assert measured(desk, version)[0] == D(10) / 2500
    add(midnight + timedelta(days=1), 9980)
    assert measured(desk, version)[0] == D(20) / 2500
    add(midnight + timedelta(days=2, hours=23), 9970)
    add(midnight + timedelta(days=3), 9975)
    assert measured(desk, version)[0] == D(30) / 2500
    lows = "SELECT count(*) FROM equity_day_lows WHERE account_id = :a AND trading_day < :d"
    assert account.run(lows, d=midnight.date() + timedelta(days=4))[0][0] == 4
