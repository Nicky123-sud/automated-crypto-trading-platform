"""From simulated fills to a reproducible backtest report (S3-04, FR-16, blueprint A5).

- :func:`account`: closed trades and a mark-to-market equity curve on a **simulated** starting
  balance (labelled as such; never a real balance), one point per candle.
- :func:`metrics_of`: ``tradecore.metrics`` as Decimal strings (``None`` stays ``None``).
- :func:`buy_and_hold`, :func:`hold_cash`: the two baselines, charged by the same cost model.
- :func:`build`: the report for 1x and 2x costs, with splits by pair and by regime label.
- :func:`inputs_hash`: SHA-256 over the canonical inputs (candles, strategy source, config, cost
  model files, period, pairs, code commit). The same inputs give the same hash and the same report
  bytes (:func:`to_json` has no clock in it).

A report built with ``NoCost`` (S3-02's placeholder) is refused: :class:`NoCostError`.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping, Sequence
from dataclasses import asdict, dataclass
from datetime import datetime, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Any, Final

from backtest.costs import CostBreakdown, CostModel, FillContext, NoCost
from backtest.fills import Candle, Fill
from backtest.halts import NOTHING, Closed, closes, passed_over_text
from backtest.minutes import MINUTE, Minutes
from backtest.regime import label_at
from tradecore.metrics import Metrics, Trade, compute_metrics
from tradecore.money import SymbolRules

__all__ = [
    "BALANCE_LABEL",
    "MIN_TRADES_FOR_VERDICT",
    "NOT_SIMULATED",
    "REPORT_VERSION",
    "Account",
    "CostInputsError",
    "NoCostError",
    "PerPairCosts",
    "account",
    "build",
    "buy_and_hold",
    "canonical",
    "exchange_rules",
    "hold_cash",
    "inputs_hash",
    "metrics_of",
    "periods_per_year",
    "to_json",
    "to_markdown",
    "verdict",
]

# v2: slippage on 1-minute volume and ATR (TD-46). v3: the exposure cap per pair, refused entries
# by reason and the rules that are not simulated (S3-16). v4: the daily pause (TD-71), counted as
# ``daily_pause`` among the fills of each cost level. v5: every metric per pair (ADR-013), for the
# G1 verdict of each pair.
REPORT_VERSION: Final = "s3-04/v5"
BALANCE_LABEL: Final = "simulated (dry-run); not a real balance"
MIN_TRADES_FOR_VERDICT: Final = 30
# Rules of the platform that no backtest applies. Each can only stop entries, but a stopped entry
# can make room for a later one, so practice may trade differently and not only less.
NOT_SIMULATED: Final = (
    "a trade that a refused entry would have left room for",
    "the daily loss inside a candle: it is measured at the open, when an entry is asked for",
    "the halt at the 10% drawdown floor",
    "the permission gate",
    "the order rules of past days: those of one snapshot are used for the whole period",
)
ZERO: Final = Decimal(0)
YEAR: Final = timedelta(days=365)
BASELINE_SYMBOL: Final = "BTC/USDT"
CASH_BUFFER: Final = Decimal("0.99")  # buy-and-hold keeps 1% for its own costs


class CostInputsError(ValueError):
    """The baseline's costs cannot be computed: a 1-minute candle or its history is missing."""


class NoCostError(ValueError):
    """A report needs a real cost model; ``NoCost`` is for fill-rule tests only."""


@dataclass(frozen=True)
class PerPairCosts:
    """One cost model per pair (slippage is calibrated per symbol), behind one interface."""

    models: Mapping[str, CostModel]

    def __post_init__(self) -> None:
        if not self.models:
            raise NoCostError("no cost model")
        for pair, model in self.models.items():
            if isinstance(model, NoCost):
                raise NoCostError(f"{pair}: NoCost is refused in a report (S3-04)")

    @property
    def name(self) -> str:
        return ",".join(f"{pair}={self.models[pair].name}" for pair in sorted(self.models))

    def costs(self, fill: FillContext) -> CostBreakdown | None:
        model = self.models.get(fill.symbol)
        return None if model is None else model.costs(fill)


def periods_per_year(timeframe: timedelta) -> int:
    return YEAR // timeframe


@dataclass(frozen=True)
class Account:
    trades: tuple[Trade, ...]
    pairs: tuple[str, ...]  # the pair of each trade, in the same order
    entries: tuple[datetime, ...]  # the entry candle of each trade (for regime splits)
    equity: tuple[Decimal, ...]
    counts: Mapping[str, int]  # fills by status

    @property
    def lost(self) -> int:
        """Orders left out of every number because their fill could not be priced or charged
        (``no_data``). Never neutral: a stop-loss is the most exposed to a missing minute."""
        return self.counts.get("no_data", 0)


def _trade(fill: Fill) -> Trade:
    if (
        fill.entry_time is None
        or fill.exit_time is None
        or fill.entry_price is None
        or fill.exit_price is None
    ):
        raise ValueError("a filled trade needs its entry and exit times and prices")
    quantity = fill.quantity
    gross = (fill.exit_price - fill.entry_price) * quantity
    return Trade(
        entry_time=fill.entry_time,
        exit_time=fill.exit_time,
        entry_notional=fill.entry_price * quantity,
        exit_notional=fill.exit_price * quantity,
        fees=fill.entry_costs.fee + fill.exit_costs.fee,
        net_pnl=gross - fill.entry_costs.total - fill.exit_costs.total,
    )


def account(
    fills: Sequence[Fill],
    candles: Mapping[str, Sequence[Candle]],
    start_balance: Decimal,
    *,
    closed_at: Closed = NOTHING,
    step: timedelta | None = None,
) -> Account:
    """Closed trades, and equity marked at every candle close (open positions at the close).

    In a candle the exchange never had (``closed_at``, which needs the candles' ``step``) the
    equity stands still: time that passed without a trade."""
    if closed_at and step is None:
        raise ValueError("the candle size is needed to pass over a candle")
    counts: dict[str, int] = {}
    for fill in fills:
        counts[fill.status] = counts.get(fill.status, 0) + 1
    closed = [f for f in fills if f.status == "filled"]
    still_open = [f for f in fills if f.status == "open_at_end"]
    marks = {
        pair: closes(series, closed_at.get(pair, frozenset()), step or timedelta(0))
        for pair, series in candles.items()
    }
    timeline = sorted({at for known in marks.values() for at in known})
    equity: list[Decimal] = []
    for at in timeline:
        value = start_balance
        for fill in closed:
            if fill.entry_time is None or fill.exit_time is None or fill.entry_price is None:
                raise ValueError("a filled trade needs its entry and exit times and prices")
            if fill.exit_time <= at:
                value += _trade(fill).net_pnl
            elif fill.entry_time <= at:
                value += _mark(fill, marks[fill.pair].get(at))
        for fill in still_open:
            if fill.entry_time is not None and fill.entry_time <= at:
                value += _mark(fill, marks[fill.pair].get(at))
        equity.append(value)
    return Account(
        trades=tuple(_trade(f) for f in closed),
        pairs=tuple(f.pair for f in closed),
        entries=tuple(f.entry_time for f in closed if f.entry_time is not None),
        equity=tuple(equity),
        counts=dict(sorted(counts.items())),
    )


def _mark(fill: Fill, close: Decimal | None) -> Decimal:
    if fill.entry_price is None:
        raise ValueError("an open position needs its entry price")
    if close is None:
        return -fill.entry_costs.total
    return (close - fill.entry_price) * fill.quantity - fill.entry_costs.total


def _text(value: Decimal | int | None) -> str | int | None:
    if value is None or isinstance(value, int):
        return value
    return format(value.normalize(), "f") if value == value.to_integral() else format(value, "f")


def metrics_of(
    equity: Sequence[Decimal],
    trades: Sequence[Trade],
    timeframe: timedelta,
    start: datetime,
    end: datetime,
) -> dict[str, Any]:
    """Every metric (blueprint A5: win rate never alone) as Decimal strings or None."""
    result: Metrics = compute_metrics(
        equity=equity,
        trades=trades,
        periods_per_year=periods_per_year(timeframe),
        period_start=start,
        period_end=end,
    )
    return {name: _text(value) for name, value in asdict(result).items()}


# Baselines ---------------------------------------------------------------------------------------


def hold_cash(timeline_length: int, start_balance: Decimal) -> tuple[Decimal, ...]:
    return (start_balance,) * timeline_length


def buy_and_hold(  # noqa: PLR0913 - the series, its rules, the model and the period
    candles: Sequence[Candle],
    rules: SymbolRules,
    model: CostModel,
    start_balance: Decimal,
    timeframe: timedelta,
    *,
    entry_index: int,
    minutes: Minutes,
    closed_at: Closed = NOTHING,
) -> tuple[tuple[Decimal, ...], tuple[Trade, ...]]:
    """Buy BTC with the balance at ``candles[entry_index]``'s open, sell at the last close.

    Both legs are market orders charged by ``model`` (taker), exactly as a strategy fill. Before
    the entry the equity is the balance; the exit's costs are taken at the last point only.
    """
    if not 0 < entry_index < len(candles) - 1:
        raise ValueError("buy-and-hold needs candles before and after its entry")
    entry, last = candles[entry_index], candles[-1]
    bought = minutes.opening(BASELINE_SYMBOL, entry.open_time)
    sold = minutes.opening(BASELINE_SYMBOL, last.open_time + timeframe - MINUTE)
    if bought is None or sold is None:
        raise CostInputsError("buy-and-hold costs are not available (a 1m candle is missing)")
    price = rules.round_price_up(entry.open)
    quantity = rules.round_quantity(start_balance * CASH_BUFFER / price)
    buy = model.costs(
        FillContext(
            BASELINE_SYMBOL,
            "buy",
            "market",
            price,
            quantity,
            bought.at,
            bought.volume,
            bought.atr,
        )
    )
    exit_price = rules.round_price_down(last.close)
    sell = model.costs(
        FillContext(
            BASELINE_SYMBOL,
            "sell",
            "market",
            exit_price,
            quantity,
            sold.at,
            sold.volume,
            sold.atr,
        )
    )
    if buy is None or sell is None:
        raise CostInputsError("buy-and-hold costs are not available (volume or ATR missing)")
    cash = start_balance - price * quantity - buy.total
    known = closes(candles, closed_at.get(BASELINE_SYMBOL, frozenset()), timeframe)
    equity = [
        start_balance if at < entry.open_time else cash + close * quantity
        for at, close in sorted(known.items())
    ]
    equity[-1] = cash + exit_price * quantity - sell.total
    trade = Trade(
        entry_time=entry.open_time,
        exit_time=last.open_time,
        entry_notional=price * quantity,
        exit_notional=exit_price * quantity,
        fees=buy.fee + sell.fee,
        net_pnl=(exit_price - price) * quantity - buy.total - sell.total,
    )
    return tuple(equity), (trade,)


# The report --------------------------------------------------------------------------------------


def verdict(
    strategy_net: Decimal, trades: int, baselines_net: Sequence[Decimal], *, lost: int
) -> str:
    """The runner's verdict at **2x** costs (not a gate assessment: G1 needs S3-05 and S3-11).

    ``inconclusive`` below :data:`MIN_TRADES_FOR_VERDICT` trades, or when any order was ``lost``
    (:attr:`Account.lost`: the trades left are not all the trades); ``pass`` only if the strategy
    made money and beat every baseline; otherwise ``fail``.
    """
    if trades < MIN_TRADES_FOR_VERDICT or lost:
        return "inconclusive"
    return "pass" if strategy_net > 0 and all(strategy_net > b for b in baselines_net) else "fail"


@dataclass(frozen=True)
class Level:
    """One cost level's inputs: its multiplier and the fills simulated under it."""

    multiplier: int
    fills: Sequence[Fill]
    model: CostModel


def _split(trades: Sequence[Trade], keys: Sequence[str]) -> dict[str, dict[str, Any]]:
    groups: dict[str, list[Trade]] = {}
    for trade, key in zip(trades, keys, strict=True):
        groups.setdefault(key, []).append(trade)
    out: dict[str, dict[str, Any]] = {}
    for name, group in sorted(groups.items()):
        pnls = [t.net_pnl for t in group]
        wins = [p for p in pnls if p > 0]
        out[name] = {
            "trade_count": len(group),
            "net_pnl": _text(sum(pnls, ZERO)),
            "win_rate": _text(Decimal(len(wins)) / len(group)),
            "expectancy": _text(sum(pnls, ZERO) / len(group)),
            "total_fees": _text(sum((t.fees for t in group), ZERO)),
        }
    return out


def _metrics_by_pair(  # noqa: PLR0913, PLR0917 - the level's fills, the data and the period
    fills: Sequence[Fill],
    candles: Mapping[str, Sequence[Candle]],
    start_balance: Decimal,
    step: timedelta,
    start: datetime,
    end: datetime,
    closed_at: Closed,
) -> dict[str, dict[str, Any]]:
    """The same run seen through each pair: its trades alone, on the whole starting balance."""
    out: dict[str, dict[str, Any]] = {}
    for pair, series in sorted(candles.items()):
        own = [f for f in fills if f.pair == pair]
        acc = account(own, {pair: series}, start_balance, closed_at=closed_at, step=step)
        out[pair] = {
            "fills_by_status": dict(acc.counts),
            "metrics": metrics_of(acc.equity, acc.trades, step, start, end),
        }
    return out


def build(  # noqa: PLR0913 - the run's identity, its data and both cost levels
    *,
    strategy: str,
    pairs: Sequence[str],
    timeframe: str,
    step: timedelta,
    start: datetime,
    end: datetime,
    candles: Mapping[str, Sequence[Candle]],
    baseline_candles: Sequence[Candle],
    rules: Mapping[str, SymbolRules],
    levels: Sequence[Level],
    regimes: Mapping[str, Mapping[datetime, str]],
    start_balance: Decimal,
    inputs: str,
    entry_index: int,
    minutes: Minutes,
    refused: Mapping[str, int] | None = None,
    closed_at: Closed = NOTHING,
) -> dict[str, Any]:
    """The full report as plain data (Decimal strings), ready for :func:`to_json`. ``refused``:
    the entries refused by reason (``freqtrade_job.refused_entries``), ``None`` if not counted."""
    if sorted(level.multiplier for level in levels) != [1, 2]:
        raise ValueError("a report needs exactly the 1x and the 2x cost levels")
    for level in levels:
        if isinstance(level.model, NoCost) or getattr(level.model, "name", "none") == "none":
            raise NoCostError("NoCost is refused in a report (S3-04)")
    costs: dict[str, Any] = {}
    for level in sorted(levels, key=lambda lv: lv.multiplier):
        acc = account(level.fills, candles, start_balance, closed_at=closed_at, step=step)
        bh_equity, bh_trades = buy_and_hold(
            baseline_candles,
            rules[BASELINE_SYMBOL],
            level.model,
            start_balance,
            step,
            entry_index=entry_index,
            minutes=minutes,
            closed_at=closed_at,
        )
        cash = hold_cash(len(acc.equity), start_balance)
        strategy_metrics = metrics_of(acc.equity, acc.trades, step, start, end)
        baselines = {
            "hold_cash": metrics_of(cash, (), step, start, end),
            "buy_and_hold_btc": metrics_of(bh_equity, bh_trades, step, start, end),
        }
        costs[f"x{level.multiplier}"] = {
            "cost_model": level.model.name,
            "fills_by_status": dict(acc.counts),
            "metrics": strategy_metrics,
            "baselines": baselines,
            "by_pair": _split(acc.trades, acc.pairs),
            "metrics_by_pair": _metrics_by_pair(
                level.fills, candles, start_balance, step, start, end, closed_at
            ),
            "by_regime": _split(
                acc.trades,
                [
                    label_at(dict(regimes.get(pair, {})), at)
                    for pair, at in zip(acc.pairs, acc.entries, strict=True)
                ],
            ),
        }
    stressed = costs["x2"]
    result = verdict(
        Decimal(stressed["metrics"]["net_pnl"]),
        int(stressed["metrics"]["trade_count"]),
        [Decimal(b["net_pnl"]) for b in stressed["baselines"].values()],
        lost=sum(data["fills_by_status"].get("no_data", 0) for data in costs.values()),
    )
    return {
        "report_version": REPORT_VERSION,
        "strategy": strategy,
        "pairs": list(pairs),
        "timeframe": timeframe,
        "period": {"start": start.isoformat(), "end": end.isoformat()},
        "start_balance": {"value": _text(start_balance), "label": BALANCE_LABEL},
        "inputs_hash": inputs,
        "missing_minutes": dict(minutes.missing),
        "entries_refused": None if refused is None else dict(refused),
        "not_simulated": list(NOT_SIMULATED),
        "costs": costs,
        "verdict": result,
        "verdict_basis": "2x costs; not a gate assessment (G1 needs S3-05 and S3-11)",
    }


def exchange_rules(markets: Path, rules: Mapping[str, SymbolRules]) -> dict[str, Any]:
    """Which snapshot of the exchange's order rules a run used, and each pair's price step."""
    ticks = {pair: _text(rules[pair].tick_size) for pair in sorted(rules)}
    return {"snapshot": markets.name, "price_step": ticks}


def exchange_rules_text(report: Mapping[str, Any]) -> str:
    used = report["exchange_rules"]
    steps = ", ".join(f"{pair} {step}" for pair, step in used["price_step"].items())
    return f"- Order rules: `{used['snapshot']}`; price step {steps}"


# Reproducibility ---------------------------------------------------------------------------------


def _encode(value: object) -> str:
    if isinstance(value, Decimal):
        return format(value, "f")
    if isinstance(value, datetime):
        return value.isoformat()
    raise TypeError(f"cannot serialise {type(value).__name__}")


def canonical(value: object) -> bytes:
    """Sorted keys, no spaces, Decimals as plain strings: byte-identical for equal inputs."""
    return json.dumps(value, sort_keys=True, separators=(",", ":"), default=_encode).encode()


def _candles_digest(candles: Sequence[Candle]) -> str:
    rows = [[c.open_time.isoformat(), c.open, c.high, c.low, c.close, c.volume] for c in candles]
    return hashlib.sha256(canonical(rows)).hexdigest()


def inputs_hash(  # noqa: PLR0913 - every input that can change the result
    *,
    candles: Mapping[str, Sequence[Candle]],
    strategy: str,
    strategy_source: bytes,
    config: Mapping[str, Any],
    cost_files: Mapping[str, bytes],
    rules: Mapping[str, SymbolRules],
    timeframe: str,
    start: datetime,
    end: datetime,
    code_commit: str,
    minutes: Mapping[str, str],
) -> str:
    """SHA-256 of everything the result depends on (S3-04 reproducibility)."""
    material = {
        "candles": {pair: _candles_digest(series) for pair, series in sorted(candles.items())},
        "minutes": dict(minutes),
        "strategy": strategy,
        "strategy_source": hashlib.sha256(strategy_source).hexdigest(),
        "config": hashlib.sha256(canonical(config)).hexdigest(),
        "cost_files": {
            name: hashlib.sha256(data).hexdigest() for name, data in sorted(cost_files.items())
        },
        "rules": {pair: repr(rules[pair]) for pair in sorted(rules)},
        "timeframe": timeframe,
        "period": [start.isoformat(), end.isoformat()],
        "code_commit": code_commit,
        "report_version": REPORT_VERSION,
    }
    return hashlib.sha256(canonical(material)).hexdigest()


def to_json(report: Mapping[str, Any]) -> bytes:
    return canonical(report)


def pairs_table(by_pair: Mapping[str, Mapping[str, Any]]) -> list[str]:
    """The two verdicts of each pair (``backtest.pairs``) as Markdown lines."""
    return [
        "",
        "| Pair | Own trades | With the whole run (proposed rule) | Criteria not met |",
        "|---|---|---|---|",
        *(
            f"| {pair} | {v['own_verdict']} | {v['with_whole_run']}"
            f" | {', '.join(v['failed']) or 'none'} |"
            for pair, v in by_pair.items()
        ),
    ]


def _refused_text(report: Mapping[str, Any]) -> str:
    refused = report["entries_refused"]
    if refused is None:
        return "not counted (a reused export)"
    return ", ".join(f"{reason} {count}" for reason, count in refused.items()) or "none"


def to_markdown(report: Mapping[str, Any]) -> str:
    """A readable version of the same report (private storage only, like the JSON)."""
    lines = [
        f"# Backtest: {report['strategy']}",
        "",
        f"- Period: {report['period']['start']} to {report['period']['end']}"
        f" ({report['timeframe']}); pairs: {', '.join(report['pairs'])}",
        f"- Starting balance: {report['start_balance']['value']} USDT,"
        f" {report['start_balance']['label']}",
        f"- Inputs hash: `{report['inputs_hash']}`",
        f"- 1m candles missing (a fill there is no_data): {report['missing_minutes'] or 'none'}",
        f"- Entries refused (tries, one per candle while a signal lasts): {_refused_text(report)}",
        f"- Not simulated, so practice may trade differently: {'; '.join(report['not_simulated'])}",
        f"- Verdict: **{report['verdict']}** ({report['verdict_basis']})",
    ]
    if "exchange_rules" in report:  # the runner adds it
        lines.append(exchange_rules_text(report))
    if "passed_over" in report:  # and this (TD-76)
        lines.append(passed_over_text(report))
    if "g1" in report:  # S3-11 Part A: the runner adds the G1 verdict and its reasons
        lines.append(f"- G1 verdict: **{report['g1']['verdict']}**")
        lines += [f"  - {reason}" for reason in report["g1"]["reasons"]]
        lines += pairs_table(report["g1_by_pair"])
    lines.append("")
    names = list(report["costs"]["x1"]["metrics"])
    for level, data in report["costs"].items():
        lines += [f"## Costs {level}: {data['cost_model']}", ""]
        lines += [f"Fills by status: {data['fills_by_status']}", ""]
        lines += ["| Metric | Strategy | Hold cash | Buy and hold BTC |", "|---|---|---|---|"]
        for name in names:
            cells = [
                data["metrics"][name],
                data["baselines"]["hold_cash"][name],
                data["baselines"]["buy_and_hold_btc"][name],
            ]
            lines.append(
                f"| {name} | " + " | ".join("n/a" if v is None else str(v) for v in cells) + " |"
            )
        for split in ("by_pair", "by_regime"):
            lines += ["", f"### {split.replace('_', ' ').capitalize()}", ""]
            lines += [
                "| Group | Trades | Net PnL | Win rate | Expectancy |",
                "|---|---|---|---|---|",
            ]
            for group, row in data[split].items():
                lines.append(
                    f"| {group} | {row['trade_count']} | {row['net_pnl']} | {row['win_rate']}"
                    f" | {row['expectancy']} |"
                )
        lines.append("")
    return "\n".join(lines)
