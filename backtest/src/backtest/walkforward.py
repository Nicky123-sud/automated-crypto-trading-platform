"""Walk-forward evaluation: rolling in-sample optimisation, out-of-sample tests (S3-05, FR-17, G2).

:func:`run` takes a strategy as an intent :class:`Source`, a small :class:`Grid` (at most three
tuned parameters), candles and a :class:`Setup`, and for each rolling :class:`Window`:

1. **In sample:** runs every grid variant on the window's in-sample candles, re-fills its intents
   with the realism layer (``backtest.fills.simulate``) at 1x costs, and keeps the variant with the
   highest in-sample equity change (ties: the first in grid order). Every variant tried is counted;
   its per-period Sharpe ratio feeds the deflated Sharpe ratio (a variant with no variation counts
   as 0: it was still tried).
2. **Out of sample:** runs the chosen variant on the next, never-overlapping period and re-fills
   it at 1x and at 2x costs.

No leakage, by construction:

- in-sample and out-of-sample periods never overlap, and each out-of-sample period starts where its
  in-sample period ends (:func:`windows`);
- a source is handed only the candles of the period it is evaluated on, plus :attr:`Setup.warmup`
  of history before it: never a candle at or after the period's end;
- an intent that enters or exits at or after the period's end is refused (:class:`LeakageError`);
  one that enters during the warm-up is dropped (the period has not started);
- **look-ahead check** on every out-of-sample run: the source is run again on the period cut short
  at :attr:`Setup.lookahead_cuts` points. A source that decides only from the past makes the same
  entries before each cut either way (the last candle before the cut is left out of the
  comparison: an entry there fills on the next candle, which the shortened run does not have); a
  source whose entries change when later candles are removed is looking ahead. Its window is
  flagged and **void**: it counts as unprofitable and its returns and trades are left out of the
  deflated Sharpe ratio and the Monte Carlo, so a peeking strategy scores badly out of sample and
  the G2 verdict fails.

Then over all windows: parameter stability (a jump of more than one grid step between consecutive
windows is flagged), the deflated Sharpe ratio of the combined out-of-sample returns against every
variant tried (``backtest.dsr``) and the Monte Carlo 95th-percentile drawdown of the out-of-sample
trades (``backtest.montecarlo``), each at both cost levels. ``backtest.verdict`` turns the result
into the G2 verdict.

Results hold the best parameters per window: they go to the private research store only
(:func:`report`, S3-10, A32). :func:`summary` is the redacted form for logs and the repository.
Decimal only (NEW-6).
"""

from __future__ import annotations

import itertools
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from decimal import Decimal
from itertools import pairwise
from typing import Any, Final, Protocol

from backtest import daily_pause, dsr, montecarlo
from backtest.costs import CostModel, NoCost
from backtest.fills import Candle, simulate
from backtest.halts import NOTHING, Closed
from backtest.intents import Intent
from backtest.minutes import Minutes
from backtest.report import BALANCE_LABEL, Account, NoCostError, account, canonical, metrics_of
from tradecore.money import SymbolRules

__all__ = [
    "COST_LEVELS",
    "MAX_TUNED_PARAMETERS",
    "MIN_WINDOWS",
    "REPORT_VERSION",
    "Combined",
    "Grid",
    "Jump",
    "LeakageError",
    "Level",
    "Params",
    "Setup",
    "Source",
    "WalkForward",
    "Window",
    "WindowResult",
    "report",
    "run",
    "summary",
    "to_json",
    "windows",
]

# v2: slippage on 1-minute volume and ATR (TD-46). v3: the exposure cap per pair (S3-16).
# v4: the daily pause (TD-71).
REPORT_VERSION: Final = "s3-05/v4"
MIN_WINDOWS: Final = 5  # ticket decision 2, G2
MAX_TUNED_PARAMETERS: Final = 3  # ticket decision 1
COST_LEVELS: Final = (1, 2)
_ZERO: Final = Decimal(0)

Param = Decimal | int
Params = Mapping[str, Param]


class LeakageError(ValueError):
    """A source produced an intent it could only know from candles after its period."""


class Source(Protocol):
    """A strategy, seen by the walk-forward: candles and parameters in, order intents out.

    ``candles`` ends before ``end`` (it never holds a later candle) and starts up to
    :attr:`Setup.warmup` before ``start``. Every intent must exit before ``end``: a position still
    open at the last candle handed is closed on it (as Freqtrade's ``force_exit`` at the end of a
    backtest). A Freqtrade strategy is wrapped by a source that runs
    the backtest on that timerange with those parameters and reads the export
    (``backtest.intents.from_freqtrade``).
    """

    def __call__(
        self,
        candles: Mapping[str, Sequence[Candle]],
        params: Params,
        start: datetime,
        end: datetime,
    ) -> Sequence[Intent]: ...


@dataclass(frozen=True)
class Window:
    index: int
    is_start: datetime
    is_end: datetime  # also the out-of-sample start: the two never overlap
    oos_start: datetime
    oos_end: datetime


def windows(
    start: datetime, end: datetime, *, count: int, is_len: timedelta, oos_len: timedelta
) -> tuple[Window, ...]:
    """``count`` rolling windows from ``start``; each moves on by one out-of-sample length.

    The out-of-sample periods follow each other without a gap or an overlap. Refused: fewer than
    :data:`MIN_WINDOWS`, a non-positive length, naive times, or windows that do not fit before
    ``end``.
    """
    if start.tzinfo is None or end.tzinfo is None:
        raise ValueError("the period must be timezone-aware (UTC, A44)")
    if count < MIN_WINDOWS:
        raise ValueError(f"G2 needs at least {MIN_WINDOWS} windows, not {count}")
    if is_len <= timedelta(0) or oos_len <= timedelta(0):
        raise ValueError("window lengths must be positive")
    if start + is_len + count * oos_len > end:
        raise ValueError("the windows do not fit in the period")
    out = []
    for i in range(count):
        is_start = start + i * oos_len
        is_end = is_start + is_len
        out.append(Window(i, is_start, is_end, is_end, is_end + oos_len))
    return tuple(out)


@dataclass(frozen=True)
class Grid:
    """At most three tuned parameters, each with its values in strictly increasing order (one
    "grid step" is the distance between neighbours, which the stability check counts)."""

    axes: tuple[tuple[str, tuple[Param, ...]], ...]

    @classmethod
    def of(cls, params: Mapping[str, Sequence[Param]]) -> Grid:
        if not params:
            raise ValueError("the grid needs at least one parameter")
        if len(params) > MAX_TUNED_PARAMETERS:
            raise ValueError(f"at most {MAX_TUNED_PARAMETERS} tuned parameters, not {len(params)}")
        axes = []
        for name, values in params.items():
            if not values:
                raise ValueError(f"{name}: no values")
            for value in values:
                if isinstance(value, bool) or not isinstance(value, Decimal | int):
                    raise TypeError(f"{name}: values are Decimal or int (no float, NEW-6)")
            if any(b <= a for a, b in pairwise(values)):
                raise ValueError(f"{name}: values must be strictly increasing")
            axes.append((name, tuple(values)))
        return cls(tuple(axes))

    @property
    def names(self) -> tuple[str, ...]:
        return tuple(name for name, _ in self.axes)

    def variants(self) -> list[dict[str, Param]]:
        """Every combination, in a fixed order (the tie-break order)."""
        values = [vals for _, vals in self.axes]
        return [dict(zip(self.names, combo, strict=True)) for combo in itertools.product(*values)]

    def step_of(self, name: str, value: Param) -> int:
        return dict(self.axes)[name].index(value)


@dataclass(frozen=True)
class Setup:
    """Everything a walk-forward run uses besides the strategy, the grid and the candles."""

    rules: Mapping[str, SymbolRules]
    costs: Mapping[int, CostModel]  # exactly {1: ..., 2: ...}
    timeframe: timedelta
    start_balance: Decimal  # simulated; never a real balance
    warmup: timedelta  # history handed to the source before each period (indicators)
    seed: int  # Monte Carlo, recorded in the report
    entry_window: int = 1
    lookahead_cuts: int = 2
    resamples: int = montecarlo.RESAMPLES
    minutes: Minutes | None = None  # for slippage; None refuses every fill that needs it
    closed: Closed = field(default_factory=lambda: NOTHING)  # candles the exchange never had

    def __post_init__(self) -> None:
        if sorted(self.costs) != list(COST_LEVELS):
            raise ValueError("a walk-forward needs exactly the 1x and the 2x cost levels")
        for model in self.costs.values():
            if isinstance(model, NoCost) or getattr(model, "name", "none") == "none":
                raise NoCostError("NoCost is refused in a walk-forward (S3-05)")
        if self.start_balance <= 0:
            raise ValueError("the starting balance must be positive")
        if self.warmup < timedelta(0) or self.timeframe <= timedelta(0):
            raise ValueError("warmup must not be negative and the timeframe must be positive")
        if self.lookahead_cuts < 1:
            raise ValueError("at least one look-ahead cut is needed")


@dataclass(frozen=True)
class Level:
    """One cost level of one out-of-sample run."""

    multiplier: int
    change: Decimal  # equity change over the period (open positions marked at the last close)
    metrics: Mapping[str, Any]
    returns: tuple[Decimal, ...]  # per-period equity returns
    pnls: tuple[Decimal, ...]  # closed trades' net PnL, in order
    paused: int  # entries the daily pause refused (TD-71)


@dataclass(frozen=True)
class WindowResult:
    window: Window
    params: Mapping[str, Param]  # the in-sample winner (private: the store only, A32)
    in_sample_change: Decimal
    variants: int
    levels: Mapping[int, Level]
    lookahead: bool  # the source's entries changed when later candles were removed
    lost: int  # orders that could not be charged, over every variant and both cost levels


@dataclass(frozen=True)
class Jump:
    """A parameter that moved more than one grid step between two consecutive windows."""

    window: int  # the later window
    param: str
    steps: int


@dataclass(frozen=True)
class Combined:
    """One cost level over every out-of-sample window."""

    multiplier: int
    profitable_windows: int
    windows: int
    deflated: dsr.Deflated | None
    drawdowns: montecarlo.Drawdowns | None  # None without a single trade


@dataclass(frozen=True)
class WalkForward:
    grid: Grid
    windows: tuple[WindowResult, ...]
    trials: int  # every variant tried, over every window
    trial_sharpes: tuple[Decimal, ...] = field(repr=False)
    jumps: tuple[Jump, ...]
    combined: Mapping[int, Combined]
    seed: int
    start_balance: Decimal


# Evaluating one period --------------------------------------------------------------------------


def _slice(
    candles: Mapping[str, Sequence[Candle]], start: datetime, end: datetime
) -> dict[str, list[Candle]]:
    return {
        pair: [c for c in series if start <= c.open_time < end] for pair, series in candles.items()
    }


def _intents(  # noqa: PLR0913, PLR0917 - the source, its data and its period
    source: Source,
    candles: Mapping[str, Sequence[Candle]],
    params: Params,
    start: datetime,
    end: datetime,
    warmup: timedelta,
) -> list[Intent]:
    """The source's intents for ``[start, end)``, handed no candle at or after ``end``."""
    handed = _slice(candles, start - warmup, end)
    kept = []
    for intent in source(handed, dict(params), start, end):
        if intent.entry_time >= end or intent.exit_time >= end:
            raise LeakageError(
                f"intent {intent.id} on {intent.pair} is at or after the period's end {end}"
            )
        if intent.entry_time >= start:
            kept.append(intent)
    return kept


def _account(  # noqa: PLR0913, PLR0917 - the intents, the data, the period and the cost level
    intents: Sequence[Intent],
    candles: Mapping[str, Sequence[Candle]],
    start: datetime,
    end: datetime,
    setup: Setup,
    multiplier: int,
) -> Account:
    history = _slice(candles, start - setup.warmup, end)
    fills = simulate(
        intents,
        history,
        setup.rules,
        setup.costs[multiplier],
        timeframe=setup.timeframe,
        entry_window=setup.entry_window,
        minutes=setup.minutes,
        closed=setup.closed,
    )
    fills = daily_pause.apply(
        intents, fills, history, setup.start_balance, setup.timeframe, closed=setup.closed
    )
    return account(
        fills,
        _slice(candles, start, end),
        setup.start_balance,
        closed_at=setup.closed,
        step=setup.timeframe,
    )


def _returns(equity: Sequence[Decimal]) -> tuple[Decimal, ...]:
    return tuple((b - a) / a for a, b in pairwise(equity) if a != 0)


def _entry_key(intent: Intent) -> tuple[object, ...]:
    return (
        intent.pair,
        intent.entry_time,
        intent.entry_type,
        intent.entry_price,
        intent.quantity,
        intent.stop,
    )


def _looks_ahead(  # noqa: PLR0913, PLR0917 - the source, its data, its parameters and its period
    source: Source,
    candles: Mapping[str, Sequence[Candle]],
    params: Params,
    start: datetime,
    end: datetime,
    setup: Setup,
    full: Sequence[Intent],
) -> bool:
    """True if the entries before a cut change when the candles after it are removed."""
    span = end - start
    for k in range(1, setup.lookahead_cuts + 1):
        cut = start + span * k / (setup.lookahead_cuts + 1)
        compared = cut - setup.timeframe  # an entry on the last candle needs the next one to fill
        while any(compared in times for times in setup.closed.values()):
            compared -= setup.timeframe  # and a candle the exchange never had is not a next one
        before = sorted(_entry_key(i) for i in full if i.entry_time < compared)
        try:
            short = _intents(source, candles, params, start, cut, setup.warmup)
        except LeakageError:
            return True
        if sorted(_entry_key(i) for i in short if i.entry_time < compared) != before:
            return True
    return False


def _window(
    source: Source,
    grid: Grid,
    candles: Mapping[str, Sequence[Candle]],
    window: Window,
    setup: Setup,
) -> tuple[WindowResult, list[Decimal]]:
    best: tuple[Decimal, dict[str, Param]] | None = None
    sharpes: list[Decimal] = []
    lost = 0
    variants = grid.variants()
    for params in variants:
        intents = _intents(source, candles, params, window.is_start, window.is_end, setup.warmup)
        acc = _account(intents, candles, window.is_start, window.is_end, setup, 1)
        lost += acc.lost
        change = acc.equity[-1] - setup.start_balance if acc.equity else _ZERO
        sharpes.append(dsr.sharpe(_returns(acc.equity)) or _ZERO)
        if best is None or change > best[0]:
            best = (change, params)
    if best is None:  # Grid.of refuses an empty grid; this keeps the guarantee under -O
        raise ValueError("the grid has no variant")
    chosen = best[1]
    intents = _intents(source, candles, chosen, window.oos_start, window.oos_end, setup.warmup)
    levels = {}
    for multiplier in COST_LEVELS:
        acc = _account(intents, candles, window.oos_start, window.oos_end, setup, multiplier)
        lost += acc.lost
        levels[multiplier] = Level(
            multiplier=multiplier,
            change=acc.equity[-1] - setup.start_balance if acc.equity else _ZERO,
            metrics=metrics_of(
                acc.equity or (setup.start_balance,),
                acc.trades,
                setup.timeframe,
                window.oos_start,
                window.oos_end,
            ),
            returns=_returns(acc.equity),
            pnls=tuple(t.net_pnl for t in acc.trades),
            paused=acc.counts.get(daily_pause.PAUSED, 0),
        )
    lookahead = _looks_ahead(
        source, candles, chosen, window.oos_start, window.oos_end, setup, intents
    )
    result = WindowResult(window, chosen, best[0], len(variants), levels, lookahead, lost)
    return result, sharpes


def _jumps(grid: Grid, results: Sequence[WindowResult]) -> tuple[Jump, ...]:
    out = []
    for prev, curr in pairwise(results):
        for name in grid.names:
            steps = abs(
                grid.step_of(name, curr.params[name]) - grid.step_of(name, prev.params[name])
            )
            if steps > 1:
                out.append(Jump(curr.window.index, name, steps))
    return tuple(out)


def run(
    source: Source,
    grid: Grid,
    candles: Mapping[str, Sequence[Candle]],
    periods: Sequence[Window],
    setup: Setup,
) -> WalkForward:
    """The full walk-forward; ``backtest.verdict.g2`` gives its verdict."""
    if len(periods) < MIN_WINDOWS:
        raise ValueError(f"G2 needs at least {MIN_WINDOWS} windows, not {len(periods)}")
    for a, b in pairwise(periods):
        if b.oos_start < a.oos_end:
            raise ValueError("out-of-sample periods overlap")
    for w in periods:
        if not w.is_start < w.is_end <= w.oos_start < w.oos_end:
            raise ValueError(f"window {w.index}: in-sample and out-of-sample overlap")
    results: list[WindowResult] = []
    trial_sharpes: list[Decimal] = []
    for w in periods:
        result, sharpes = _window(source, grid, candles, w, setup)
        results.append(result)
        trial_sharpes.extend(sharpes)
    combined = {}
    for multiplier in COST_LEVELS:
        valid = [r.levels[multiplier] for r in results if not r.lookahead]  # a peeking run is void
        returns = [x for lv in valid for x in lv.returns]
        pnls = [p for lv in valid for p in lv.pnls]
        combined[multiplier] = Combined(
            multiplier=multiplier,
            profitable_windows=sum(1 for lv in valid if lv.change > 0),
            windows=len(results),
            deflated=dsr.deflated_sharpe(returns, trial_sharpes),
            drawdowns=(
                montecarlo.drawdown(
                    pnls, setup.start_balance, seed=setup.seed, resamples=setup.resamples
                )
                if pnls
                else None
            ),
        )
    return WalkForward(
        grid=grid,
        windows=tuple(results),
        trials=len(trial_sharpes),
        trial_sharpes=tuple(trial_sharpes),
        jumps=_jumps(grid, results),
        combined=combined,
        seed=setup.seed,
        start_balance=setup.start_balance,
    )


# Reports ----------------------------------------------------------------------------------------


def _text(value: Decimal | None) -> str | None:
    return None if value is None else format(value, "f")


def _deflated(value: dsr.Deflated | None) -> dict[str, Any] | None:
    if value is None:
        return None
    return {
        "dsr": _text(value.dsr),
        "sharpe_per_period": _text(value.sharpe),
        "expected_max_sharpe_per_period": _text(value.benchmark),
        "trials": value.trials,
        "trial_variance": _text(value.trial_variance),
        "observations": value.observations,
        "skew": _text(value.skew),
        "kurtosis": _text(value.kurt),
    }


def _drawdowns(value: montecarlo.Drawdowns | None) -> dict[str, Any] | None:
    if value is None:
        return None
    return {
        "percentile": _text(value.percentile),
        "drawdown": _text(value.value),
        "worst": _text(value.worst),
        "observed": _text(value.observed),
        "resamples": value.resamples,
        "trades": value.trades,
        "seed": value.seed,
    }


def report(result: WalkForward, verdict: Mapping[str, Any]) -> dict[str, Any]:
    """The full walk-forward report as plain data. It holds the tuned parameters per window, so
    it goes to the private research store only (``backtest.store``, A32), never the repository."""
    return {
        "report_version": REPORT_VERSION,
        "start_balance": {"value": _text(result.start_balance), "label": BALANCE_LABEL},
        "grid": {name: [str(v) for v in values] for name, values in result.grid.axes},
        "trials": result.trials,
        "windows": [
            {
                "index": r.window.index,
                "in_sample": [r.window.is_start.isoformat(), r.window.is_end.isoformat()],
                "out_of_sample": [r.window.oos_start.isoformat(), r.window.oos_end.isoformat()],
                "params": {name: str(value) for name, value in r.params.items()},
                "in_sample_change": _text(r.in_sample_change),
                "variants": r.variants,
                "lookahead": r.lookahead,
                "orders_not_charged": r.lost,
                "costs": {
                    f"x{m}": {
                        "change": _text(lv.change),
                        "entries_paused": lv.paused,
                        "metrics": dict(lv.metrics),
                    }
                    for m, lv in r.levels.items()
                },
            }
            for r in result.windows
        ],
        "stability": [
            {"window": j.window, "param": j.param, "steps": j.steps} for j in result.jumps
        ],
        "combined": {
            f"x{m}": {
                "profitable_windows": c.profitable_windows,
                "windows": c.windows,
                "deflated_sharpe": _deflated(c.deflated),
                "monte_carlo": _drawdowns(c.drawdowns),
            }
            for m, c in result.combined.items()
        },
        "verdict": dict(verdict),
    }


def summary(verdict: Mapping[str, Any]) -> dict[str, Any]:
    """The redacted form (logs, the progress register): the verdict and its reasons only.

    The reasons name criteria and window counts, never a parameter value, a balance or a metric.
    """
    return {"verdict": verdict["verdict"], "reasons": list(verdict["reasons"])}


def to_json(value: Mapping[str, Any]) -> bytes:
    return canonical(value)
