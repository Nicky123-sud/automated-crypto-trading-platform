"""S4-10 testnet integration: real orders on the Binance Spot **Testnet** (A46).

**Owner's machine only, and only with the owner's written authorisation of these runs** (A21,
constitution section 10). Every test here is marked ``testnet_orders`` and skipped unless both
``TESTNET_ORDERS=1`` and the testnet key variables are set. CI sets neither and never runs them.

    TESTNET_ORDERS=1 BINANCE_TESTNET_API_KEY=... BINANCE_TESTNET_API_SECRET=... \\
        uv run pytest -q engine/tests -m testnet_orders

The key passes keycheck first (``TestnetClient.from_env``). Orders are BTC/USDT, near the exchange
minimum, priced far below the market so they rest unfilled (except the two fill cases), and every
order a test leaves open is cancelled at the end. A skipped partial-fill case is no evidence.
Evidence goes in the progress register as outcomes and counts only: never an order id, an account
identifier or a balance.
"""

from __future__ import annotations

import json
import os
import secrets
import urllib.request
from collections.abc import Iterator
from decimal import ROUND_DOWN, ROUND_UP, Decimal

import pytest

from engine.execution import order_ids
from engine.execution.client import OrderRequest, TestnetClient
from engine.execution.hosts import TESTNET_BASE, require_allowed
from engine.execution.states import State

from .testnet_partial_fill import (
    NOTIONAL,
    PAIR,
    STEP,
    TICK,
    NoPartialFill,
    cancel_open,
    check,
    plan,
)

pytestmark = [
    pytest.mark.testnet_orders,
    pytest.mark.skipif(
        os.environ.get("TESTNET_ORDERS") != "1"
        or not os.environ.get("BINANCE_TESTNET_API_KEY")
        or not os.environ.get("BINANCE_TESTNET_API_SECRET"),
        reason="testnet orders run only on the owner's machine with TESTNET_ORDERS=1 and a key",
    ),
]


def public(path: str) -> dict[str, str]:
    url = require_allowed(f"{TESTNET_BASE}/api/v3/{path}?symbol=BTCUSDT")
    with urllib.request.urlopen(url, timeout=10) as answer:  # noqa: S310 - the testnet host
        body: dict[str, str] = json.loads(answer.read())
        return body


def last_price() -> Decimal:
    return Decimal(public("ticker/price")["price"])


def resting_buy(scope: str) -> OrderRequest:
    """A limit buy at half the market: it rests, unfilled, until cancelled."""
    price = (last_price() / 2).quantize(TICK, rounding=ROUND_DOWN)
    quantity = (NOTIONAL / price).quantize(STEP, rounding=ROUND_UP)
    cid = order_ids.client_order_id("s4-10-testnet", secrets.token_hex(8), scope)
    return OrderRequest(PAIR, "buy", "limit", quantity, cid, price=price)


@pytest.fixture
def testnet() -> Iterator[tuple[TestnetClient, list[str]]]:
    client = TestnetClient.from_env()
    opened: list[str] = []
    yield client, opened
    cancel_open(client, opened)


def test_a_duplicate_request_places_exactly_one_order(
    testnet: tuple[TestnetClient, list[str]],
) -> None:
    client, opened = testnet
    order = resting_buy("dup")
    opened.append(order.client_order_id)
    first = client.place(order)
    second = client.place(order)
    assert first.exchange_order_id == second.exchange_order_id
    assert client.sends == 1


def test_a_restart_mid_order_finds_the_one_order(testnet: tuple[TestnetClient, list[str]]) -> None:
    client, opened = testnet
    order = resting_buy("restart")
    opened.append(order.client_order_id)
    placed = client.place(order)
    restarted = TestnetClient.from_env()  # a new process: no memory of the first send
    again = restarted.place(order)
    assert again.exchange_order_id == placed.exchange_order_id
    assert restarted.sends == 0


def test_amend_down_then_cancel(testnet: tuple[TestnetClient, list[str]]) -> None:
    """keepPriority only reduces a quantity: place at three times the minimum, amend to two."""
    client, opened = testnet
    base = resting_buy("amend")
    order = OrderRequest(
        PAIR, "buy", "limit", base.quantity * 3, base.client_order_id, price=base.price
    )
    opened.append(order.client_order_id)
    client.place(order)
    amended = client.amend_quantity(PAIR, order.client_order_id, base.quantity * 2)
    assert amended.quantity == base.quantity * 2
    assert client.cancel(PAIR, order.client_order_id).state == State.CANCELLED


def test_a_fill_is_read_back_in_full(testnet: tuple[TestnetClient, list[str]]) -> None:
    """A marketable order at the minimum: whether the testnet fills it in one trade or several
    (a partial fill), the recorded trades add up to the executed quantity."""
    client, opened = testnet
    price = (last_price() * Decimal("1.01")).quantize(TICK, rounding=ROUND_UP)
    quantity = (NOTIONAL / price).quantize(STEP, rounding=ROUND_UP)
    cid = order_ids.client_order_id("s4-10-testnet", secrets.token_hex(8), "fill")
    opened.append(cid)
    placed = client.place(OrderRequest(PAIR, "buy", "limit", quantity, cid, price=price))
    seen = client.lookup(PAIR, cid)
    assert seen is not None
    trades = client.fills(PAIR, placed.exchange_order_id)
    assert sum((t.quantity for t in trades), Decimal(0)) == seen.filled


def test_a_partial_fill_keeps_its_filled_part_when_the_rest_is_cancelled(
    testnet: tuple[TestnetClient, list[str]],
) -> None:
    """A skip here means that no partial fill happened: the criterion stays "not run"."""
    client, opened = testnet
    cid = order_ids.client_order_id("s4-10-testnet", secrets.token_hex(8), "partial")
    ask = public("ticker/bookTicker")
    try:
        order = plan(Decimal(ask["askPrice"]), Decimal(ask["askQty"]), cid)
        opened.append(cid)
        check(client, order)
    except NoPartialFill as reason:
        pytest.skip(f"no partial fill happened, not evidence: {reason}")
