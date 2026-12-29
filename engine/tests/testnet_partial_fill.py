"""S4-10 (#68): the partial-fill case, apart from the network, so that CI can test it.

:func:`plan` decides the one order from the best ask, or says why there is none. :func:`check`
places it through the client it is given and checks what came back. Only
``test_testnet_orders.py`` gives it a real testnet client, on the owner's machine, after the
owner's written word for that run.

:class:`NoPartialFill` means that no partial fill happened. The caller skips with its reason: that
is no evidence, and never a pass. Nothing here tries a second time, or with more money.
"""

from __future__ import annotations

from collections.abc import Iterable
from decimal import ROUND_UP, Decimal
from typing import Final

from engine.execution.client import OrderRequest, TestnetClient
from engine.execution.states import TERMINAL, State

PAIR: Final = "BTC/USDT"
STEP: Final = Decimal("0.00001")
TICK: Final = Decimal("0.01")
NOTIONAL: Final = Decimal(12)  # a little above the testnet's minimum notional
CEILING: Final = 3 * NOTIONAL  # the most one order here may be worth, as in the amend case


class NoPartialFill(Exception):  # noqa: N818 - an outcome, not an error
    """The order was not made, or was not filled in part. The reason is safe to print."""


def plan(ask_price: Decimal, ask_quantity: Decimal, client_order_id: str) -> OrderRequest:
    """A buy at the best ask for all it offers plus one smallest order, which has to wait."""
    if not (ask_price.is_finite() and ask_quantity.is_finite()):
        raise NoPartialFill("the best ask could not be read")
    if ask_price <= 0 or ask_quantity <= 0:
        raise NoPartialFill("nobody is selling")
    price = ask_price.quantize(TICK, rounding=ROUND_UP)
    rest = (NOTIONAL / price).quantize(STEP, rounding=ROUND_UP)
    quantity = ask_quantity.quantize(STEP, rounding=ROUND_UP) + rest
    if quantity * price > CEILING:
        raise NoPartialFill(f"the best ask offers too much for the ceiling of {CEILING} USDT")
    return OrderRequest(PAIR, "buy", "limit", quantity, client_order_id, price=price)


def check(client: TestnetClient, order: OrderRequest) -> None:
    """Place ``order`` once; it must be partly filled, and the filled part must survive a cancel."""
    placed = client.place(order)
    seen = client.lookup(PAIR, order.client_order_id)
    assert seen is not None, "the order that was placed is not found"
    if seen.state == State.FILLED:
        raise NoPartialFill("the book changed: the order was filled in full")
    if seen.state == State.SUBMITTED and seen.filled == 0:
        raise NoPartialFill("the book changed: nothing was filled")

    assert seen.state == State.PARTIALLY_FILLED
    assert Decimal(0) < seen.filled < order.quantity
    trades = {t.trade_id: t.quantity for t in client.fills(PAIR, placed.exchange_order_id)}
    now = client.lookup(PAIR, order.client_order_id)
    assert now is not None, "the order is gone"
    if now.filled != seen.filled:
        raise NoPartialFill("the rest kept filling while the trades were read")
    assert sum(trades.values(), Decimal(0)) == seen.filled

    cancelled = client.cancel(PAIR, order.client_order_id)
    if cancelled.filled > seen.filled:
        raise NoPartialFill("the rest kept filling before the cancel arrived")
    assert cancelled.state == State.CANCELLED
    assert cancelled.filled == seen.filled
    after = {t.trade_id: t.quantity for t in client.fills(PAIR, placed.exchange_order_id)}
    assert after == trades


def cancel_open(client: TestnetClient, client_order_ids: Iterable[str]) -> None:
    """Never leave an order behind, a partly filled one included."""
    for cid in client_order_ids:
        found = client.lookup(PAIR, cid)
        if found is not None and found.state not in TERMINAL:
            client.cancel(PAIR, cid)
