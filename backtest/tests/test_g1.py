"""S3-12: the G1 verdict, every criterion at, just under and just over its threshold."""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from typing import Any

import pytest
from backtest import g1
from backtest.fills import Candle

D = Decimal
START = date(2022, 1, 1)
END = date(2025, 1, 1)  # exactly three years, all of 2022


def closes(
    start: date = START, end: date = END, *, sideways: bool = True
) -> list[tuple[date, Decimal]]:
    """One close per day: a 70-day flat stretch first (a sideways run), then +1% a day."""
    out = []
    day, i = start, 0
    while day < end:
        # a 4% wiggle while sideways; afterwards +1% a day, never within 20% for 60 days
        price = D(100) + D(i % 5) if sideways and i < 70 else D(100) * D("1.01") ** i
        out.append((day, price))
        day += timedelta(days=1)
        i += 1
    return out


def metrics(**changes: Any) -> dict[str, Any]:
    values: dict[str, Any] = {name: "1" for name in g1.METRICS}
    values |= {"net_pnl": "500", "profit_factor": "1.5", "max_drawdown": "0.05", "trade_count": 150}
    values.update(changes)
    return values


def report(
    x1: dict[str, Any] | None = None,
    x2: dict[str, Any] | None = None,
    start: date = START,
    end: date = END,
) -> dict[str, Any]:
    return {
        "period": {
            "start": datetime.combine(start, datetime.min.time(), UTC).isoformat(),
            "end": datetime.combine(end, datetime.min.time(), UTC).isoformat(),
        },
        "costs": {
            "x1": {"fills_by_status": {}, "metrics": x1 if x1 is not None else metrics()},
            "x2": {
                "fills_by_status": {"filled": 120},
                "metrics": x2 if x2 is not None else metrics(net_pnl="10"),
            },
        },
    }


def test_every_criterion_met_passes() -> None:
    verdict = g1.g1(report(), closes())
    assert verdict["verdict"] == "pass", verdict["reasons"]
    assert verdict["reasons"] == []
    assert set(verdict["criteria"]) == set(g1.CRITERIA) and all(verdict["criteria"].values())


@pytest.mark.parametrize("level", ["x1", "x2"])
def test_an_order_that_could_not_be_charged_fails_the_verdict(level: str) -> None:
    missing = report()
    missing["costs"][level]["fills_by_status"] = {"filled": 119, "no_data": 3}
    verdict = g1.g1(missing, closes())
    assert verdict["verdict"] == "fail"
    assert [k for k, met in verdict["criteria"].items() if not met] == ["every_order_charged"]
    assert verdict["reasons"] == [
        "orders: 3 left out because the inputs of their costs are missing"
    ]

    del missing["costs"][level]["fills_by_status"]
    verdict = g1.g1(missing, closes())
    assert verdict["reasons"] == [
        "orders: the fills by status are not reported at both cost levels"
    ]


@pytest.mark.parametrize(("factor", "passed"), [("1.2", False), ("1.19", False), ("1.21", True)])
def test_the_profit_factor_must_be_above_1_2(factor: str, passed: bool) -> None:
    verdict = g1.g1(report(x1=metrics(profit_factor=factor)), closes())
    assert verdict["criteria"]["profit_factor"] is passed


@pytest.mark.parametrize(
    ("drawdown", "passed"), [("0.10", False), ("0.1001", False), ("0.0999", True)]
)
def test_the_drawdown_must_be_below_ten_percent(drawdown: str, passed: bool) -> None:
    verdict = g1.g1(report(x1=metrics(max_drawdown=drawdown)), closes())
    assert verdict["criteria"]["max_drawdown"] is passed


@pytest.mark.parametrize(("trades", "passed"), [(100, True), (99, False), (101, True)])
def test_at_least_100_trades(trades: int, passed: bool) -> None:
    verdict = g1.g1(report(x1=metrics(trade_count=trades)), closes())
    assert verdict["criteria"]["trade_count"] is passed
    if not passed:
        assert f"trades: {trades} trades; G1 needs at least 100" in verdict["reasons"]


@pytest.mark.parametrize(("net", "passed"), [("0", False), ("-0.01", False), ("0.01", True)])
def test_still_profitable_with_costs_doubled(net: str, passed: bool) -> None:
    verdict = g1.g1(report(x2=metrics(net_pnl=net)), closes())
    assert verdict["criteria"]["profitable_at_double_costs"] is passed


def test_three_years_exactly_passes_and_one_day_less_fails() -> None:
    short_end = END - timedelta(days=1)
    verdict = g1.g1(report(end=short_end), closes(end=short_end))
    assert verdict["criteria"]["data_coverage"] is False
    assert "data: less than 3 years of candles" in verdict["reasons"]


def test_the_whole_of_2022_is_required() -> None:
    late = date(2022, 1, 2)
    verdict = g1.g1(report(start=late, end=date(2025, 1, 2)), closes(late, date(2025, 1, 2)))
    assert "data: the period does not cover the whole of 2022" in verdict["reasons"]


def test_a_missing_day_fails_the_data_criterion() -> None:
    data = closes()
    del data[400]
    verdict = g1.g1(report(), data)
    assert verdict["criteria"]["data_coverage"] is False
    assert "data: 1 day(s) missing or out of the period" in verdict["reasons"]


def test_a_period_without_a_sideways_stretch_fails() -> None:
    verdict = g1.g1(report(), closes(sideways=False))
    assert verdict["criteria"]["data_coverage"] is False
    assert any(
        "no sideways period" in r and "OWNER DECISION REQUIRED" in r for r in verdict["reasons"]
    )


def test_sideways_runs_at_the_band_and_length_boundaries() -> None:
    day = START
    at_band = [(day + timedelta(days=i), D(100) if i % 2 else D(120)) for i in range(60)]
    assert g1.sideways_runs(at_band) == 1  # 120/100 - 1 = 20%: inside
    over = [(d, D(100) if c == D(100) else D("120.01")) for d, c in at_band]
    assert g1.sideways_runs(over) == 0
    assert g1.sideways_runs(at_band[:59]) == 0  # one day short
    two = [(day + timedelta(days=i), D(100) if i % 2 else D(120)) for i in range(120)]
    assert g1.sideways_runs(two) == 2  # 120 consecutive days: two runs (was the same 60 twice)


@pytest.mark.parametrize(
    ("x1", "reason"),
    [
        ({"profit_factor": None}, "profit factor: not reported (or not computable) at x1 costs"),
        ({"max_drawdown": "n/a"}, "drawdown: not reported at x1 costs"),
        ({"trade_count": True}, "trades: trade count not reported"),
    ],
)
def test_a_value_that_cannot_be_read_fails_and_never_passes_by_default(
    x1: dict[str, Any], reason: str
) -> None:
    verdict = g1.g1(report(x1=metrics(**x1)), closes())
    assert verdict["verdict"] == "fail" and reason in verdict["reasons"]


def test_a_missing_metric_or_cost_level_fails_the_full_set() -> None:
    partial = metrics()
    del partial["sortino"]
    assert g1.g1(report(x1=partial), closes())["criteria"]["full_metric_set"] is False
    no_x2 = report()
    del no_x2["costs"]["x2"]
    verdict = g1.g1(no_x2, closes())
    assert verdict["criteria"]["full_metric_set"] is False
    assert "doubled costs: net PnL not reported" in verdict["reasons"]
    assert g1.g1({"period": report()["period"]}, closes())["verdict"] == "fail"


def test_an_unreadable_period_fails() -> None:
    verdict = g1.g1({"period": {"start": "soon", "end": None}, "costs": {}}, closes())
    assert "data: the report has no readable period" in verdict["reasons"]
    assert g1.g1({"costs": {}}, closes())["criteria"]["data_coverage"] is False


def test_the_reasons_carry_no_metric_or_balance() -> None:
    bad = report(
        x1=metrics(profit_factor="1.1", max_drawdown="0.37", trade_count=42),
        x2=metrics(net_pnl="-123.45"),
    )
    verdict = g1.g1(bad, closes())
    text = " ".join(verdict["reasons"])
    for value in ("1.1", "0.37", "123.45", "500"):
        assert value not in text
    assert g1.summary(verdict) == {"verdict": "fail", "reasons": verdict["reasons"]}


def test_daily_closes_takes_each_days_last_close() -> None:
    t0 = datetime(2022, 1, 1, tzinfo=UTC)
    candles = [Candle(t0 + timedelta(hours=12 * i), *(D(i + 1),) * 4) for i in range(4)]
    assert g1.daily_closes(candles) == [(date(2022, 1, 1), D(2)), (date(2022, 1, 2), D(4))]


def test_a_period_starting_on_29_february_counts_three_years_to_28_february() -> None:
    start, end = date(2020, 2, 29), date(2023, 2, 28)
    verdict = g1.g1(report(start=start, end=end), closes(start, end))
    assert "data: less than 3 years of candles" not in verdict["reasons"]


def test_case_6_a_run_never_spans_a_missing_day() -> None:
    """#223 brief case 6 (batch 13 finding): 60 closes inside the band but with one calendar day
    missing are not 60 consecutive days, so they are not a sideways run."""
    gap = [(START + timedelta(days=i), D(100)) for i in range(61) if i != 30]
    assert len(gap) == 60
    assert g1.sideways_runs(gap) == 0


def test_repeated_dates_are_not_consecutive_days() -> None:
    block = [(START + timedelta(days=i), D(100)) for i in range(60)]
    doubled = sorted(block + block)  # every day twice, in order: no window is 60 distinct days
    assert g1.sideways_runs(doubled) == 0


# Per pair (ADR-013) ------------------------------------------------------------------------------


def two_pairs(btc: int, eth: int) -> dict[str, Any]:
    """A run whose pairs differ only in their number of trades."""
    built = report() | {"pairs": ["BTC/USDT", "ETH/USDT"]}
    for level in built["costs"].values():
        level["metrics_by_pair"] = {
            pair: {"fills_by_status": {}, "metrics": metrics(trade_count=count)}
            for pair, count in (("BTC/USDT", btc), ("ETH/USDT", eth))
        }
    return built


def test_each_pair_needs_its_own_100_trades_and_the_reason_is_named() -> None:
    built = two_pairs(100, 99)
    whole = g1.g1(built, closes())
    found = g1.g1_by_pair(built, closes(), whole)
    assert whole["verdict"] == "pass"
    assert (found["BTC/USDT"]["own_verdict"], found["BTC/USDT"]["failed"]) == ("pass", [])
    assert (found["ETH/USDT"]["own_verdict"], found["ETH/USDT"]["failed"]) == (
        "fail",
        ["trade_count"],
    )
    assert found["ETH/USDT"]["reasons"] == ["trades: 99 trades; G1 needs at least 100"]


def test_a_pairs_own_pass_is_kept_beside_a_whole_run_that_fails() -> None:
    built = two_pairs(100, 100)
    built["costs"]["x1"]["metrics"] = metrics(max_drawdown="0.2")
    found = g1.g1_by_pair(built, closes(), g1.g1(built, closes()))
    assert {(v["own_verdict"], v["with_whole_run"]) for v in found.values()} == {("pass", "fail")}


def test_a_pair_without_numbers_fails_and_is_not_left_out() -> None:
    built = two_pairs(100, 100)
    for level in built["costs"].values():
        del level["metrics_by_pair"]["ETH/USDT"]
    seen = g1.g1_by_pair(built, closes(), g1.g1(built, closes()))["ETH/USDT"]
    assert seen["own_verdict"] == "fail"
    assert {"full_metric_set", "trade_count", "every_order_charged"} <= set(seen["failed"])
