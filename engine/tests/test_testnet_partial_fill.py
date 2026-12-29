"""S4-10 (#68): the partial-fill case of the testnet tests, against the mocked exchange.

No network and no key, so CI runs it. It shows which order the case would place, when it places
none, and that only a real partial fill can pass.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from decimal import Decimal
from typing import Any

import pytest

from engine.execution.client import Response

from .test_execution import CID, FakeExchange, client
from .testnet_partial_fill import CEILING, NOTIONAL, NoPartialFill, cancel_open, check, plan

D = Decimal
ASK = D("80000.00")


def trade(number: int, quantity: str) -> dict[str, Any]:
    return {
        "id": number,
        "qty": quantity,
        "price": "80000.00",
        "commission": "0",
        "commissionAsset": "BTC",
        "time": 1_700_000_000_123,
    }


def partly(**changes: Any) -> FakeExchange:
    """The book takes 0.0002 of the order in two trades, and the rest waits."""
    return FakeExchange(
        **{
            "fill_on_create": "PARTIALLY_FILLED",
            "executed": "0.0002",
            "trades": [trade(1, "0.00015"), trade(2, "0.00005")],
            **changes,
        }
    )


@dataclass
class Moves(FakeExchange):
    """``change`` happens just before request number ``at`` (1 is the first)."""

    at: int = 0
    change: Callable[[], object] = lambda: None

    def __call__(self, method: str, url: str, headers: Mapping[str, str], timeout: int) -> Response:
        if len(self.requests) + 1 == self.at:
            self.change()
        return super().__call__(method, url, headers, timeout)


def moving(at: int, **order: str) -> Moves:
    """The order looks like ``order`` from request ``at`` on; with none, its last trade is gone."""
    exchange = Moves(at=at, **vars(partly()))
    if order:
        exchange.change = lambda: exchange.orders[CID].update(order)
    else:
        exchange.change = exchange.trades.pop
    return exchange


# The size and the decision to place nothing -------------------------------------------------------


def test_the_order_is_what_the_best_ask_offers_plus_one_smallest_order() -> None:
    order = plan(ASK, D("0.0002"), CID)
    assert (order.side, order.order_type, order.price) == ("buy", "limit", ASK)
    assert order.quantity == D("0.0002") + NOTIONAL / ASK == D("0.00035")
    assert order.quantity * ASK <= CEILING


def test_the_rest_is_never_below_the_smallest_order() -> None:
    price = D("81234.56")
    order = plan(price, D("0.00001"), CID)
    assert (order.quantity - D("0.00001")) * price >= NOTIONAL


def test_the_ceiling_is_36_usdt_of_testnet_money_for_the_whole_order() -> None:
    assert CEILING == 36
    assert plan(ASK, D("0.0003"), CID).quantity * ASK == CEILING  # exactly the ceiling
    with pytest.raises(NoPartialFill, match="ceiling of 36 USDT"):
        plan(ASK, D("0.00031"), CID)


@pytest.mark.parametrize(
    ("price", "quantity"),
    [("0", "1"), ("80000", "0"), ("-1", "1"), ("NaN", "1"), ("80000", "Infinity")],
)
def test_a_book_that_offers_nothing_places_nothing(price: str, quantity: str) -> None:
    with pytest.raises(NoPartialFill):
        plan(D(price), D(quantity), CID)


# What the case accepts ----------------------------------------------------------------------------

ORDER = plan(ASK, D("0.0002"), CID)


def test_a_partial_fill_passes_and_its_rest_is_cancelled() -> None:
    exchange = partly()
    check(client(exchange), ORDER)
    assert exchange.sends() == 1
    assert exchange.orders[CID]["status"] == "CANCELED"
    assert exchange.orders[CID]["executedQty"] == "0.0002"


@pytest.mark.parametrize(
    ("status", "executed"), [("FILLED", "0.00035"), ("NEW", "0")], ids=["in full", "not at all"]
)
def test_no_partial_fill_is_never_a_pass_nor_tried_again(status: str, executed: str) -> None:
    exchange = partly(fill_on_create=status, executed=executed)
    with pytest.raises(NoPartialFill, match="the book changed"):
        check(client(exchange), ORDER)
    assert exchange.sends() == 1


# The requests are: look up, place, look up, trades, look up, then the cancel's look up and delete.
@pytest.mark.parametrize("at", [5, 6, 7])
def test_a_rest_that_fills_meanwhile_is_no_evidence(at: int) -> None:
    exchange = moving(at, status="FILLED", executedQty="0.00035")
    with pytest.raises(NoPartialFill, match="kept filling"):
        check(client(exchange), ORDER)
    assert exchange.sends() == 1


@pytest.mark.parametrize(
    "exchange",
    [
        partly(trades=[trade(1, "0.0001")]),  # the trades do not add up
        partly(trades=[]),
        moving(7, executedQty="0.0001"),  # the cancel loses a part of the fill
        moving(8),  # a trade disappears after the cancel
    ],
    ids=["too little", "no trades", "fill shrinks", "trade disappears"],
)
def test_a_wrong_answer_fails(exchange: FakeExchange) -> None:
    with pytest.raises(AssertionError):
        check(client(exchange), ORDER)


def test_the_clean_up_cancels_the_rest_after_a_failure_in_the_middle() -> None:
    exchange = partly(trades=[])
    c = client(exchange)
    with pytest.raises(AssertionError):
        check(c, ORDER)
    assert exchange.orders[CID]["status"] == "PARTIALLY_FILLED"
    cancel_open(c, [CID, CID.replace("A", "B") + "X"])  # the second was never placed
    assert exchange.orders[CID]["status"] == "CANCELED"
