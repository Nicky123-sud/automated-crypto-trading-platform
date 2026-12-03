"""Performance metrics shared by backtest, paper, live and dashboard (FR-08, NEW-3).

Decimal throughout. A metric that is mathematically undefined for the input (for example a
profit factor with no losing trades) is returned as ``None``, never as infinity or zero.

Conventions:
- Returns are simple period returns of the equity curve.
- Sharpe and Sortino use a zero risk-free rate and target, and are annualised by
  sqrt(periods_per_year). Sharpe uses the sample standard deviation (n - 1); Sortino's downside
  deviation is sqrt(mean(min(r, 0)^2)) over all n periods.
- Max drawdown is a fraction of the running peak; its duration is the longest run of periods
  spent below a previous peak.
- Calmar = CAGR / max drawdown.
- Win rate is reported only together with the other metrics, never alone (blueprint A5).
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import Decimal, localcontext
from itertools import pairwise

from tradecore.money import MoneyError, to_decimal

__all__ = ["Metrics", "Trade", "compute_metrics"]

_ONE = Decimal(1)
_ZERO = Decimal(0)
_MICROSECOND = timedelta(microseconds=1)


@dataclass(frozen=True, slots=True)
class Trade:
    entry_time: datetime
    exit_time: datetime
    entry_notional: Decimal
    exit_notional: Decimal
    fees: Decimal
    net_pnl: Decimal  # after fees and slippage

    def __post_init__(self) -> None:
        if self.entry_time.tzinfo is None or self.exit_time.tzinfo is None:
            raise MoneyError("trade times must be timezone-aware")
        if self.exit_time < self.entry_time:
            raise MoneyError("exit_time is before entry_time")
        for name in ("entry_notional", "exit_notional", "fees"):
            if to_decimal(getattr(self, name), name=name) < 0:
                raise MoneyError(f"{name} must be >= 0")
        to_decimal(self.net_pnl, name="net_pnl")


@dataclass(frozen=True, slots=True)
class Metrics:
    net_pnl: Decimal
    total_fees: Decimal
    trade_count: int
    win_rate: Decimal | None
    profit_factor: Decimal | None
    expectancy: Decimal | None
    max_drawdown: Decimal
    max_drawdown_duration: int
    cagr: Decimal | None
    sharpe: Decimal | None
    sortino: Decimal | None
    calmar: Decimal | None
    exposure: Decimal
    turnover: Decimal


def _returns(equity: Sequence[Decimal]) -> list[Decimal]:
    return [(curr - prev) / prev for prev, curr in pairwise(equity)]


def _drawdown(equity: Sequence[Decimal]) -> tuple[Decimal, int]:
    peak = equity[0]
    worst = _ZERO
    underwater = longest = 0
    for value in equity:
        if value >= peak:
            peak = value
            underwater = 0
            continue
        underwater += 1
        longest = max(longest, underwater)
        worst = max(worst, (peak - value) / peak)
    return worst, longest


def _sharpe(returns: Sequence[Decimal], periods_per_year: int) -> Decimal | None:
    n = len(returns)
    if n < 2:
        return None
    mean = sum(returns, _ZERO) / n
    variance = sum(((r - mean) ** 2 for r in returns), _ZERO) / (n - 1)
    if variance == 0:
        return None
    return mean / variance.sqrt() * Decimal(periods_per_year).sqrt()


def _sortino(returns: Sequence[Decimal], periods_per_year: int) -> Decimal | None:
    if not returns:
        return None
    mean = sum(returns, _ZERO) / len(returns)
    downside = sum((min(r, _ZERO) ** 2 for r in returns), _ZERO) / len(returns)
    if downside == 0:
        return None
    return mean / downside.sqrt() * Decimal(periods_per_year).sqrt()


def _cagr(equity: Sequence[Decimal], periods_per_year: int) -> Decimal | None:
    periods = len(equity) - 1
    if periods < 1:
        return None
    growth = equity[-1] / equity[0]
    if growth <= 0:
        return Decimal(-1)
    return growth ** (Decimal(periods_per_year) / Decimal(periods)) - _ONE


def compute_metrics(
    *,
    equity: Sequence[Decimal],
    trades: Sequence[Trade],
    periods_per_year: int,
    period_start: datetime,
    period_end: datetime,
) -> Metrics:
    """Compute the full metric set for one equity curve and its closed trades."""
    curve = [to_decimal(v, name="equity") for v in equity]
    if not curve:
        raise MoneyError("equity curve is empty")
    if any(v <= 0 for v in curve):
        raise MoneyError("equity values must be > 0")
    if periods_per_year <= 0:
        raise MoneyError("periods_per_year must be > 0")
    if period_start.tzinfo is None or period_end.tzinfo is None:
        raise MoneyError("period bounds must be timezone-aware")
    if period_end <= period_start:
        raise MoneyError("period_end must be after period_start")

    with localcontext() as ctx:
        ctx.prec = 34
        pnls = [t.net_pnl for t in trades]
        wins = [p for p in pnls if p > 0]
        gross_profit = sum(wins, _ZERO)
        gross_loss = -sum((p for p in pnls if p < 0), _ZERO)
        count = len(trades)

        returns = _returns(curve)
        max_dd, dd_duration = _drawdown(curve)
        cagr = _cagr(curve, periods_per_year)

        in_market = sum((t.exit_time - t.entry_time for t in trades), timedelta(0))
        span = period_end - period_start
        traded = sum((t.entry_notional + t.exit_notional for t in trades), _ZERO)
        average_equity = sum(curve, _ZERO) / len(curve)

        return Metrics(
            net_pnl=sum(pnls, _ZERO),
            total_fees=sum((t.fees for t in trades), _ZERO),
            trade_count=count,
            win_rate=Decimal(len(wins)) / count if count else None,
            profit_factor=gross_profit / gross_loss if gross_loss > 0 else None,
            expectancy=sum(pnls, _ZERO) / count if count else None,
            max_drawdown=max_dd,
            max_drawdown_duration=dd_duration,
            cagr=cagr,
            sharpe=_sharpe(returns, periods_per_year),
            sortino=_sortino(returns, periods_per_year),
            calmar=cagr / max_dd if cagr is not None and max_dd > 0 else None,
            exposure=Decimal(in_market // _MICROSECOND) / Decimal(span // _MICROSECOND),
            turnover=traded / average_equity,
        )
