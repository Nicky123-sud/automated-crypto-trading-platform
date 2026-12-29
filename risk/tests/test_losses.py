"""S4-28 (#426): the arithmetic of a strategy's losses since its approval. Synthetic numbers."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Any

import pytest
from hypothesis import given
from hypothesis import strategies as st
from riskengine.losses import Fill, fraction_lost, longest_run

D = Decimal
START = datetime(2026, 12, 29, 12, tzinfo=UTC)
OURS = "ema_rsi_trend"
BTC, ETH = "BTC/USDT", "ETH/USDT"


def buy(quantity: str = "1", price: str = "100", **changes: Any) -> Fill:
    base: dict[str, Any] = {
        "symbol": BTC,
        "fee": D(0),
        "recorded_at": START,
        "strategy": OURS,
        **changes,
    }
    return Fill(side="buy", quantity=D(quantity), price=D(price), **base)


def sell(quantity: str = "1", price: str = "90", **changes: Any) -> Fill:
    base: dict[str, Any] = {
        "symbol": BTC,
        "fee": D(0),
        "recorded_at": START,
        "strategy": None,
        **changes,
    }
    return Fill(side="sell", quantity=D(quantity), price=D(price), **base)


def trades(results: str) -> list[Fill]:
    """One trade per letter: ``l`` a loss, ``w`` a win, ``e`` exactly even."""
    price = {"l": "90", "w": "110", "e": "100"}
    return [fill for r in results for fill in (buy(), sell(price=price[r]))]


@pytest.mark.parametrize(
    ("results", "run"),
    [("", 0), ("w", 0), ("l", 1), ("ll", 2), ("lwl", 1), ("lel", 1), ("lllw", 3), ("lwllwl", 2)],
)
def test_the_longest_run_stays_after_a_win(results: str, run: int) -> None:
    assert longest_run(trades(results), OURS, START) == run


def test_fees_make_an_even_trade_a_loss() -> None:
    assert longest_run([buy(), sell(price="100", fee=D("0.01"))], OURS, START) == 1
    assert longest_run([buy(fee=D("0.01")), sell(price="100")], OURS, START) == 1


def test_a_trade_filled_in_parts_counts_once_when_nothing_is_held() -> None:
    parts = [buy("0.4"), buy("0.6"), sell("0.5", "80")]
    assert longest_run(parts, OURS, START) == 0  # still open: equity shows its loss
    assert longest_run([*parts, sell("0.5", "119")], OURS, START) == 1
    assert longest_run([*parts, sell("0.5", "121")], OURS, START) == 0


def test_pairs_are_counted_together_in_the_order_they_closed() -> None:
    mixed = [buy(), buy(symbol=ETH), sell(), sell(symbol=ETH, price="80")]
    assert longest_run(mixed, OURS, START) == 2


def test_only_trades_that_ended_since_the_start_count() -> None:
    earlier: Any = {"recorded_at": START - timedelta(microseconds=1)}
    assert longest_run([buy(**earlier), sell(**earlier)], OURS, START) == 0
    assert longest_run([buy(**earlier), sell()], OURS, START) == 1


@pytest.mark.parametrize("closed", [True, False])
def test_another_strategys_position_since_the_start_makes_it_unknown(closed: bool) -> None:
    theirs = [buy("0.5", strategy="other"), *([sell("0.5")] if closed else [])]
    assert longest_run(theirs, OURS, START) is None
    both = [buy("0.5"), *theirs]
    assert longest_run(both, OURS, START) is None


def test_another_strategys_position_that_ended_before_the_start_is_no_matter() -> None:
    earlier: Any = {"recorded_at": START - timedelta(seconds=1)}
    before = [buy(strategy="other", **earlier), sell(**earlier)]
    assert longest_run([*before, *trades("l")], OURS, START) == 1


def test_fills_that_sell_more_than_they_bought_are_unknown() -> None:
    assert longest_run([buy(), sell("1.1")], OURS, START) is None


@pytest.mark.parametrize(
    ("before", "first", "lowest", "lost"),
    [
        (None, "10000", "10000", "0"),
        (None, "10000", "9950", "0.02"),  # 50 of the 2,500 it may use
        ("10000", "9980", "9950", "0.02"),  # a fall while the feed was off counts
        ("9000", "10000", "9950", "0.02"),  # an old lower value hides nothing
        (None, "10000", "10400", "0"),
        (None, "10000", "7000", "1.2"),  # more than the share: a gap below every stop
    ],
)
def test_the_loss_is_a_share_of_the_allocation(
    before: str | None, first: str, lowest: str, lost: str
) -> None:
    found = fraction_lost(None if before is None else D(before), D(first), D(lowest), D("0.25"))
    assert found == D(lost)


def test_no_equity_at_the_start_is_unknown() -> None:
    assert fraction_lost(None, D(0), D(0), D("0.25")) is None


@given(st.text("lwe", max_size=12), st.text("lwe", max_size=4))
def test_more_trades_never_end_a_run(first: str, later: str) -> None:
    before = longest_run(trades(first), OURS, START)
    after = longest_run(trades(first + later), OURS, START)
    assert before is not None and after is not None and after >= before
