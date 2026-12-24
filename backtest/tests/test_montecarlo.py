"""Monte Carlo drawdown (S3-05): bootstrap resamples of trade order, deterministic with a seed."""

from __future__ import annotations

from decimal import Decimal

import pytest
from backtest import montecarlo

D = Decimal
PNLS = [D(v) for v in ("12", "-8", "5", "-15", "20", "-3", "7", "-11", "9", "4") * 3]


def test_max_drawdown_is_the_largest_fall_from_a_peak() -> None:
    assert montecarlo.max_drawdown(D(100), [D(10), D(-22), D(5)]) == D("0.2")  # 110 to 88
    assert montecarlo.max_drawdown(D(100), [D(5), D(5)]) == 0
    assert montecarlo.max_drawdown(D(100), []) == 0
    assert montecarlo.max_drawdown(D(100), [D(-10), D(30), D(-60)]) == D("0.5")  # 120 to 60


def test_the_same_seed_gives_the_same_result() -> None:
    first = montecarlo.drawdown(PNLS, D(1000), seed=7, resamples=500)
    second = montecarlo.drawdown(PNLS, D(1000), seed=7, resamples=500)
    assert first == second


def test_a_different_seed_draws_different_orders() -> None:
    results = {montecarlo.drawdown(PNLS, D(1000), seed=s, resamples=50).value for s in range(5)}
    assert len(results) > 1


def test_the_default_is_ten_thousand_resamples_at_the_95th_percentile() -> None:
    result = montecarlo.drawdown(PNLS, D(1000), seed=2026)
    assert result.resamples == montecarlo.RESAMPLES == 10_000
    assert result.percentile == D("0.95")
    assert result.trades == len(PNLS)
    assert result.seed == 2026
    assert result.observed == montecarlo.max_drawdown(D(1000), PNLS)
    assert 0 < result.value <= result.worst
    assert result == montecarlo.drawdown(PNLS, D(1000), seed=2026)


def test_only_gains_never_draw_down() -> None:
    result = montecarlo.drawdown([D(1), D(2), D(3)], D(100), seed=1, resamples=200)
    assert result.value == result.worst == result.observed == 0


def test_percentile_uses_the_nearest_rank() -> None:
    # With 20 resamples the 95th percentile is the 19th smallest; 100% is the largest.
    result = montecarlo.drawdown(PNLS, D(1000), seed=3, resamples=20)
    top = montecarlo.drawdown(PNLS, D(1000), seed=3, resamples=20, percentile=D(1))
    assert top.value == top.worst == result.worst
    assert result.value <= result.worst


@pytest.mark.parametrize(
    ("pnls", "balance", "kwargs", "message"),
    [
        ([], D(100), {}, "at least one trade"),
        ([D(1)], D(0), {}, "positive"),
        ([D(1)], D(100), {"resamples": 0}, "one resample"),
        ([D(1)], D(100), {"percentile": D(0)}, "percentile"),
        ([D(1)], D(100), {"percentile": D("1.01")}, "percentile"),
    ],
)
def test_bad_inputs_are_refused(
    pnls: list[Decimal], balance: Decimal, kwargs: dict[str, object], message: str
) -> None:
    with pytest.raises(ValueError, match=message):
        montecarlo.drawdown(pnls, balance, seed=1, **kwargs)  # type: ignore[arg-type]
