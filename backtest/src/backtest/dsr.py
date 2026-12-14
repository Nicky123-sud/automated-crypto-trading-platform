"""The deflated Sharpe ratio (Bailey and López de Prado, 2014) in Decimal (S3-05, FR-17, G2).

A strategy picked as the best of N variants looks better than it is: the best of N noisy Sharpe
ratios is high by chance alone. The deflated Sharpe ratio (DSR) is the probability that the true
Sharpe ratio is above that chance level, given how many variants were tried:

- :func:`expected_max_sharpe`: the Sharpe ratio the best of ``trials`` would reach by luck,
  ``SR0 = sqrt(V) * ((1 - g) * Z(1 - 1/N) + g * Z(1 - 1/(N e)))``, where ``V`` is the variance of
  the trials' Sharpe ratios, ``g`` the Euler-Mascheroni constant and ``Z`` the inverse normal CDF.
- :func:`probabilistic_sharpe`: ``PSR(SR0) = Phi((SR - SR0) sqrt(T - 1) /
  sqrt(1 - skew SR + (kurt - 1) / 4 SR^2))``, with ``kurt`` the raw (not excess) kurtosis.
- :func:`deflated_sharpe`: both together, from the selected strategy's per-period returns and the
  Sharpe ratios of every variant tried.

Every Sharpe ratio here is **per period** (not annualised), as in the paper. The paper's example
(SR 2.5 a year over 1,250 daily returns, V 0.5 a year, N 100, skew -3, kurtosis 10) gives
SR0 = 0.1132 a day and DSR = 0.9004; ``test_dsr.py`` checks both.

Decimal only (NEW-6): the normal CDF is an ``erf`` series and its inverse a bisection, both at
:data:`PRECISION` digits. A quantity that cannot be computed (too few returns, no variation, a
non-positive denominator) is ``None``, never a guess.
"""

from __future__ import annotations

import decimal
from collections.abc import Sequence
from dataclasses import dataclass
from decimal import Decimal
from typing import Final

__all__ = [
    "EULER_GAMMA",
    "PRECISION",
    "Deflated",
    "deflated_sharpe",
    "expected_max_sharpe",
    "kurtosis",
    "norm_cdf",
    "norm_ppf",
    "probabilistic_sharpe",
    "sharpe",
    "skewness",
    "variance",
]

PRECISION: Final = 60
EULER_GAMMA: Final = Decimal("0.57721566490153286060651209008240243104215933593992")
_PI: Final = Decimal("3.14159265358979323846264338327950288419716939937510582097494459")
_ZERO: Final = Decimal(0)
_ONE: Final = Decimal(1)
_TWO: Final = Decimal(2)
_CDF_LIMIT: Final = Decimal(10)  # Phi(10) = 1 - 7.6e-24: beyond it the answer is 0 or 1
_PPF_ITERATIONS: Final = 200


def _context() -> decimal.Context:
    return decimal.Context(prec=PRECISION, rounding=decimal.ROUND_HALF_EVEN)


def _erf(x: Decimal) -> Decimal:
    """``erf(x)`` by its Maclaurin series; exact to well beyond 20 digits for ``|x| <= 7.1``."""
    total = term = x
    n = 0
    while True:
        n += 1
        term = -term * x * x / n
        step = term / (2 * n + 1)
        if abs(step) < Decimal(10) ** -(PRECISION - 5):
            break
        total += step
    return _TWO / _PI.sqrt() * total


def norm_cdf(z: Decimal) -> Decimal:
    """The standard normal CDF, ``Phi(z)``."""
    with decimal.localcontext(_context()):
        if z >= _CDF_LIMIT:
            return _ONE
        if z <= -_CDF_LIMIT:
            return _ZERO
        return (_ONE + _erf(z / _TWO.sqrt())) / _TWO


def norm_ppf(p: Decimal) -> Decimal:
    """The inverse standard normal CDF, by bisection on ``[-10, 10]`` (``0 < p < 1``)."""
    if not _ZERO < p < _ONE:
        raise ValueError("norm_ppf needs 0 < p < 1")
    with decimal.localcontext(_context()):
        low, high = -_CDF_LIMIT, _CDF_LIMIT
        for _ in range(_PPF_ITERATIONS):
            middle = (low + high) / _TWO
            if norm_cdf(middle) < p:
                low = middle
            else:
                high = middle
        return (low + high) / _TWO


def _mean(values: Sequence[Decimal]) -> Decimal:
    return sum(values, _ZERO) / len(values)


def variance(values: Sequence[Decimal]) -> Decimal | None:
    """Sample variance (``n - 1``); ``None`` below two values."""
    if len(values) < 2:
        return None
    with decimal.localcontext(_context()):
        mean = _mean(values)
        return sum(((v - mean) ** 2 for v in values), _ZERO) / (len(values) - 1)


def sharpe(returns: Sequence[Decimal]) -> Decimal | None:
    """Per-period Sharpe ratio: mean over sample standard deviation (as ``tradecore.metrics``,
    before annualising); ``None`` below two returns or with no variation."""
    var = variance(returns)
    if var is None or var == 0:
        return None
    with decimal.localcontext(_context()):
        return _mean(returns) / var.sqrt()


def _central(values: Sequence[Decimal], power: int) -> Decimal:
    mean = _mean(values)
    return sum(((v - mean) ** power for v in values), _ZERO) / len(values)


def skewness(values: Sequence[Decimal]) -> Decimal | None:
    """Population skewness ``m3 / m2^1.5``; ``None`` below three values or with no variation."""
    if len(values) < 3:
        return None
    with decimal.localcontext(_context()):
        m2 = _central(values, 2)
        if m2 == 0:
            return None
        return _central(values, 3) / (m2 * m2.sqrt())


def kurtosis(values: Sequence[Decimal]) -> Decimal | None:
    """Population kurtosis ``m4 / m2^2`` (raw: a normal distribution gives 3, not 0)."""
    if len(values) < 4:
        return None
    with decimal.localcontext(_context()):
        m2 = _central(values, 2)
        if m2 == 0:
            return None
        return _central(values, 4) / (m2 * m2)


def expected_max_sharpe(trial_variance: Decimal, trials: int) -> Decimal:
    """``SR0``: the per-period Sharpe ratio the best of ``trials`` reaches by chance.

    One trial (nothing was selected) or no variance across trials gives 0.
    """
    if trials < 1:
        raise ValueError("at least one trial is needed")
    if trial_variance < 0:
        raise ValueError("a variance cannot be negative")
    if trials == 1 or trial_variance == 0:
        return _ZERO
    with decimal.localcontext(_context()):
        n = Decimal(trials)
        e = _ONE.exp()
        first = norm_ppf(_ONE - _ONE / n)
        second = norm_ppf(_ONE - _ONE / (n * e))
        return trial_variance.sqrt() * ((_ONE - EULER_GAMMA) * first + EULER_GAMMA * second)


def probabilistic_sharpe(
    observed: Decimal, benchmark: Decimal, observations: int, skew: Decimal, kurt: Decimal
) -> Decimal | None:
    """``PSR``: the probability that the true per-period Sharpe ratio is above ``benchmark``.

    ``None`` below two observations or when the variance term is not positive.
    """
    if observations < 2:
        return None
    with decimal.localcontext(_context()):
        denominator = _ONE - skew * observed + (kurt - _ONE) / 4 * observed * observed
        if denominator <= 0:
            return None
        z = (observed - benchmark) * Decimal(observations - 1).sqrt() / denominator.sqrt()
        return norm_cdf(z)


@dataclass(frozen=True)
class Deflated:
    """Everything the DSR was computed from, so a report can show its working."""

    sharpe: Decimal  # per period, of the selected strategy's returns
    benchmark: Decimal  # SR0, per period
    trials: int  # every variant tried, counted by the walk-forward
    trial_variance: Decimal  # of the trials' per-period Sharpe ratios
    observations: int  # returns behind ``sharpe``
    skew: Decimal
    kurt: Decimal
    dsr: Decimal


def deflated_sharpe(
    returns: Sequence[Decimal], trial_sharpes: Sequence[Decimal]
) -> Deflated | None:
    """The DSR of ``returns`` (the selected strategy) against every variant tried.

    ``trial_sharpes`` holds one per-period Sharpe ratio per variant tried (its length is N).
    ``None`` when any input quantity cannot be computed; the verdict then fails "not reported".
    """
    if not trial_sharpes:
        raise ValueError("the deflated Sharpe ratio needs the variants tried")
    observed = sharpe(returns)
    skew = skewness(returns)
    kurt = kurtosis(returns)
    if observed is None or skew is None or kurt is None:
        return None
    trial_var = variance(trial_sharpes) or _ZERO
    benchmark = expected_max_sharpe(trial_var, len(trial_sharpes))
    dsr = probabilistic_sharpe(observed, benchmark, len(returns), skew, kurt)
    # Defensive: with all three moments from the same sample, Pearson's inequality (kurt >=
    # skew^2 + 1) makes the variance term at least (skew SR / 2 - 1)^2 >= 0, and T >= 4 here.
    if dsr is None:  # pragma: no cover
        return None
    return Deflated(
        sharpe=observed,
        benchmark=benchmark,
        trials=len(trial_sharpes),
        trial_variance=trial_var,
        observations=len(returns),
        skew=skew,
        kurt=kurt,
        dsr=dsr,
    )
