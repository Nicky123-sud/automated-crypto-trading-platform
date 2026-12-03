from decimal import Decimal
from pathlib import Path

import pytest
from hypothesis import assume, given
from hypothesis import strategies as st

from tradecore.config import load_risk_config
from tradecore.money import MoneyError, SymbolRules
from tradecore.sizing import Rejection, size_long_position

REPO_ROOT = Path(__file__).resolve().parents[3]
RULES = SymbolRules(
    symbol="BTC/USDT",
    tick_size=Decimal("0.01"),
    step_size=Decimal("0.00001"),
    min_qty=Decimal("0.00001"),
    min_notional=Decimal("5"),
)
RISK = load_risk_config(REPO_ROOT / "config" / "risk.toml").risk_per_trade


def test_risk_fraction_comes_from_config() -> None:
    assert Decimal("0.005") == RISK


def test_known_answer() -> None:
    # 10,000 USDT equity, 0.5% risk = 50 USDT. Entry 60,000, stop 58,800 (2%), no fees.
    # 50 / 1,200 = 0.041666... -> rounded down to 0.04166 BTC.
    result = size_long_position(
        equity=Decimal("10000"),
        risk_per_trade=RISK,
        entry_price=Decimal("60000"),
        stop_price=Decimal("58800"),
        fee_rate=Decimal(0),
        rules=RULES,
    )
    assert result.accepted
    assert result.quantity == Decimal("0.04166")
    assert result.risk_budget == Decimal("50.000")
    assert result.risk_at_stop == Decimal("49.99200")
    assert result.notional == Decimal("2499.60000")


def test_fees_reduce_size() -> None:
    kwargs = {
        "equity": Decimal("10000"),
        "risk_per_trade": RISK,
        "entry_price": Decimal("60000"),
        "stop_price": Decimal("58800"),
        "rules": RULES,
    }
    no_fee = size_long_position(fee_rate=Decimal(0), **kwargs)  # type: ignore[arg-type]
    with_fee = size_long_position(fee_rate=Decimal("0.001"), **kwargs)  # type: ignore[arg-type]
    assert with_fee.quantity < no_fee.quantity
    assert with_fee.risk_at_stop <= with_fee.risk_budget


def test_never_more_than_equity_can_buy() -> None:
    # A very tight stop would size far beyond equity; spot has no leverage.
    result = size_long_position(
        equity=Decimal("1000"),
        risk_per_trade=RISK,
        entry_price=Decimal("100"),
        stop_price=Decimal("99.99"),
        fee_rate=Decimal("0.001"),
        rules=SymbolRules("X/USDT", Decimal("0.01"), Decimal("0.01"), Decimal("0.01"), Decimal(5)),
    )
    assert result.accepted
    assert result.notional * Decimal("1.001") <= Decimal("1000")


def test_rejects_below_exchange_minimum() -> None:
    result = size_long_position(
        equity=Decimal("100"),
        risk_per_trade=RISK,
        entry_price=Decimal("60000"),
        stop_price=Decimal("30000"),
        fee_rate=Decimal(0),
        rules=RULES,
    )
    # 0.5 USDT budget / 30,000 -> 0.0000166 -> 0.00001 BTC = 0.6 USDT notional < 5 USDT minimum.
    assert result.rejection is Rejection.BELOW_EXCHANGE_MINIMUM
    assert result.quantity == 0


def test_rejects_zero_after_rounding() -> None:
    result = size_long_position(
        equity=Decimal("10"),
        risk_per_trade=RISK,
        entry_price=Decimal("60000"),
        stop_price=Decimal("1"),
        fee_rate=Decimal(0),
        rules=RULES,
    )
    assert result.rejection is Rejection.ZERO_AFTER_ROUNDING
    assert not result.accepted


@pytest.mark.parametrize(
    "override",
    [
        {"equity": Decimal(0)},
        {"equity": Decimal(-1)},
        {"risk_per_trade": Decimal(0)},
        {"risk_per_trade": Decimal(1)},
        {"entry_price": Decimal(0)},
        {"stop_price": Decimal(0)},
        {"stop_price": Decimal("60000")},
        {"stop_price": Decimal("61000")},
        {"fee_rate": Decimal(-1)},
        {"fee_rate": Decimal(1)},
        {"equity": 10000.0},
        {"equity": Decimal("NaN")},
        {"entry_price": Decimal("Infinity")},
    ],
)
def test_invalid_inputs_raise(override: dict[str, object]) -> None:
    kwargs: dict[str, object] = {
        "equity": Decimal("10000"),
        "risk_per_trade": RISK,
        "entry_price": Decimal("60000"),
        "stop_price": Decimal("58800"),
        "fee_rate": Decimal("0.001"),
        "rules": RULES,
    }
    with pytest.raises(MoneyError):
        size_long_position(**{**kwargs, **override})  # type: ignore[arg-type]


money = st.decimals(min_value=Decimal("0.01"), max_value=Decimal("1e9"), places=2)


@given(
    equity=money,
    entry=st.decimals(min_value=Decimal("0.01"), max_value=Decimal("1e6"), places=2),
    stop_fraction=st.decimals(min_value=Decimal("0.0001"), max_value=Decimal("0.9999"), places=4),
    fee=st.sampled_from([Decimal(0), Decimal("0.001"), Decimal("0.0075")]),
)
def test_properties(equity: Decimal, entry: Decimal, stop_fraction: Decimal, fee: Decimal) -> None:
    stop = (entry * (Decimal(1) - stop_fraction)).quantize(Decimal("0.00000001"))
    assume(Decimal(0) < stop < entry)
    result = size_long_position(
        equity=equity,
        risk_per_trade=RISK,
        entry_price=entry,
        stop_price=stop,
        fee_rate=fee,
        rules=RULES,
    )
    assert result.risk_at_stop <= result.risk_budget
    assert result.quantity >= 0
    assert result.quantity % RULES.step_size == 0
    assert result.notional * (Decimal(1) + fee) <= equity
    if result.accepted:
        assert RULES.meets_minimums(result.quantity, entry)
    else:
        assert result.quantity == 0
