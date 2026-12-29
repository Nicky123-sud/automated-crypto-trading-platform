"""One command: Freqtrade backtest, pessimistic re-fill at 1x and 2x costs, metrics, baselines,
splits, a private report and a catalog row (S3-04, #50; FR-16).

    DATABASE_URL=postgresql+psycopg://... RESEARCH_STORE=file:///abs/outside/repo \\
    uv run python -m backtest.run --strategy SignalWithStop --strategy-file path/to/strategy.py \\
        --from 2026-11-01T00:00:00+00:00 --to 2026-11-08T00:00:00+00:00 --pairs BTC/USDT \\
        --calibration backtest/.private/costs_2026-12-08.toml

Inputs: candles from the local ``candles`` table (a gap refuses the run) and, for slippage, the 1m
candles of the same period (TD-46; a missing minute refuses the fills there), the strategy file, the
fee table, the slippage and spread calibration (git-ignored, A32), the exchange rules, and the
code commit. ``--export`` reuses a Freqtrade export instead of running Docker (re-runs, tests).

Output: the JSON and Markdown report go to the research store (``RESEARCH_STORE``) and the JSON
gets a ``research_runs`` row. Standard output carries **only** a redacted summary (strategy,
verdict, G1 verdict, inputs hash, report address): no parameters, no balances, no metrics (A32).

G1 (S3-11 Part A): every run is evaluated by ``backtest.g1`` (criteria unchanged) over the
reference pair's daily closes. The ``research_runs`` row records the **G1** verdict, and its
metrics carry one flag per G1 criterion (``g1_<criterion>``: ``"1"`` met, ``"0"`` not met; no
values). The report body keeps the runner's own 2x-cost verdict and adds the G1 verdict with its
reasons (criteria and counts only, A32). It also says how many entries each limit refused, and
which platform rules no backtest simulates (S3-16). A verdict is never a gate pass or permission
to trade.

Exit codes: 0 done; 2 refused (bad arguments, a gap, a missing cost model); 3 Freqtrade failed
or timed out; 4 the store or the catalog failed (no ``research_runs`` row).
"""

from __future__ import annotations

import argparse
import hashlib
import os
import re
import shutil
import subprocess  # nosec B404 - asks git for the code commit, fixed arguments only
import sys
import tempfile
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal
from pathlib import Path
from typing import Any, Final, TextIO

from backtest import daily_pause
from backtest import g1 as gate
from backtest import report as rpt
from backtest.calibrate import load_calibration
from backtest.candles import TIMEFRAMES, GapError, check_period
from backtest.costs import CostModel, RealisticCosts, load_fee_table
from backtest.fills import Candle, simulate
from backtest.freqtrade_job import (
    MARKETS,
    REPO_ROOT,
    FreqtradeError,
    prepare,
    refused_entries,
    rules_from_snapshot,
    run_in_docker,
)
from backtest.halts import Closed, closed_times, passed_over
from backtest.intents import IntentFormatError, from_freqtrade
from backtest.minutes import TIMEFRAME, Minutes, MinutesUnreadableError, from_database
from backtest.pairs import printed
from backtest.regime import ATR_PERIOD, labels
from backtest.store import Store, StoreError, open_store
from backtest.store.catalog import Run
from tradecore.money import MoneyError, SymbolRules

__all__ = ["DEFAULT_FEES", "Seams", "catalog_name", "main"]

DEFAULT_FEES: Final = REPO_ROOT / "backtest" / "fees" / "binance_spot_v1.toml"
REFUSED, FREQTRADE_FAILED, STORE_FAILED = 2, 3, 4
RUN_METRICS: Final = ("net_pnl", "max_drawdown", "sharpe", "profit_factor", "trade_count")
G1_FLAG: Final = "g1_"  # one metric per G1 criterion: "1" met, "0" not met (S3-11 Part A)
# S3-11 B1: whether the G1 sideways rule was still a proposal (#223) when this run was evaluated.
G1_RULE_MARKER: Final = "g1rule_sideways"

CandleLoader = Callable[[Sequence[str], str, datetime, datetime], dict[str, list[Candle]]]
MinuteLoader = Callable[[Sequence[str], datetime, datetime], Minutes]
Backtester = Callable[[Path, str, datetime, datetime], str]
Recorder = Callable[[Store, bytes, bytes, Run, str], tuple[str, str]]


_CLASS: Final = re.compile(r"^[A-Z][A-Za-z0-9]{0,63}$")
_SNAKE: Final = re.compile(r"^[a-z][a-z0-9_]{0,63}$")


def catalog_name(strategy_class: str) -> str:
    """The catalog's strategy id for a Freqtrade class name: ``SignalWithStop`` gives
    ``signal_with_stop`` (the pattern ``research_runs`` and the risk contract require)."""
    if not _CLASS.match(strategy_class):
        raise ValueError(f"{strategy_class!r} is not a strategy class name (CamelCase)")
    snake = re.sub(r"(?<=[a-z0-9])(?=[A-Z])", "_", strategy_class).lower()
    if not _SNAKE.match(snake):
        raise ValueError(f"{strategy_class!r} does not give a valid catalog name")
    return snake


def _aware(text: str) -> datetime:
    value = datetime.fromisoformat(text)
    if value.tzinfo is None:
        raise argparse.ArgumentTypeError(f"{text!r} has no time zone (UTC required, A44)")
    return value


def _pairs(text: str) -> list[str]:
    return [p.strip() for p in text.split(",") if p.strip()]


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="python -m backtest.run", description=__doc__)
    parser.add_argument("--strategy", required=True, help="the strategy class name")
    parser.add_argument("--strategy-file", required=True, type=Path)
    parser.add_argument("--from", dest="start", required=True, type=_aware)
    parser.add_argument("--to", dest="end", required=True, type=_aware)
    parser.add_argument("--pairs", required=True, type=_pairs, help="comma-separated")
    parser.add_argument("--timeframe", default="5m", choices=sorted(TIMEFRAMES))
    parser.add_argument("--calibration", required=True, type=Path, help="slippage and spreads")
    parser.add_argument("--fees", default=DEFAULT_FEES, type=Path)
    parser.add_argument("--markets", default=MARKETS, type=Path, help="exchangeInfo snapshot")
    parser.add_argument("--balance", default=1000, type=int, help="simulated starting balance")
    parser.add_argument("--entry-window", default=1, type=int)
    parser.add_argument("--export", type=Path, help="reuse this Freqtrade export (no Docker)")
    return parser


def _code_commit(environ: Mapping[str, str]) -> str:
    override = environ.get("BACKTEST_CODE_COMMIT", "").strip()
    if override:
        return override
    git = shutil.which("git")
    if git is None:
        raise ValueError("the code commit is unknown: set BACKTEST_CODE_COMMIT")
    try:
        head = subprocess.run(  # noqa: S603  # nosec B603 - absolute git path, fixed arguments
            [git, "rev-parse", "HEAD"], capture_output=True, text=True, check=True, cwd=REPO_ROOT
        ).stdout.strip()
        dirty = subprocess.run(  # noqa: S603  # nosec B603 - absolute git path, fixed arguments
            [git, "status", "--porcelain"],
            capture_output=True,
            text=True,
            check=True,
            cwd=REPO_ROOT,
        ).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        raise ValueError("the code commit is unknown: set BACKTEST_CODE_COMMIT") from None
    return f"{head}+dirty" if dirty else head


def _psycopg_url(url: str) -> str:
    return url.replace("postgresql+psycopg://", "postgresql://", 1)


def _load_from_database(environ: Mapping[str, str]) -> CandleLoader:
    def load(
        pairs: Sequence[str], timeframe: str, start: datetime, end: datetime
    ) -> dict[str, list[Candle]]:
        import psycopg  # noqa: PLC0415 - only when the database is used

        from backtest.candles import load_candles  # noqa: PLC0415

        url = environ.get("DATABASE_URL", "")
        if not url:
            raise ValueError("DATABASE_URL is not set")
        with psycopg.connect(_psycopg_url(url)) as conn:
            return load_candles(conn, pairs, timeframe, start, end)

    return load


def _minutes_from_database(environ: Mapping[str, str]) -> MinuteLoader:
    def load(pairs: Sequence[str], start: datetime, end: datetime) -> Minutes:
        import psycopg  # noqa: PLC0415 - only when the database is used

        url = environ.get("DATABASE_URL", "")
        if not url:
            raise ValueError("DATABASE_URL is not set")
        conn = psycopg.connect(_psycopg_url(url))  # Minutes.close closes it
        # One snapshot for the whole run: a download running meanwhile cannot give a fill a
        # minute that the digest does not cover.
        conn.isolation_level = psycopg.IsolationLevel.REPEATABLE_READ
        conn.read_only = True
        try:
            return from_database(conn, pairs, start, end)
        except BaseException:
            conn.close()
            raise

    return load


def minutes_for(  # noqa: PLR0913, PLR0917 - the seam, the loaded candles and their period
    seams: Seams,
    environ: Mapping[str, str],
    candles: Mapping[str, Sequence[Candle]],
    timeframe: str,
    start: datetime,
    end: datetime,
) -> Minutes:
    """The 1-minute candles slippage is charged on (TD-46): the run's own if it is a 1m run."""
    if timeframe == TIMEFRAME:
        minutes = Minutes.of(candles)
    else:
        minutes = (seams.minutes or _minutes_from_database(environ))(sorted(candles), start, end)
    minutes.closed = closed_times(sorted(candles), TIMEFRAME, start, end)
    return minutes


def _record_in_database(environ: Mapping[str, str]) -> Recorder:
    def record(
        store: Store, report_json: bytes, report_md: bytes, run: Run, commit: str
    ) -> tuple[str, str]:
        from sqlalchemy import create_engine  # noqa: PLC0415 - only when the catalog is used

        from backtest.store.catalog import record_artifact, store_and_record  # noqa: PLC0415

        url = environ.get("DATABASE_URL", "")
        if not url:
            raise StoreError("DATABASE_URL is not set")
        engine = create_engine(url)
        try:
            with engine.begin() as conn:
                manifest, run_id = store_and_record(
                    store,
                    conn,
                    "report",
                    report_json,
                    run=run,
                    inputs_hash=run.inputs_hash,
                    code_commit=commit if len(commit) == 40 else None,
                )
                readable = store.put("report", report_md, inputs_hash=run.inputs_hash)
                record_artifact(conn, readable, store.backend, store.object_key(readable.sha256))
        finally:
            engine.dispose()
        return manifest.sha256, str(run_id)

    return record


def _docker(workdir: Path, strategy: str, start: datetime, end: datetime) -> str:
    return run_in_docker(workdir, strategy, start, end)


@dataclass
class Seams:
    """What :func:`main` reaches outside the process; tests replace each one."""

    load: CandleLoader | None = None
    minutes: MinuteLoader | None = None
    backtest: Backtester = _docker
    record: Recorder | None = None
    store: Callable[[Mapping[str, str]], Store] = open_store
    out: TextIO = field(default_factory=lambda: sys.stdout)


def _cost_models(
    fees_path: Path, calibration: Path, pairs: Sequence[str], multiplier: int
) -> rpt.PerPairCosts:
    fees = load_fee_table(fees_path)
    models: dict[str, CostModel] = {}
    for pair in pairs:
        slippage, spreads = load_calibration(calibration, pair)
        models[pair] = RealisticCosts(fees, spreads, slippage, multiplier=multiplier)
    return rpt.PerPairCosts(models)


def _run_metrics(report: Mapping[str, Any], evaluated: Mapping[str, Any]) -> dict[str, str]:
    stressed = report["costs"]["x2"]["metrics"]
    metrics = {name: str(stressed[name]) for name in RUN_METRICS if stressed.get(name) is not None}
    for criterion, met in evaluated["criteria"].items():
        metrics[f"{G1_FLAG}{criterion}"] = "1" if met else "0"
    metrics[G1_RULE_MARKER] = gate.SIDEWAYS_RULE_STATUS
    return metrics


def _evaluated(
    args: argparse.Namespace,
    built: Mapping[str, Any],
    loaded: Mapping[str, Sequence[Candle]],
    ids: tuple[str, str, str],
) -> tuple[dict[str, Any], Run]:
    """G1 over the reference pair's daily closes; the report with it, and the ``research_runs``
    row (the G1 verdict and the 2x-cost metrics with the G1 flags). ``ids``: the catalog name,
    the configuration hash and the inputs hash."""
    closes = gate.daily_closes(loaded[rpt.BASELINE_SYMBOL])
    evaluated = gate.g1(built, closes)
    name, config_hash, inputs_hash = ids
    run = Run(
        strategy=name,
        run_kind="backtest",
        period_start=args.start,
        period_end=args.end,
        pairs=args.pairs,
        config_hash=config_hash,
        inputs_hash=inputs_hash,
        verdict=evaluated["verdict"],
        metrics=_run_metrics(built, evaluated),
    )
    by_pair = gate.g1_by_pair(built, closes, evaluated)
    return {**built, "g1": gate.summary(evaluated), "g1_by_pair": by_pair}, run


@dataclass(frozen=True)
class _Ready:
    """What :func:`main` has checked and loaded before the run starts."""

    name: str
    commit: str
    loaded: Mapping[str, Sequence[Candle]]
    rules: Mapping[str, SymbolRules]
    costs: Mapping[int, rpt.PerPairCosts]
    store: Store
    minutes: Minutes


def _run(args: argparse.Namespace, ready: _Ready, seams: Seams, env: Mapping[str, str]) -> int:
    """Freqtrade, the re-fill at both cost levels, the report and its record."""
    err = sys.stderr
    loaded, rules, minutes = ready.loaded, ready.rules, ready.minutes
    candles = {pair: loaded[pair] for pair in args.pairs}
    step = TIMEFRAMES[args.timeframe]
    with tempfile.TemporaryDirectory(prefix="backtest-") as tmp:
        workdir = Path(tmp)
        config = prepare(
            workdir,
            candles,
            args.timeframe,
            args.balance,
            args.strategy_file,
            markets=args.markets,
        )
        try:
            if args.export is not None:
                export = args.export.read_text(encoding="utf-8")
            else:
                export = seams.backtest(workdir, args.strategy, args.start, args.end)
            intents = from_freqtrade(export, strategy=args.strategy)
            refused = refused_entries(workdir, export, args.strategy)
        except (FreqtradeError, IntentFormatError, OSError) as exc:
            err.write(f"FAILED: {exc}\n")
            return FREQTRADE_FAILED

    unknown = sorted({i.pair for i in intents} - set(args.pairs))
    if unknown:
        err.write(f"REFUSED: the export trades pairs outside the run: {unknown}\n")
        return REFUSED
    closed: Closed = closed_times(sorted(loaded), args.timeframe, args.start, args.end)
    levels = [
        rpt.Level(
            m,
            daily_pause.apply(
                intents,
                simulate(
                    intents,
                    candles,
                    rules,
                    ready.costs[m],
                    timeframe=step,
                    entry_window=args.entry_window,
                    minutes=minutes,
                    closed=closed,
                ),
                candles,
                Decimal(args.balance),
                step,
                closed=closed,
            ),
            ready.costs[m],
        )
        for m in (1, 2)
    ]
    hashed = rpt.inputs_hash(
        candles=loaded,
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
        code_commit=ready.commit,
        minutes=minutes.digests,
    )
    built = rpt.build(
        strategy=args.strategy,
        pairs=args.pairs,
        timeframe=args.timeframe,
        step=step,
        start=args.start,
        end=args.end,
        candles=candles,
        baseline_candles=loaded[rpt.BASELINE_SYMBOL],
        rules=rules,
        levels=levels,
        regimes={pair: labels(series) for pair, series in candles.items()},
        start_balance=Decimal(args.balance),
        inputs=hashed,
        entry_index=ATR_PERIOD + 1,
        minutes=minutes,
        refused=refused,
        closed_at=closed,
    )
    built["exchange_rules"] = rpt.exchange_rules(args.markets, rules)
    built["passed_over"] = passed_over(sorted(loaded), args.timeframe, args.start, args.end)
    built, run = _evaluated(
        args, built, loaded, (ready.name, hashlib.sha256(rpt.canonical(config)).hexdigest(), hashed)
    )
    try:
        report_sha, run_id = (seams.record or _record_in_database(env))(
            ready.store,
            rpt.to_json(built),
            rpt.to_markdown(built).encode("utf-8"),
            run,
            ready.commit,
        )
    except Exception as exc:
        err.write(f"FAILED: the report was not recorded: {type(exc).__name__}: {exc}\n")
        return STORE_FAILED
    seams.out.write(
        f"strategy={args.strategy} verdict={built['verdict']} g1={run.verdict}"
        f" {printed(built['g1_by_pair'])}"
        f" inputs_hash={hashed}"
        f" report={report_sha} run={run_id}\n"
    )
    return 0


def main(
    argv: Sequence[str] | None = None,
    environ: Mapping[str, str] | None = None,
    seams: Seams | None = None,
) -> int:
    env = dict(os.environ if environ is None else environ)
    seams = seams or Seams()
    err = sys.stderr
    args = _parser().parse_args(argv)
    try:
        check_period(args.pairs, args.timeframe, args.start, args.end)
        name = catalog_name(args.strategy)
        if args.balance <= 0 or args.entry_window < 1:
            raise ValueError("--balance and --entry-window must be positive")
        if not args.strategy_file.is_file():
            raise ValueError(f"no strategy file at {args.strategy_file}")
        commit = _code_commit(env)
        loaded = (seams.load or _load_from_database(env))(
            sorted({*args.pairs, rpt.BASELINE_SYMBOL}), args.timeframe, args.start, args.end
        )
        if len(loaded[rpt.BASELINE_SYMBOL]) <= ATR_PERIOD + 2:
            raise ValueError("the period is too short for the baseline (ATR warm-up)")
        all_pairs = sorted({*args.pairs, rpt.BASELINE_SYMBOL})
        rules = rules_from_snapshot(args.markets, all_pairs)
        levels_models = {m: _cost_models(args.fees, args.calibration, all_pairs, m) for m in (1, 2)}
        store = seams.store(env)
        minutes = minutes_for(seams, env, loaded, args.timeframe, args.start, args.end)
    except GapError as gap:
        err.write(f"REFUSED: {gap}\n")
        return REFUSED
    except (ValueError, MoneyError, OSError, KeyError, StoreError, FreqtradeError) as exc:
        err.write(f"REFUSED: {exc}\n")
        return REFUSED

    ready = _Ready(name, commit, loaded, rules, levels_models, store, minutes)
    try:
        return _run(args, ready, seams, env)
    except rpt.CostInputsError as exc:
        err.write(f"REFUSED: {exc}\n")
        return REFUSED
    except MinutesUnreadableError as exc:
        err.write(f"FAILED: {exc}\n")
        return STORE_FAILED
    finally:
        minutes.close()


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
