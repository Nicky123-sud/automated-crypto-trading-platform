"""Monte Carlo drawdown: bootstrap resamples of the trade order (S3-05, FR-17, G2).

One backtest is one ordering of its trades; a different order gives a different drawdown.
:func:`drawdown` draws :data:`RESAMPLES` sequences of the same length from the out-of-sample
trades' net PnL, **with replacement**, replays each from the simulated starting balance, and takes
each path's maximum drawdown (a fraction of the running peak, as ``tradecore.metrics``). The
reported figure is the 95th percentile (nearest rank) of those drawdowns: G2 compares it with the
approved 10% maximum drawdown.

Deterministic: the generator is ``random.Random(seed)`` and only its integer draws are used
(``randrange``), so the same seed and trades give the same result. The seed is part of the
result, so a report can be reproduced. Decimal only (NEW-6).
"""

from __future__ import annotations

import random
from collections.abc import Sequence
from dataclasses import dataclass
from decimal import ROUND_CEILING, Decimal
from typing import Final

__all__ = ["PERCENTILE", "RESAMPLES", "Drawdowns", "drawdown", "max_drawdown"]

RESAMPLES: Final = 10_000  # ticket decision 3
PERCENTILE: Final = Decimal("0.95")
_ZERO: Final = Decimal(0)


def max_drawdown(start_balance: Decimal, pnls: Sequence[Decimal]) -> Decimal:
    """The largest fall from a running peak, as a fraction of that peak (0 when it never falls)."""
    peak = value = start_balance
    worst = _ZERO
    for pnl in pnls:
        value += pnl
        if value > peak:
            peak = value
        elif peak > 0:
            worst = max(worst, (peak - value) / peak)
    return worst


@dataclass(frozen=True)
class Drawdowns:
    percentile: Decimal  # which percentile ``value`` is (0.95)
    value: Decimal  # the drawdown at that percentile (a fraction: 0.08 is 8%)
    worst: Decimal  # the largest drawdown of any resample
    observed: Decimal  # the drawdown of the trades in their real order
    resamples: int
    trades: int
    seed: int


def drawdown(
    pnls: Sequence[Decimal],
    start_balance: Decimal,
    *,
    seed: int,
    resamples: int = RESAMPLES,
    percentile: Decimal = PERCENTILE,
) -> Drawdowns:
    """The ``percentile`` drawdown over ``resamples`` bootstrap orderings of ``pnls``."""
    if not pnls:
        raise ValueError("Monte Carlo needs at least one trade")
    if start_balance <= 0:
        raise ValueError("the starting balance must be positive")
    if resamples < 1:
        raise ValueError("at least one resample is needed")
    if not _ZERO < percentile <= 1:
        raise ValueError("the percentile must be in (0, 1]")
    rng = random.Random(seed)  # noqa: S311  # nosec B311 - a reproducible simulation, not a secret
    size = len(pnls)
    results = sorted(
        max_drawdown(start_balance, [pnls[rng.randrange(size)] for _ in range(size)])
        for _ in range(resamples)
    )
    rank = int((percentile * resamples).to_integral_value(rounding=ROUND_CEILING))
    return Drawdowns(
        percentile=percentile,
        value=results[max(rank, 1) - 1],
        worst=results[-1],
        observed=max_drawdown(start_balance, pnls),
        resamples=resamples,
        trades=size,
        seed=seed,
    )
