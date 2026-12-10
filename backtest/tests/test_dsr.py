"""The deflated Sharpe ratio (S3-05): known answers, including the paper's example."""

from __future__ import annotations

from decimal import Decimal

import pytest
from backtest import dsr

D = Decimal


def close(value: Decimal | None, expected: str, tolerance: str = "0.000001") -> bool:
    assert value is not None
    return abs(value - D(expected)) <= D(tolerance)


# The normal distribution -------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("z", "expected"),
    [
        ("0", "0.5"),
        ("1", "0.841344746068543"),
        ("-1", "0.158655253931457"),
        ("1.959963984540054", "0.975"),
        ("-2.326347874040841", "0.01"),
        ("3.5", "0.999767370920964"),
        ("7", "0.999999999998720"),
    ],
)
def test_norm_cdf_known_values(z: str, expected: str) -> None:
    assert close(dsr.norm_cdf(D(z)), expected, "0.000000000001")


def test_norm_cdf_tails_are_exactly_zero_and_one_beyond_the_limit() -> None:
    assert dsr.norm_cdf(D(10)) == 1
    assert dsr.norm_cdf(D(25)) == 1
    assert dsr.norm_cdf(D(-10)) == 0


@pytest.mark.parametrize(
    ("p", "expected"),
    [
        ("0.5", "0"),
        ("0.975", "1.959963984540054"),
        ("0.99", "2.326347874040841"),
        ("0.01", "-2.326347874040841"),
        ("0.996321205588286", "2.680210444966918"),  # 1 - 1/(100 e): the paper's second quantile
    ],
)
def test_norm_ppf_inverts_the_cdf(p: str, expected: str) -> None:
    assert close(dsr.norm_ppf(D(p)), expected)


@pytest.mark.parametrize("p", ["0", "1", "-0.1", "1.5"])
def test_norm_ppf_refuses_probabilities_outside_the_open_interval(p: str) -> None:
    with pytest.raises(ValueError, match="0 < p < 1"):
        dsr.norm_ppf(D(p))


# Moments -----------------------------------------------------------------------------------------


def test_sharpe_is_per_period_mean_over_sample_deviation() -> None:
    assert dsr.sharpe([D("0.01"), D("0.02"), D("0.03")]) == 2


def test_sharpe_is_none_without_two_returns_or_variation() -> None:
    assert dsr.sharpe([]) is None
    assert dsr.sharpe([D("0.01")]) is None
    assert dsr.sharpe([D("0.01")] * 5) is None


def test_skewness_and_kurtosis_known_answers() -> None:
    symmetric = [D(v) for v in (1, 2, 3, 4, 5)]
    assert dsr.skewness(symmetric) == 0
    assert dsr.kurtosis(symmetric) == D("1.7")  # m4 6.8 over m2 2 squared
    lopsided = [D(0), D(0), D(0), D(1)]
    assert close(dsr.skewness(lopsided), "1.154700538379252")
    assert close(dsr.kurtosis(lopsided), "2.333333333333333")


def test_moments_are_none_when_they_cannot_be_computed() -> None:
    assert dsr.skewness([D(1), D(2)]) is None
    assert dsr.kurtosis([D(1), D(2), D(3)]) is None
    assert dsr.skewness([D(1)] * 4) is None
    assert dsr.kurtosis([D(1)] * 4) is None
    assert dsr.variance([D(1)]) is None


# The paper's example (Bailey and Lopez de Prado, 2014, section 4) --------------------------------


PAPER_SHARPE = D("2.5") / D(250).sqrt()  # 2.5 a year, daily returns
PAPER_VARIANCE = D("0.5") / D(250)  # variance of the trials' Sharpe ratios, 0.5 a year
PAPER_TRIALS = 100
PAPER_OBSERVATIONS = 1250
PAPER_SKEW = D(-3)
PAPER_KURTOSIS = D(10)


def test_expected_max_sharpe_matches_the_paper() -> None:
    sr0 = dsr.expected_max_sharpe(PAPER_VARIANCE, PAPER_TRIALS)
    assert close(sr0, "0.1132", "0.00005")  # the paper's value
    assert close(sr0, "0.113172", "0.000001")


def test_deflated_sharpe_matches_the_paper() -> None:
    sr0 = dsr.expected_max_sharpe(PAPER_VARIANCE, PAPER_TRIALS)
    value = dsr.probabilistic_sharpe(
        PAPER_SHARPE, sr0, PAPER_OBSERVATIONS, PAPER_SKEW, PAPER_KURTOSIS
    )
    assert close(value, "0.9004", "0.00005")  # the paper's value
    assert close(value, "0.900397", "0.000001")


def test_expected_max_sharpe_with_one_trial_or_no_variance_is_zero() -> None:
    assert dsr.expected_max_sharpe(PAPER_VARIANCE, 1) == 0
    assert dsr.expected_max_sharpe(D(0), PAPER_TRIALS) == 0


def test_more_trials_raise_the_bar() -> None:
    few = dsr.expected_max_sharpe(PAPER_VARIANCE, 10)
    many = dsr.expected_max_sharpe(PAPER_VARIANCE, 1000)
    assert 0 < few < many


def test_expected_max_sharpe_refuses_bad_inputs() -> None:
    with pytest.raises(ValueError, match="one trial"):
        dsr.expected_max_sharpe(PAPER_VARIANCE, 0)
    with pytest.raises(ValueError, match="negative"):
        dsr.expected_max_sharpe(D(-1), 10)


def test_probabilistic_sharpe_is_none_when_undefined() -> None:
    assert dsr.probabilistic_sharpe(D("0.1"), D(0), 1, D(0), D(3)) is None
    # 1 - skew * SR + (kurt - 1) / 4 * SR^2 <= 0: a skew of 20 at SR 0.1 gives -1 + 0.005.
    assert dsr.probabilistic_sharpe(D("0.1"), D(0), 100, D(20), D(3)) is None


def test_probabilistic_sharpe_of_the_benchmark_itself_is_one_half() -> None:
    assert dsr.probabilistic_sharpe(D("0.1"), D("0.1"), 100, D(0), D(3)) == D("0.5")


# deflated_sharpe from returns and trials ---------------------------------------------------------


RETURNS = [D(v) for v in ("0.01", "-0.005", "0.02", "0.0", "0.015", "-0.01", "0.012", "0.004")]


def test_deflated_sharpe_shows_its_working() -> None:
    trials = [D("0.1"), D("0.3"), D("0.2"), D("0.25")]
    result = dsr.deflated_sharpe(RETURNS, trials)
    assert result is not None
    assert result.trials == 4
    assert result.observations == len(RETURNS)
    assert result.sharpe == dsr.sharpe(RETURNS)
    assert result.trial_variance == dsr.variance(trials)
    assert result.benchmark == dsr.expected_max_sharpe(result.trial_variance, 4)
    assert result.skew == dsr.skewness(RETURNS)
    assert result.kurt == dsr.kurtosis(RETURNS)
    assert result.dsr == dsr.probabilistic_sharpe(
        result.sharpe, result.benchmark, len(RETURNS), result.skew, result.kurt
    )
    assert 0 < result.dsr < 1


def test_one_trial_is_not_deflated() -> None:
    result = dsr.deflated_sharpe(RETURNS, [D("0.2")])
    assert result is not None
    assert result.benchmark == 0
    assert result.trial_variance == 0


def test_more_trials_deflate_more() -> None:
    narrow = dsr.deflated_sharpe(RETURNS, [D("0.1"), D("0.3")])
    wide = dsr.deflated_sharpe(RETURNS, [D("0.1"), D("0.3")] * 50)
    assert narrow is not None and wide is not None
    assert wide.dsr < narrow.dsr


def test_deflated_sharpe_is_none_when_the_returns_do_not_allow_it() -> None:
    assert dsr.deflated_sharpe([D("0.01")] * 10, [D("0.1")]) is None
    assert dsr.deflated_sharpe([D("0.01"), D("0.02")], [D("0.1")]) is None
    assert dsr.deflated_sharpe([], [D("0.1")]) is None


def test_deflated_sharpe_needs_the_trials() -> None:
    with pytest.raises(ValueError, match="variants tried"):
        dsr.deflated_sharpe(RETURNS, [])
