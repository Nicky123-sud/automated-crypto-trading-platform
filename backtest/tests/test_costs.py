"""The cost model (S3-03): known answers, doubled costs, fail-closed inputs, properties."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path

import pytest
from backtest.costs import (
    CostBreakdown,
    FillContext,
    NoCost,
    RealisticCosts,
    SlippageParams,
    SpreadTable,
    load_fee_table,
)
from backtest.fills import Candle, simulate
from backtest.intents import Intent
from backtest_synthetic import minutes_of
from hypothesis import given, settings
from hypothesis import strategies as st

from tradecore.money import MoneyError, SymbolRules

D = Decimal
FEES_FILE = Path(__file__).resolve().parents[1] / "fees" / "binance_spot_v1.toml"
FEES = load_fee_table(FEES_FILE)
AT = datetime(2026, 1, 1, 14, 30, tzinfo=UTC)
SPREADS = SpreadTable({"BTC/USDT": {14: D("0.0001"), 3: D("0.0003"), 9: D("0.0002")}})
SLIP = SlippageParams(k=D("0.5"), alpha=D("0.5"), version="synthetic")


def model(multiplier: int = 1) -> RealisticCosts:
    return RealisticCosts(FEES, SPREADS, SLIP, multiplier)


def ctx(**overrides: object) -> FillContext:
    base = {
        "symbol": "BTC/USDT",
        "side": "buy",
        "kind": "limit",
        "price": D("100"),
        "quantity": D("4"),
        "at": AT,
        "volume": D("400"),
        "atr": D("2"),
    }
    base.update(overrides)
    return FillContext(**base)  # type: ignore[arg-type]


# Known answers ----------------------------------------------------------------------------------


def test_the_fee_table_reads_as_exact_decimals() -> None:
    assert FEES.version == "binance_spot_v1"
    assert FEES.maker == D("0.001") and FEES.taker == D("0.001")
    assert "Provisional until O2" in FEES.status and FEES.source.startswith("https://")


def test_known_answer_for_one_fill() -> None:
    # notional 400; fee 0.1% = 0.4; half-spread 0.01% at 14h = 0.04;
    # slippage per unit 0.5 * 2 * (4/400)**0.5 = 0.1, times 4 units = 0.4
    costs = model().costs(ctx())
    assert costs == CostBreakdown(D("0.400"), D("0.0400"), D("0.4"), D("0.8400"))


def test_maker_for_limits_taker_for_market_and_stop() -> None:
    table = FEES.__class__(FEES.version, D("0.001"), D("0.002"), "", "", "")
    priced = RealisticCosts(table, SPREADS, SLIP)
    assert priced.costs(ctx(kind="limit")).fee == D("0.400")  # type: ignore[union-attr]
    assert priced.costs(ctx(kind="market")).fee == D("0.800")  # type: ignore[union-attr]
    assert priced.costs(ctx(kind="stop")).fee == D("0.800")  # type: ignore[union-attr]


def test_a_multiplier_of_two_doubles_every_component_exactly() -> None:
    single, double = model(1).costs(ctx()), model(2).costs(ctx())
    assert single is not None and double is not None
    for field in ("fee", "half_spread", "slippage", "total"):
        assert getattr(double, field) == 2 * getattr(single, field), field


def test_the_hour_fallback_is_the_symbols_median() -> None:
    at_unknown_hour = model().costs(ctx(at=AT.replace(hour=20)))
    assert at_unknown_hour is not None
    assert at_unknown_hour.half_spread == D("400") * D("0.0002")  # median of 1, 2, 3 bp


def test_round_trip_is_entry_plus_exit_as_taker() -> None:
    rt = model().round_trip_cost(
        "BTC/USDT", D("4"), AT, price=D("100"), volume=D("400"), atr=D("2")
    )
    assert rt == CostBreakdown(D("0.800"), D("0.0800"), D("0.8"), D("1.6800"))
    assert (
        model().round_trip_cost("ETH/USDT", D("4"), AT, price=D("100"), volume=D("400"), atr=D("2"))
        is None
    )


def test_the_name_carries_both_versions_and_the_multiplier() -> None:
    assert model(2).name == "binance_spot_v1+synthetic+x2"
    assert NoCost().name == "none" and NoCost().costs(ctx()).total == 0  # type: ignore[union-attr]


# Fail closed ------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "overrides",
    [{"volume": None}, {"volume": D(0)}, {"atr": None}, {"atr": D(0)}, {"symbol": "ETH/USDT"}],
)
def test_missing_volume_atr_or_spread_refuses_never_zero(overrides: dict[str, object]) -> None:
    assert model().costs(ctx(**overrides)) is None


def test_a_symbol_without_spread_data_fails_construction() -> None:
    with pytest.raises(MoneyError, match="no spread data"):
        SpreadTable({"BTC/USDT": {}})
    with pytest.raises(MoneyError, match="out of range"):
        SpreadTable({"BTC/USDT": {24: D("0.1")}})


@pytest.mark.parametrize(
    ("text", "match"),
    [
        ('version = "binance_spot_v9"\nmaker = 0.001\ntaker = 0.001\n', "unknown fee table"),
        ('version = "binance_spot_v1"\nmaker = -0.001\ntaker = 0.001\n', "maker"),
        ('version = "binance_spot_v1"\nmaker = true\ntaker = 0.001\n', "maker"),
        ('version = "binance_spot_v1"\ntaker = 0.001\n', "maker"),
    ],
)
def test_bad_fee_tables_are_refused(tmp_path: Path, text: str, match: str) -> None:
    path = tmp_path / "fees.toml"
    path.write_text(text, encoding="utf-8")
    with pytest.raises(MoneyError, match=match):
        load_fee_table(path)


def test_bad_parameters_are_refused() -> None:
    with pytest.raises(MoneyError):
        SlippageParams(D("-1"), D("0.5"), "x")
    with pytest.raises(MoneyError):
        SlippageParams(D("1"), D("0"), "x")
    with pytest.raises(MoneyError):
        SlippageParams(1.5, D("0.5"), "x")  # type: ignore[arg-type]
    with pytest.raises(MoneyError):
        RealisticCosts(FEES, SPREADS, SLIP, multiplier=3)


# Properties -------------------------------------------------------------------------------------

units = st.integers(min_value=1, max_value=10_000).map(lambda n: D(n) / 100)


@settings(max_examples=200, deadline=None)
@given(size=units, more=units, volume=units, atr=units)
def test_costs_are_never_negative_and_grow_with_size(
    size: Decimal, more: Decimal, volume: Decimal, atr: Decimal
) -> None:
    small = model().costs(ctx(quantity=size, volume=volume, atr=atr))
    large = model().costs(ctx(quantity=size + more, volume=volume, atr=atr))
    assert small is not None and large is not None
    for part in (small.fee, small.half_spread, small.slippage, small.total):
        assert part >= 0
    assert large.total > small.total


# Fills carry the breakdown ---------------------------------------------------------------------


def test_every_fill_carries_its_cost_breakdown_and_model_name() -> None:
    t0 = datetime(2026, 1, 1, tzinfo=UTC)
    tf = timedelta(minutes=5)
    series = [
        Candle(t0 + i * tf, D("101"), D("102"), D("99.5"), D("101"), volume=D("500"))
        for i in range(20)
    ] + [Candle(t0 + 20 * tf, D("100"), D("101"), D("94"), D("96"), volume=D("500"))]
    rules = SymbolRules("BTC/USDT", D("0.01"), D("0.001"), D("0.001"), D("1"))
    intent = Intent(
        0,
        "BTC/USDT",
        t0 + 15 * tf,
        "limit",
        D("100.00"),
        D("0.5"),
        D("95.00"),
        t0 + 16 * tf,
        "limit",
        D("110"),
        "roi",
    )
    data, book = {"BTC/USDT": series}, {"BTC/USDT": rules}
    minutes = minutes_of(data)
    (fill,) = simulate([intent], data, book, model(), timeframe=tf, minutes=minutes)
    assert fill.status == "filled" and fill.cost_model == "binance_spot_v1+synthetic+x1"
    assert fill.entry_costs.total > 0 and fill.exit_costs.total > 0
    assert fill.exit_kind == "stop"
    # Without enough history for the ATR, the realistic model refuses: no_data, not zero cost.
    early = Intent(
        1,
        "BTC/USDT",
        t0,
        "limit",
        D("100.00"),
        D("0.5"),
        D("95.00"),
        t0 + tf,
        "limit",
        D("110"),
        "roi",
    )
    (refused,) = simulate([early], data, book, model(), timeframe=tf, minutes=minutes)
    assert refused.status == "no_data" and refused.entry_price is None
