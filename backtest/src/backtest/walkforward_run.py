"""One command: a walk-forward of a Freqtrade strategy, the G2 verdict, a private report and a
catalog row (S3-06 on S3-05's framework; FR-17, G2).

    DATABASE_URL=postgresql+psycopg://... RESEARCH_STORE=file:///abs/outside/repo \\
    uv run python -m backtest.walkforward_run --strategy TrendEmaRsi \\
        --strategy-file engine/user_data/strategies/trend_ema_rsi.py \\
        --from 2022-01-01T00:00:00+00:00 --to 2025-01-01T00:00:00+00:00 \\
        --pairs BTC/USDT,ETH/USDT,BNB/USDT --calibration backtest/.private/costs.toml \\
        --windows 6 --in-sample-days 120 --out-of-sample-days 60 \\
        --grid ema_fast=8,12,16 --grid ema_slow=40,50,60 --grid atr_mult=1.5,2.0,2.5 --seed 2026

Inputs: candles from the local ``candles`` table (a gap refuses the run) and, for slippage, the 1m
candles of the same period (TD-46; a missing minute refuses the fills there), the strategy file, the
fee table, the slippage and spread calibration (git-ignored, A32), the exchange rules and the
code commit. Every window and variant is one Freqtrade backtest in the pinned image
(``backtest.freqtrade_source``); the realism layer re-fills each at 1x and 2x costs.

The grid is the search space, not a result; the chosen values per window are results and go to
the private store only, like every trade. Standard output carries **only** a redacted summary: the
strategy, the verdict and its reasons (criteria and window counts), each pair's verdicts, the inputs
hash and the report address. The report also names what was tested (``tested``): the candle size,
the pairs, the code commit and one hash over all the code that decides the trades (ADR-019).

Exit codes: 0 done (a ``fail`` verdict is a result, not an error); 2 refused (bad arguments, a
gap, a missing cost model); 3 Freqtrade failed or a source broke the period rule; 4 the store or
the catalog failed.
"""

from __future__ import annotations

import argparse
import hashlib
import os
import sys
from collections.abc import Mapping, Sequence
from dataclasses import replace
from datetime import timedelta
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any, Final

from backtest import report as rpt
from backtest import run as runner
from backtest import verdict as g2
from backtest import walkforward as wf
from backtest.candles import TIMEFRAMES, GapError, check_period
from backtest.freqtrade_job import (
    MARKETS,
    REPO_ROOT,
    FreqtradeError,
    pinned_image,
    rules_from_snapshot,
)
from backtest.freqtrade_source import FreqtradeSource
from backtest.halts import closed_times, passed_over, passed_over_text
from backtest.intents import IntentFormatError
from backtest.pairs import printed
from backtest.store import StoreError
from backtest.store.catalog import Run
from tradecore.money import MoneyError
from tradecore.strategycode import strategy_code_hash

__all__ = ["main", "parse_grid"]

REFUSED, FREQTRADE_FAILED, STORE_FAILED = (
    runner.REFUSED,
    runner.FREQTRADE_FAILED,
    runner.STORE_FAILED,
)
# What decides a strategy's trades beside its own file (ADR-019, "Which code was tested").
CODE_FOLDERS: Final = (
    REPO_ROOT / "engine" / "strategy",
    REPO_ROOT / "libs" / "tradecore" / "src" / "tradecore",
)
DEFAULT_WARMUP_CANDLES: Final = 400  # TrendEmaRsi.startup_candle_count


def parse_grid(items: Sequence[str]) -> wf.Grid:
    """``name=v1,v2,...`` per parameter; whole numbers become int, others Decimal (never float)."""
    params: dict[str, list[Decimal | int]] = {}
    for item in items:
        name, sep, values = item.partition("=")
        name = name.strip()
        if not sep or not name or not values.strip():
            raise ValueError(f"--grid {item!r}: expected name=value,value,...")
        if name in params:
            raise ValueError(f"--grid {name}: given twice")
        parsed: list[Decimal | int] = []
        for raw in values.split(","):
            text = raw.strip()
            try:
                parsed.append(int(text) if text.lstrip("-").isdigit() else Decimal(text))
            except InvalidOperation:
                raise ValueError(f"--grid {name}: {text!r} is not a number") from None
        params[name] = parsed
    return wf.Grid.of(params)


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="python -m backtest.walkforward_run", description=__doc__)
    parser.add_argument("--strategy", required=True, help="the strategy class name")
    parser.add_argument("--strategy-file", required=True, type=Path)
    parser.add_argument("--from", dest="start", required=True, type=runner._aware)
    parser.add_argument("--to", dest="end", required=True, type=runner._aware)
    parser.add_argument("--pairs", required=True, type=runner._pairs)
    parser.add_argument("--timeframe", default="5m", choices=sorted(TIMEFRAMES))
    parser.add_argument("--calibration", required=True, type=Path, help="slippage and spreads")
    parser.add_argument("--fees", default=runner.DEFAULT_FEES, type=Path)
    parser.add_argument("--markets", default=MARKETS, type=Path, help="exchangeInfo snapshot")
    parser.add_argument("--balance", default=1000, type=int, help="simulated starting balance")
    parser.add_argument("--windows", default=wf.MIN_WINDOWS, type=int)
    parser.add_argument("--in-sample-days", required=True, type=int)
    parser.add_argument("--out-of-sample-days", required=True, type=int)
    parser.add_argument("--warmup-candles", default=DEFAULT_WARMUP_CANDLES, type=int)
    parser.add_argument("--grid", action="append", default=[], help="name=v1,v2 (repeat)")
    parser.add_argument("--seed", required=True, type=int, help="Monte Carlo seed (recorded)")
    parser.add_argument("--entry-window", default=1, type=int)
    return parser


def to_markdown(report: Mapping[str, Any]) -> str:
    """A readable version of the private report (private storage only, like the JSON)."""
    lines = [
        "# Walk-forward",
        "",
        f"- Verdict: **{report['verdict']['verdict']}** ({report['verdict']['basis']})",
        f"- Starting balance: {report['start_balance']['value']} USDT,"
        f" {report['start_balance']['label']}",
        f"- Variants tried: {report['trials']}",
        *([rpt.exchange_rules_text(report)] if "exchange_rules" in report else []),
        *([passed_over_text(report)] if "passed_over" in report else []),
        "",
        *(f"- {reason}" for reason in report["verdict"]["reasons"]),
        *rpt.pairs_table({pair: seen["verdict"] for pair, seen in report["by_pair"].items()}),
        "",
        "| Pair | Trades | Average before costs |",
        "|---|---|---|",
        *(
            f"| {pair} | {seen['edge_before_costs']['trades']}"
            f" | {seen['edge_before_costs']['average']} |"
            for pair, seen in report["by_pair"].items()
        ),
        "",
        "| Window | Out of sample | Parameters | Change x1 | Change x2 | Look-ahead |",
        "|---|---|---|---|---|---|",
    ]
    for w in report["windows"]:
        params = ", ".join(f"{k}={v}" for k, v in w["params"].items())
        lines.append(
            f"| {w['index']} | {w['out_of_sample'][0]} to {w['out_of_sample'][1]} | {params}"
            f" | {w['costs']['x1']['change']} | {w['costs']['x2']['change']} | {w['lookahead']} |"
        )
    lines.append("")
    return "\n".join(lines)


def _redacted(decision: Mapping[str, Any], by_pair: Mapping[str, Mapping[str, Any]]) -> str:
    """What may be printed: verdicts, criteria and window counts."""
    whole = wf.summary(decision)
    reasons = "; ".join(whole["reasons"]) or "none"
    return f"verdict={whole['verdict']} reasons=[{reasons}] {printed(by_pair)}"


def main(
    argv: Sequence[str] | None = None,
    environ: Mapping[str, str] | None = None,
    seams: runner.Seams | None = None,
) -> int:
    env = dict(os.environ if environ is None else environ)
    seams = seams or runner.Seams()
    err = sys.stderr
    args = _parser().parse_args(argv)
    try:
        check_period(args.pairs, args.timeframe, args.start, args.end)
        name = runner.catalog_name(args.strategy)
        if args.balance <= 0 or args.entry_window < 1 or args.warmup_candles < 0:
            raise ValueError("--balance and --entry-window must be positive, --warmup-candles >= 0")
        if not args.strategy_file.is_file():
            raise ValueError(f"no strategy file at {args.strategy_file}")
        grid = parse_grid(args.grid)
        step = TIMEFRAMES[args.timeframe]
        warmup = step * args.warmup_candles
        periods = wf.windows(
            args.start + warmup,
            args.end,
            count=args.windows,
            is_len=timedelta(days=args.in_sample_days),
            oos_len=timedelta(days=args.out_of_sample_days),
        )
        commit = runner._code_commit(env)
        code_sha256 = strategy_code_hash(args.strategy_file, CODE_FOLDERS, pinned_image())
        candles = (seams.load or runner._load_from_database(env))(
            sorted(args.pairs), args.timeframe, args.start, args.end
        )
        rules = rules_from_snapshot(args.markets, sorted(args.pairs))
        costs = {
            m: runner._cost_models(args.fees, args.calibration, sorted(args.pairs), m)
            for m in wf.COST_LEVELS
        }
        setup = wf.Setup(
            rules=rules,
            costs=costs,
            timeframe=step,
            start_balance=Decimal(args.balance),
            warmup=warmup,
            seed=args.seed,
            entry_window=args.entry_window,
            closed=closed_times(sorted(args.pairs), args.timeframe, args.start, args.end),
        )
        store = seams.store(env)
        minutes = runner.minutes_for(seams, env, candles, args.timeframe, args.start, args.end)
    except GapError as gap:
        err.write(f"REFUSED: {gap}\n")
        return REFUSED
    except (
        ValueError,
        TypeError,
        MoneyError,
        OSError,
        KeyError,
        StoreError,
        FreqtradeError,
    ) as exc:
        err.write(f"REFUSED: {exc}\n")
        return REFUSED

    source = FreqtradeSource(
        strategy=args.strategy,
        strategy_file=args.strategy_file,
        timeframe=args.timeframe,
        wallet=args.balance,
        markets=args.markets,
        backtest=seams.backtest,
    )
    try:
        result = wf.run(source, grid, candles, periods, replace(setup, minutes=minutes))
    except (FreqtradeError, IntentFormatError, wf.LeakageError, OSError) as exc:
        err.write(f"FAILED: {exc}\n")
        return FREQTRADE_FAILED
    finally:
        minutes.close()

    decision = g2.g2(result)
    by_pair = g2.g2_by_pair(result, decision)
    built = wf.report(result, decision, by_pair)
    config = {
        "grid": built["grid"],
        "windows": [[w["in_sample"], w["out_of_sample"]] for w in built["windows"]],
        "balance": args.balance,
        "warmup_candles": args.warmup_candles,
        "entry_window": args.entry_window,
        "seed": args.seed,
        "resamples": setup.resamples,
        "lookahead_cuts": setup.lookahead_cuts,
    }
    hashed = rpt.inputs_hash(
        candles=candles,
        strategy=args.strategy,
        strategy_source=args.strategy_file.read_bytes(),
        config=config,
        cost_files={
            "fees": args.fees.read_bytes(),
            "calibration": args.calibration.read_bytes(),
            "markets": args.markets.read_bytes(),
        },
        rules=rules,
        timeframe=args.timeframe,
        start=args.start,
        end=args.end,
        code_commit=commit,
        minutes=minutes.digests,
    )
    built["inputs_hash"] = hashed
    built |= {
        "missing_minutes": dict(minutes.missing),
        "exchange_rules": rpt.exchange_rules(args.markets, rules),
        "not_simulated": list(rpt.NOT_SIMULATED),
        "tested": {
            "strategy": name,
            "timeframe": args.timeframe,
            "pairs": sorted(args.pairs),
            "code_sha256": code_sha256,
            "code_commit": commit,
        },
        "passed_over": passed_over(sorted(args.pairs), args.timeframe, args.start, args.end),
    }
    catalog_row = Run(
        strategy=name,
        run_kind="walk_forward",
        period_start=args.start,
        period_end=args.end,
        pairs=args.pairs,
        config_hash=hashlib.sha256(rpt.canonical(config)).hexdigest(),
        inputs_hash=hashed,
        verdict=decision["verdict"],
    )
    try:
        report_sha, run_id = (seams.record or runner._record_in_database(env))(
            store, wf.to_json(built), to_markdown(built).encode("utf-8"), catalog_row, commit
        )
    except Exception as exc:
        err.write(f"FAILED: the report was not recorded: {type(exc).__name__}: {exc}\n")
        return STORE_FAILED
    seams.out.write(
        f"strategy={args.strategy} {_redacted(decision, by_pair)}"
        f" inputs_hash={hashed} report={report_sha} run={run_id}\n"
    )
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
