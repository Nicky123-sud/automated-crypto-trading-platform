"""S5-09 Part A (#82): the causal research regime classifier on daily closes.

Feeds no strategy, gate or order; S3-12's sideways constants are shared, not copied.
"""

from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal

import pytest
from backtest import g1, regime
from hypothesis import given, settings
from hypothesis import strategies as st

D = Decimal
DAY0 = date(2026, 1, 1)
N = g1.SIDEWAYS_DAYS


def series(values: list[Decimal], start: date = DAY0) -> list[tuple[date, Decimal]]:
    return [(start + timedelta(days=i), v) for i, v in enumerate(values)]


def test_the_classifier_shares_s3_12s_constants_and_test() -> None:
    shared = vars(regime)  # imported from g1, not redefined
    assert (
        shared["SIDEWAYS_DAYS"] is g1.SIDEWAYS_DAYS and shared["SIDEWAYS_BAND"] is g1.SIDEWAYS_BAND
    )
    assert shared["within_sideways_band"] is g1.within_sideways_band
    assert regime.REGIMES == ("trend", "range", "sideways", "unknown")


def test_unknown_until_the_window_is_full() -> None:
    labels = regime.classify(series([D(100)] * N))
    assert labels[: N - 1] == ["unknown"] * (N - 1) and labels[N - 1] == "sideways"


def test_a_flat_market_is_sideways() -> None:
    assert regime.classify(series([D(100)] * (N + 5)))[-1] == "sideways"


@pytest.mark.parametrize(
    ("high", "expected"),
    [("119.99", "sideways"), ("120.00", "sideways"), ("120.01", "range")],
)
def test_the_band_boundary_is_exact(high: str, expected: str) -> None:
    """100 to 120 is exactly 20%: still sideways; one cent more is not (and no net move: range)."""
    values = [D(100)] * N
    values[N // 2] = D(high)
    assert regime.classify(series(values))[-1] == expected


@pytest.mark.parametrize(
    ("last", "expected"),
    [("130.00", "range"), ("130.01", "trend")],
)
def test_the_net_move_boundary_separates_trend_from_range(last: str, expected: str) -> None:
    """A 30% swing inside the window (not sideways); a net move above 20% from 108.33 is trend."""
    first = D("108.34")  # 130.00 / 108.34 - 1 < 0.20 ; 130.01 / 108.34 - 1 > 0.20
    values = [first] + [D(100)] * (N - 2) + [D(last)]
    assert regime.classify(series(values))[-1] == expected


def test_a_steady_rise_is_a_trend() -> None:
    values = [D(100) + D(i) for i in range(N)]  # 100 to 159: +59%
    assert regime.classify(series(values))[-1] == "trend"


def test_a_missing_or_repeated_day_inside_the_window_is_unknown() -> None:
    gap = series([D(100)] * N)
    del gap[N // 2]
    gap.append((gap[-1][0] + timedelta(days=1), D(100)))
    assert regime.classify(gap)[-1] == "unknown"
    repeated = series([D(100)] * N)
    repeated[5] = repeated[4]
    assert regime.classify(repeated)[-1] == "unknown"
    shuffled = series([D(100)] * N)
    shuffled[3], shuffled[4] = shuffled[4], shuffled[3]
    assert regime.classify(shuffled)[-1] == "unknown"


def test_a_zero_close_is_never_sideways_or_trend() -> None:
    values = [D(0)] + [D(100)] * (N - 1)
    assert regime.classify(series(values))[-1] == "range"


def test_g1_still_counts_sideways_runs_with_the_shared_test() -> None:
    assert g1.sideways_runs(series([D(100)] * (2 * N))) == 2
    assert not g1.within_sideways_band([D(100)] * (N - 1))  # too short


@settings(max_examples=300, deadline=None)
@given(
    st.lists(
        st.decimals(min_value=D("1"), max_value=D("1000"), places=2), min_size=N, max_size=N + 40
    )
)
def test_no_look_ahead_the_label_at_t_is_the_same_on_a_prefix(values: list[Decimal]) -> None:
    """The label at t on the data up to t equals the label at t on the full series."""
    full = series(values)
    labels = regime.classify(full)
    for t in range(len(full)):
        assert regime.classify(full[: t + 1])[t] == labels[t]
        assert labels[t] in regime.REGIMES
