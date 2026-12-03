from decimal import Decimal

import pytest
from hypothesis import given
from hypothesis import strategies as st

from tradecore.money import (
    MoneyError,
    SymbolRules,
    ceil_to_increment,
    floor_to_increment,
    to_decimal,
)

RULES = SymbolRules(
    symbol="BTC/USDT",
    tick_size=Decimal("0.01"),
    step_size=Decimal("0.00001"),
    min_qty=Decimal("0.00001"),
    min_notional=Decimal("5"),
)
decimals = st.decimals(min_value=Decimal("0"), max_value=Decimal("1e9"), places=8)
increments = st.sampled_from([Decimal("0.01"), Decimal("0.00001"), Decimal("1"), Decimal("0.5")])


@pytest.mark.parametrize("bad", [0.1, float("nan"), True, None, [1]])
def test_to_decimal_refuses_non_decimal_types(bad: object) -> None:
    with pytest.raises(MoneyError):
        to_decimal(bad)  # type: ignore[arg-type]


@pytest.mark.parametrize("bad", ["NaN", "Infinity", "-Infinity", "abc", ""])
def test_to_decimal_refuses_non_finite_and_garbage(bad: str) -> None:
    with pytest.raises(MoneyError):
        to_decimal(bad)


def test_to_decimal_accepts_exact_values() -> None:
    assert to_decimal("0.1") + to_decimal("0.2") == Decimal("0.3")
    assert to_decimal(5) == Decimal(5)
    assert to_decimal(Decimal("1.50")) == Decimal("1.50")


@given(value=decimals, inc=increments)
def test_floor_and_ceil_bracket_the_value(value: Decimal, inc: Decimal) -> None:
    lo, hi = floor_to_increment(value, inc), ceil_to_increment(value, inc)
    assert lo <= value <= hi
    assert hi - lo in (Decimal(0), inc)
    assert lo % inc == 0
    assert hi % inc == 0


@pytest.mark.parametrize("inc", [Decimal(0), Decimal(-1)])
def test_increment_must_be_positive(inc: Decimal) -> None:
    with pytest.raises(MoneyError):
        floor_to_increment(Decimal(1), inc)


def test_known_rounding() -> None:
    assert RULES.round_quantity(Decimal("0.123456789")) == Decimal("0.12345")
    assert RULES.round_price_down(Decimal("65432.129")) == Decimal("65432.12")
    assert RULES.round_price_up(Decimal("65432.121")) == Decimal("65432.13")


def test_minimums() -> None:
    assert RULES.meets_minimums(Decimal("0.0001"), Decimal("60000"))  # 6 USDT
    assert not RULES.meets_minimums(Decimal("0.00005"), Decimal("60000"))  # 3 USDT
    assert not RULES.meets_minimums(Decimal("0.000001"), Decimal("1e9"))  # below min_qty


@pytest.mark.parametrize(
    "field", [{"tick_size": Decimal(0)}, {"step_size": Decimal(-1)}, {"min_qty": Decimal(-1)}]
)
def test_symbol_rules_validation(field: dict[str, Decimal]) -> None:
    base = {
        "symbol": "X",
        "tick_size": Decimal("0.01"),
        "step_size": Decimal("0.1"),
        "min_qty": Decimal(0),
        "min_notional": Decimal(0),
    }
    with pytest.raises(MoneyError):
        SymbolRules(**{**base, **field})  # type: ignore[arg-type]


def test_price_must_be_positive() -> None:
    with pytest.raises(MoneyError):
        RULES.round_price_down(Decimal(0))
