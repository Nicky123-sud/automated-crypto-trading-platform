"""The G2 verdict (S3-05): every criterion of ACCEPTANCE_CRITERIA.md section 3, at both cost
levels, with its boundaries."""

from __future__ import annotations

from dataclasses import replace
from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest
from backtest import dsr, montecarlo, verdict
from backtest.walkforward import Combined, Grid, Jump, WalkForward, Window, WindowResult

D = Decimal
T0 = datetime(2026, 1, 1, tzinfo=UTC)
DAY = timedelta(days=1)
GRID = Grid.of({"lookback": [1, 2, 3]})
DEFLATED = dsr.Deflated(D("0.1"), D("0.05"), 15, D("0.01"), 100, D(0), D(3), D("0.7"))


def drawdowns(value: str) -> montecarlo.Drawdowns:
    return montecarlo.Drawdowns(D("0.95"), D(value), D(value), D(0), 10_000, 40, 1)


def window(index: int, *, lookahead: bool = False, lost: int = 0) -> WindowResult:
    w = Window(
        index,
        T0 + index * DAY,
        T0 + (index + 3) * DAY,
        T0 + (index + 3) * DAY,
        T0 + (index + 4) * DAY,
    )
    return WindowResult(w, {"lookback": 2}, D(1), 3, {}, lookahead, lost)


def result(  # noqa: PLR0913 - one argument per criterion
    *,
    windows: int = 5,
    profitable: tuple[int, int] = (4, 4),
    deflated: tuple[bool, bool] = (True, True),
    drawdown: tuple[str | None, str | None] = ("0.05", "0.08"),
    jumps: tuple[Jump, ...] = (),
    lookahead: int = 0,
) -> WalkForward:
    combined = {
        m: Combined(
            multiplier=m,
            profitable_windows=profitable[i],
            windows=windows,
            deflated=DEFLATED if deflated[i] else None,
            drawdowns=None if drawdown[i] is None else drawdowns(drawdown[i]),  # type: ignore[arg-type]
        )
        for i, m in enumerate((1, 2))
    }
    return WalkForward(
        grid=GRID,
        windows=tuple(window(i, lookahead=i < lookahead) for i in range(windows)),
        trials=windows * 3,
        trial_sharpes=(D("0.1"),) * (windows * 3),
        jumps=jumps,
        combined=combined,
        seed=1,
        start_balance=D(1000),
    )


def test_every_criterion_met_at_both_levels_passes() -> None:
    g2 = verdict.g2(result())
    assert g2["verdict"] == "pass"
    assert g2["reasons"] == []
    for level in ("x1", "x2"):
        assert set(g2["criteria"][level]) == set(verdict.CRITERIA)
        assert all(g2["criteria"][level].values())
    assert "ACCEPTANCE_CRITERIA.md" in g2["basis"]


def test_fewer_than_five_windows_fail() -> None:
    g2 = verdict.g2(result(windows=4, profitable=(3, 3)))
    assert g2["verdict"] == "fail"
    assert "4 windows; G2 needs at least 5" in g2["reasons"]


@pytest.mark.parametrize(
    ("profitable", "windows", "passed"),
    [(3, 5, True), (2, 5, False), (3, 6, False), (4, 6, True), (0, 5, False)],
)
def test_profitable_in_most_windows_means_more_than_half(
    profitable: int, windows: int, passed: bool
) -> None:
    g2 = verdict.g2(result(windows=windows, profitable=(profitable, profitable)))
    assert g2["criteria"]["x1"]["profitable_windows"] is passed
    assert (g2["verdict"] == "pass") is passed


def test_most_windows_is_needed_at_doubled_costs_too() -> None:
    g2 = verdict.g2(result(profitable=(5, 2)))
    assert g2["verdict"] == "fail"
    assert g2["reasons"] == [
        "x2 costs: profitable in 2 of 5 out-of-sample windows; most are needed"
    ]


def test_unstable_parameters_fail_and_name_the_parameter_only() -> None:
    g2 = verdict.g2(result(jumps=(Jump(window=3, param="lookback", steps=2),)))
    assert g2["verdict"] == "fail"
    assert g2["criteria"]["x1"]["stable_parameters"] is False
    assert g2["reasons"] == [
        "parameters moved more than one grid step between windows 1 time(s) (lookback)"
    ]


def test_a_deflated_sharpe_ratio_that_cannot_be_computed_fails() -> None:
    g2 = verdict.g2(result(deflated=(True, False)))
    assert g2["verdict"] == "fail"
    assert g2["reasons"] == ["x2 costs: the deflated Sharpe ratio could not be computed"]


@pytest.mark.parametrize(
    ("value", "passed"), [("0.0999", True), ("0.10", False), ("0.1000", False), ("0.25", False)]
)
def test_the_monte_carlo_drawdown_must_be_below_ten_percent(value: str, passed: bool) -> None:
    g2 = verdict.g2(result(drawdown=("0.01", value)))
    assert g2["criteria"]["x2"]["monte_carlo_drawdown"] is passed
    assert (g2["verdict"] == "pass") is passed


def test_no_trades_means_no_estimate_and_a_fail() -> None:
    g2 = verdict.g2(result(drawdown=(None, None)))
    assert g2["verdict"] == "fail"
    assert "x1 costs: no out-of-sample trade, so no Monte Carlo drawdown estimate" in g2["reasons"]


def test_a_lookahead_window_fails_the_verdict() -> None:
    g2 = verdict.g2(result(lookahead=1))
    assert g2["verdict"] == "fail"
    assert g2["criteria"]["x1"]["no_lookahead"] is False
    assert any("looked ahead in 1 out-of-sample window(s)" in r for r in g2["reasons"])


def test_an_order_that_could_not_be_charged_fails_the_verdict() -> None:
    good = result()
    g2 = verdict.g2(
        replace(good, windows=(*good.windows[:3], window(3, lost=2), window(4, lost=1)))
    )
    assert g2["verdict"] == "fail"
    assert g2["criteria"]["x1"]["every_order_charged"] is False
    assert [r for r in g2["reasons"] if r.startswith("3 order(s) in 2 window(s) left out")]


def test_the_reasons_carry_no_metric_or_balance() -> None:
    g2 = verdict.g2(
        result(profitable=(1, 0), deflated=(False, False), drawdown=("0.5", "0.6"), lookahead=2)
    )
    text = " ".join(g2["reasons"])
    for secret in ("0.5", "0.6", "1000", "0.7", "lookback=2"):
        assert secret not in text


def test_the_limit_is_the_approved_ten_percent() -> None:
    assert D("0.10") == verdict.MAX_DRAWDOWN


def test_a_fail_is_a_valid_result_not_an_error() -> None:
    bad = replace(result(), jumps=(Jump(1, "lookback", 2),))
    assert verdict.g2(bad)["verdict"] == "fail"


# Per pair (ADR-013) ------------------------------------------------------------------------------


def test_a_pairs_own_verdict_stands_beside_the_one_with_the_whole_run() -> None:
    pairs = {"BTC/USDT": result(), "ETH/USDT": result(profitable=(2, 2))}
    whole = replace(result(), by_pair=pairs)
    found = verdict.g2_by_pair(whole, verdict.g2(whole))
    assert {p: (v["own_verdict"], v["with_whole_run"]) for p, v in found.items()} == {
        "BTC/USDT": ("pass", "pass"),
        "ETH/USDT": ("fail", "fail"),
    }
    assert found["BTC/USDT"]["failed"] == []
    assert found["ETH/USDT"]["failed"] == ["profitable_windows"]  # once, not per cost level
    failed = replace(result(profitable=(2, 2)), by_pair=pairs)
    found = verdict.g2_by_pair(failed, verdict.g2(failed))
    assert {v["with_whole_run"] for v in found.values()} == {"fail"}
    assert found["BTC/USDT"]["own_verdict"] == "pass"  # kept beside it, not overwritten
    assert found["BTC/USDT"]["reasons"] == []
