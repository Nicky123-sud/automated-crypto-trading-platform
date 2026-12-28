"""S4-28 (#426): the average true range, by hand."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal

import pytest

from tradecore.money import MoneyError
from tradecore.volatility import ATR_PERIOD, atr_fraction, true_range

D = Decimal


@dataclass(frozen=True)
class Bar:
    high: Decimal
    low: Decimal
    close: Decimal


@pytest.mark.parametrize(
    ("bar", "previous", "expected"),
    [
        (Bar(D(110), D(100), D(105)), D(105), D(10)),  # its own range
        (Bar(D(110), D(100), D(105)), D(90), D(20)),  # a jump up from the last close
        (Bar(D(110), D(100), D(105)), D(125), D(25)),  # a fall from it
    ],
)
def test_the_true_range_includes_the_jump_from_the_last_close(
    bar: Bar, previous: Decimal, expected: Decimal
) -> None:
    assert true_range(bar, previous) == expected


def test_the_fraction_is_the_mean_of_14_ranges_over_the_last_close() -> None:
    first = Bar(D(1000), D(1), D(100))  # only its close counts
    calm = [Bar(D(101), D(99), D(100))] * (ATR_PERIOD - 1)
    last = Bar(D(116), D(100), D(200))
    assert atr_fraction([first, *calm, last]) == (D(2) * 13 + D(16)) / 14 / 200


def test_older_candles_do_not_count() -> None:
    bars = [Bar(D(100 + i), D(90), D(95)) for i in range(ATR_PERIOD + 1)]
    assert atr_fraction([Bar(D(9999), D(1), D(5000)), *bars]) == atr_fraction(bars)


def test_too_few_candles_raise() -> None:
    with pytest.raises(MoneyError):
        atr_fraction([Bar(D(2), D(1), D(1))] * ATR_PERIOD)
