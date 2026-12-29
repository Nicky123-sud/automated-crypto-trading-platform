"""One hand-built candle fixture per fill rule (S3-02, ADR-005)."""

from __future__ import annotations

from dataclasses import replace
from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest
from backtest.costs import NoCost
from backtest.fills import (
    Candle,
    Fill,
    limit_buy_fills,
    limit_sell_fills,
    simulate,
    stop_price,
    to_json,
)
from backtest.intents import Intent

from tradecore.money import MoneyError, SymbolRules

D = Decimal

T0 = datetime(2026, 1, 1, tzinfo=UTC)
TF = timedelta(minutes=5)
RULES = SymbolRules(
    "BTC/USDT", tick_size=D("0.01"), step_size=D("0.001"), min_qty=D("0.001"), min_notional=D("5")
)


def at(i: int) -> datetime:
    return T0 + i * TF


def candle(i: int, o: str, h: str, low: str, c: str) -> Candle:
    return Candle(at(i), D(o), D(h), D(low), D(c))


def intent(**overrides: object) -> Intent:
    base = Intent(
        id=0,
        pair="BTC/USDT",
        entry_time=at(0),
        entry_type="limit",
        entry_price=D("100.00"),
        quantity=D("0.5"),
        stop=D("95.00"),
        exit_time=at(1),
        exit_type="limit",
        exit_price=D("110.00"),
        exit_reason="roi",
    )
    return replace(base, **overrides)  # type: ignore[arg-type]


def run(candles: list[Candle], *intents: Intent, window: int = 1) -> list[Fill]:
    return simulate(
        list(intents) or [intent()],
        {"BTC/USDT": candles},
        {"BTC/USDT": RULES},
        NoCost(),
        timeframe=TF,
        entry_window=window,
    )


# Limit entries: a touch is not a fill; a trade-through is ----------------------------------------


def test_a_touch_does_not_fill_a_limit_buy() -> None:
    series = [candle(0, "101", "102", "100.5", "101"), candle(1, "101", "102", "100.00", "101")]
    (fill,) = run(series)
    assert fill.status == "not_filled" and fill.entry_price is None


def test_a_trade_through_by_one_tick_fills_at_the_limit() -> None:
    series = [
        candle(0, "101", "102", "100.5", "101"),
        candle(1, "101", "102", "99.99", "101"),
        candle(2, "101", "111", "100.5", "110"),
    ]
    (fill,) = run(series)
    assert fill.status == "filled"
    assert fill.entry_time == at(1) and fill.entry_price == D("100.00")


def test_limit_rules_directly() -> None:
    c = candle(0, "100", "105", "95", "101")
    assert limit_buy_fills(c, D("95.01"), D("0.01"))
    assert not limit_buy_fills(c, D("95.00"), D("0.01"))
    assert limit_sell_fills(c, D("104.99"), D("0.01"))
    assert not limit_sell_fills(c, D("105.00"), D("0.01"))


# Entries never fill on Freqtrade's own entry candle -----------------------------------------------


def test_entry_is_no_earlier_than_the_next_candle() -> None:
    series = [candle(0, "100", "101", "90", "95"), candle(1, "101", "102", "100.5", "101")]
    (fill,) = run(series)  # candle 0 traded through, but it is the entry candle itself
    assert fill.status == "not_filled"


def test_the_entry_window_allows_later_candles() -> None:
    series = [
        candle(0, "101", "102", "100.5", "101"),
        candle(1, "101", "102", "100.5", "101"),
        candle(2, "101", "102", "99.5", "101"),
        candle(3, "101", "111", "100.5", "110"),
    ]
    assert run(series, window=1)[0].status == "not_filled"
    assert run(series, window=2)[0].entry_time == at(2)


def test_a_market_entry_fills_at_the_next_open_rounded_up() -> None:
    series = [candle(0, "100", "101", "99", "100"), candle(1, "100.005", "101", "99", "100")]
    (fill,) = run(series, intent(entry_type="market", exit_time=at(5)))
    assert fill.entry_price == D("100.01") and fill.entry_time == at(1)


# Stops ------------------------------------------------------------------------------------------


def test_a_stop_fills_at_the_stop() -> None:
    series = [
        candle(0, "101", "102", "100.5", "101"),
        candle(1, "101", "102", "99.5", "101"),
        candle(2, "100", "101", "94", "96"),
    ]
    (fill,) = run(series)
    assert fill.exit_kind == "stop" and fill.exit_price == D("95.00") and fill.exit_time == at(2)


def test_a_gap_through_the_stop_fills_at_the_open_never_better() -> None:
    series = [
        candle(0, "101", "102", "100.5", "101"),
        candle(1, "101", "102", "99.5", "101"),
        candle(2, "90", "91", "89", "90"),
    ]
    (fill,) = run(series)
    assert fill.exit_price == D("90.00")
    assert stop_price(candle(0, "90", "91", "89", "90"), D("95")) == D("90")
    assert stop_price(candle(0, "100", "101", "96", "97"), D("95")) is None


def test_stop_and_target_in_one_candle_take_the_stop() -> None:
    series = [
        candle(0, "101", "102", "100.5", "101"),
        candle(1, "101", "102", "99.5", "101"),
        candle(2, "100", "112", "94", "100"),  # both 95 and 110.01 are inside
    ]
    (fill,) = run(series)
    assert fill.exit_kind == "stop" and fill.exit_price == D("95.00")


def test_the_stop_is_live_in_the_entry_candle_and_the_target_is_not() -> None:
    series = [
        candle(0, "101", "102", "100.5", "101"),
        candle(1, "101", "112", "94", "101"),  # entry fills, then both stop and target inside
    ]
    (fill,) = run(series)
    assert fill.exit_kind == "stop" and fill.exit_time == at(1)
    no_stop = run(series, intent(stop=None))[0]
    assert no_stop.status == "open_at_end"  # the target waits for the next candle


# Targets ---------------------------------------------------------------------------------------


def test_a_target_needs_a_trade_through_after_the_exit_decision() -> None:
    series = [
        candle(0, "101", "102", "100.5", "101"),
        candle(1, "101", "111", "99.5", "101"),  # entry; target reached but not live yet
        candle(2, "105", "110.00", "104", "109"),  # touch only
        candle(3, "109", "110.01", "108", "110"),  # trade-through
    ]
    (fill,) = run(series)
    assert fill.exit_kind == "limit" and fill.exit_time == at(3) and fill.exit_price == D("110.00")


def test_a_market_exit_fills_at_the_next_open_rounded_down() -> None:
    series = [
        candle(0, "101", "102", "100.5", "101"),
        candle(1, "101", "102", "99.5", "101"),
        candle(2, "105.009", "106", "104", "105"),
    ]
    (fill,) = run(series, intent(exit_type="market"))
    assert fill.exit_kind == "market" and fill.exit_price == D("105.00")


# Precision and minimums --------------------------------------------------------------------------


def test_quantity_rounds_down_to_the_step() -> None:
    series = [candle(0, "101", "102", "100.5", "101"), candle(1, "101", "102", "99.5", "101")]
    (fill,) = run(series, intent(quantity=D("0.12345")))
    assert fill.quantity == D("0.123")


def test_a_buy_limit_rounds_up_against_the_trader() -> None:
    series = [candle(0, "101", "102", "100.5", "101"), candle(1, "101", "102", "99.5", "101")]
    (fill,) = run(series, intent(entry_price=D("100.001")))
    assert fill.entry_price == D("100.01")


def test_below_the_minimum_notional_is_rejected_and_reported() -> None:
    (fill,) = run([candle(0, "101", "102", "100.5", "101")], intent(quantity=D("0.0499")))
    assert fill.status == "rejected" and "minimum" in (fill.reason or "")


# Missing data ------------------------------------------------------------------------------------


def test_a_missing_next_candle_is_no_data_never_a_guess() -> None:
    (fill,) = run([candle(0, "101", "102", "100.5", "101")])
    assert fill.status == "no_data" and fill.entry_price is None


def test_a_gap_during_the_trade_is_no_data_for_the_exit() -> None:
    series = [
        candle(0, "101", "102", "100.5", "101"),
        candle(1, "101", "102", "99.5", "101"),
        candle(3, "100", "120", "99", "110"),  # candle 2 is missing
    ]
    (fill,) = run(series)
    assert fill.status == "no_data" and fill.entry_price == D("100.00") and fill.exit_price is None


def test_running_out_of_data_is_open_at_end() -> None:
    series = [candle(0, "101", "102", "100.5", "101"), candle(1, "101", "102", "99.5", "101")]
    (fill,) = run(series)
    assert fill.status == "open_at_end" and fill.exit_price is None


def test_an_unknown_pair_is_no_data() -> None:
    (fill,) = run([candle(0, "101", "102", "100.5", "101")], intent(pair="ETH/USDT"))
    assert fill.status == "no_data"


# Inputs, costs and output -----------------------------------------------------------------------


def test_floats_and_bad_candles_are_refused() -> None:
    with pytest.raises(MoneyError):
        Candle(T0, 1.5, D("2"), D("1"), D("1.5"))  # type: ignore[arg-type]
    with pytest.raises(MoneyError):
        Candle(T0, D("1"), D("0.5"), D("1"), D("1"))  # high below low
    with pytest.raises(MoneyError):
        Candle(datetime(2026, 1, 1), D("1"), D("1"), D("1"), D("1"))  # noqa: DTZ001
    with pytest.raises(ValueError, match="entry_window"):
        run([], window=0)


def test_every_result_names_its_cost_model() -> None:
    series = [candle(0, "101", "102", "100.5", "101"), candle(1, "101", "102", "99.5", "101")]
    (fill,) = run(series)
    assert fill.cost_model == "none" and fill.entry_costs.total == D(0)


def test_output_is_deterministic_and_has_no_float() -> None:
    series = [
        candle(0, "101", "102", "100.5", "101"),
        candle(1, "101", "102", "99.5", "101"),
        candle(2, "100", "101", "94", "96"),
    ]
    first = to_json(run(series, intent(), intent(id=1, quantity=D("0.0001"))))
    assert first == to_json(run(series, intent(), intent(id=1, quantity=D("0.0001"))))
    assert b'"entry_price":"100.00"' in first and b'"status":"rejected"' in first
    with pytest.raises(TypeError):
        to_json([replace(run(series)[0], reason=object())])  # type: ignore[arg-type]


# Loop invariants are hoisted (review, 8 Dec 2026) ----------------------------------------------


def flat(count: int) -> list[Candle]:
    """``count`` quiet candles that never reach 95 (stop) or 110 (target)."""
    return [candle(i, "101", "102", "99.5", "101") for i in range(count)]


def counted(monkeypatch: pytest.MonkeyPatch, name: str) -> list[Decimal]:
    calls: list[Decimal] = []
    original = getattr(SymbolRules, name)

    def wrapper(self: SymbolRules, price: Decimal) -> Decimal:
        calls.append(price)
        result: Decimal = original(self, price)
        return result

    monkeypatch.setattr(SymbolRules, name, wrapper)
    return calls


def test_the_target_is_rounded_once_not_once_per_candle(monkeypatch: pytest.MonkeyPatch) -> None:
    downs = counted(monkeypatch, "round_price_down")
    (fill,) = run(flat(2_000))
    assert fill.status == "open_at_end"
    assert downs == [D("110.00")]  # was 1,998 calls, one per candle walked


def test_the_entry_limit_is_rounded_once_per_intent(monkeypatch: pytest.MonkeyPatch) -> None:
    ups = counted(monkeypatch, "round_price_up")
    (fill,) = run(flat(60), intent(entry_price=D("99.00")), window=50)
    assert fill.status == "not_filled"
    assert ups == [D("99.00")]  # was 50 calls, one per candle in the entry window


def test_each_pair_is_indexed_once_for_all_its_intents(monkeypatch: pytest.MonkeyPatch) -> None:
    from backtest import fills  # noqa: PLC0415 - the module whose helper is counted

    built: list[int] = []
    original = fills._Series.of.__func__  # type: ignore[attr-defined]

    def of(cls: type, candles: list[Candle], closed: frozenset[datetime]) -> object:
        built.append(len(candles))
        return original(cls, candles, closed)

    monkeypatch.setattr(fills._Series, "of", classmethod(of))
    result = run(flat(500), *(intent(id=i) for i in range(200)))
    assert len(result) == 200 and {f.status for f in result} == {"open_at_end"}
    assert built == [500]  # the last candle was a full scan per intent before


def test_a_stop_exit_waits_for_the_stop_and_never_exits_at_market() -> None:
    (fill,) = run(flat(5), intent(exit_type="stop"))
    assert fill.status == "open_at_end" and fill.exit_kind is None
    series = [*flat(3), candle(3, "96", "97", "94", "95")]
    (fill,) = run(series, intent(exit_type="stop"))
    assert fill.exit_kind == "stop" and fill.exit_price == D("95.00")


def test_an_empty_series_is_no_data() -> None:
    fills = simulate([intent()], {"BTC/USDT": []}, {"BTC/USDT": RULES}, NoCost(), timeframe=TF)
    assert fills[0].status == "no_data"
