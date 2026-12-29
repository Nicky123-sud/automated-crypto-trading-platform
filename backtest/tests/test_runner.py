"""S3-04: the backtest runner end to end with synthetic data (no Docker, no database).

The Freqtrade step and the catalog are replaced by seams; everything between them (intents, the
pessimistic re-fill at 1x and 2x costs, metrics, baselines, splits, the report and its hash) is the
real code. The Docker step itself is exercised against the pinned image in the PR's local evidence.
"""

from __future__ import annotations

import io
import json
import shutil
from collections.abc import Sequence
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest
from backtest import g1, run
from backtest import report as rpt
from backtest.candles import TIMEFRAMES, Gap, GapError, check_period, gaps, load_candles
from backtest.costs import NoCost
from backtest.fills import Candle
from backtest.freqtrade_job import LOG_NAME, MARKETS, rules_from_snapshot
from backtest.minutes import Minutes
from backtest.regime import WARMUP, label_at, labels
from backtest.store import LocalStore
from backtest.store.catalog import Run
from backtest_synthetic import START, STEP, calibration_toml, candles, export, minutes_of, trade

END = START + timedelta(days=2)
COUNT = 576  # two days of 5m candles
STRATEGY = "SignalWithStop"


def at(index: int) -> datetime:
    return START + index * STEP


def series(pairs: Sequence[str] = ("BTC/USDT",)) -> dict[str, list[Candle]]:
    return {pair: candles(pair, COUNT) for pair in pairs}


def default_trades() -> list[dict[str, Any]]:
    """Entries the pessimistic rules can fill (a limit at the next high), exits at a low."""
    out = []
    for start in (60, 160, 260, 360):
        source = candles("BTC/USDT", COUNT)
        entry = source[start + 1]
        out.append(
            trade(
                "BTC/USDT",
                at(start),
                at(start + 20),
                str(entry.high),  # a limit at the next candle's high always trades through
                str(source[start + 20].low),
                stop=str((entry.low * Decimal("0.9")).quantize(Decimal("0.01"))),
            )
        )
    return out


class Recorded:
    def __init__(self) -> None:
        self.calls: list[tuple[bytes, bytes, Run, str]] = []

    def __call__(
        self, store: object, report_json: bytes, report_md: bytes, run_row: Run, commit: str
    ) -> tuple[str, str]:
        self.calls.append((report_json, report_md, run_row, commit))
        return "a" * 64, "run-1"


@pytest.fixture
def files(tmp_path: Path) -> dict[str, Path]:
    calibration = tmp_path / "costs.toml"
    calibration.write_text(calibration_toml())
    strategy = tmp_path / "strategy.py"
    strategy.write_text("class SignalWithStop: pass\n")
    store = tmp_path / "store"
    store.mkdir()
    return {"calibration": calibration, "strategy": strategy, "store": store, "tmp": tmp_path}


def argv(files: dict[str, Path], *extra: str, pairs: str = "BTC/USDT") -> list[str]:
    return [
        "--strategy",
        STRATEGY,
        "--strategy-file",
        str(files["strategy"]),
        "--from",
        START.isoformat(),
        "--to",
        END.isoformat(),
        "--pairs",
        pairs,
        "--calibration",
        str(files["calibration"]),
        *extra,
    ]


def seams(
    files: dict[str, Path],
    *,
    data: dict[str, list[Candle]] | None = None,
    exported: str | None = None,
    record: Any = None,
    log: str | None = None,
) -> run.Seams:
    loaded = data if data is not None else series(("BTC/USDT", "ETH/USDT", "BNB/USDT"))

    def load(
        pairs: Sequence[str], timeframe: str, start: datetime, end: datetime
    ) -> dict[str, list[Candle]]:
        found = gaps({p: loaded[p] for p in pairs}, timeframe, start, end)
        if found:
            raise GapError(found)
        return {p: loaded[p] for p in pairs}

    def backtest(workdir: Path, strategy: str, start: datetime, end: datetime) -> str:
        assert (workdir / "config.json").is_file()
        assert (workdir / "market" / "api" / "v3" / "exchangeInfo").is_file()
        if log is not None:
            (workdir / LOG_NAME).write_text(log)
        return exported if exported is not None else export(STRATEGY, default_trades())

    return run.Seams(
        load=load,
        minutes=lambda pairs, start, end: minutes_of({p: loaded[p] for p in pairs}),
        backtest=backtest,
        record=record or Recorded(),
        store=lambda env: LocalStore(files["store"]),
        out=io.StringIO(),
    )


ENV = {"BACKTEST_CODE_COMMIT": "c" * 40}


def test_one_command_produces_the_full_report(files: dict[str, Path]) -> None:
    recorded = Recorded()
    s = seams(files, record=recorded)
    assert run.main(argv(files), ENV, s) == 0
    ((report_json, report_md, row, commit),) = recorded.calls
    report = json.loads(report_json)
    assert set(report["costs"]) == {"x1", "x2"}
    for level in ("x1", "x2"):
        data = report["costs"][level]
        assert set(data["baselines"]) == {"hold_cash", "buy_and_hold_btc"}
        assert set(data["metrics"]) >= {
            "net_pnl",
            "win_rate",
            "profit_factor",
            "expectancy",
            "max_drawdown",
            "sharpe",
            "sortino",
            "calmar",
            "cagr",
            "exposure",
            "turnover",
            "total_fees",
            "trade_count",
        }
        assert data["by_pair"] and data["by_regime"]
        # The first two trades lose over 2% of the day's 1,000; the third is asked for that day.
        assert data["fills_by_status"] == {"daily_pause": 1, "filled": 3}
    x1, x2 = (Decimal(report["costs"][lv]["metrics"]["total_fees"]) for lv in ("x1", "x2"))
    assert x2 == 2 * x1  # the doubled-cost level doubles every component
    assert report["start_balance"]["label"].startswith("simulated")
    assert report["verdict"] == "inconclusive"  # 3 trades: below the 30-trade minimum
    assert row.strategy == "signal_with_stop" and row.run_kind == "backtest"
    assert row.inputs_hash == report["inputs_hash"] and commit == "c" * 40
    assert all(isinstance(v, str) for v in (row.metrics or {}).values())
    assert b"# Backtest: SignalWithStop" in report_md
    summary = s.out.getvalue()  # type: ignore[attr-defined]
    assert summary.startswith(
        "strategy=SignalWithStop verdict=inconclusive g1=fail pairs=[BTC/USDT own=fail "
    )
    assert "net_pnl" not in summary and "1000" not in summary  # no metrics, no balance


def test_the_report_counts_refused_entries_and_names_what_is_not_simulated(
    files: dict[str, Path],
) -> None:
    """S3-16 Part B: counts go to the private report only, never to the printed summary."""
    recorded = Recorded()
    line = "INFO - entry_refused stage=size reason=exposure_cap_pair\n"
    s = seams(files, record=recorded, log=line * 3)
    assert run.main(argv(files), ENV, s) == 0
    ((report_json, report_md, _row, _commit),) = recorded.calls
    report = json.loads(report_json)
    assert report["entries_refused"] == {"exposure_cap_pair": 3}
    assert b"exposure_cap_pair 3" in report_md
    assert report["not_simulated"] == list(rpt.NOT_SIMULATED)
    assert b"the halt at the 10% drawdown floor" in report_md
    assert b"daily pause after a 2% loss" not in report_md  # it is simulated since TD-71
    assert "exposure_cap_pair" not in s.out.getvalue()  # type: ignore[attr-defined]


@pytest.mark.parametrize(("log", "said"), [(None, b"not counted"), ("quiet\n", b"): none")])
def test_refusals_not_counted_differ_from_none_refused(
    files: dict[str, Path], log: str | None, said: bytes
) -> None:
    recorded = Recorded()
    assert run.main(argv(files), ENV, seams(files, record=recorded, log=log)) == 0
    ((report_json, report_md, _row, _commit),) = recorded.calls
    assert json.loads(report_json)["entries_refused"] == (None if log is None else {})
    assert said in report_md


def test_every_run_records_its_g1_verdict_and_criterion_flags(files: dict[str, Path]) -> None:
    """S3-11 Part A: the row's verdict is G1's (criteria unchanged); flags carry no values."""
    recorded = Recorded()
    assert run.main(argv(files), ENV, seams(files, record=recorded)) == 0
    ((report_json, report_md, row, _commit),) = recorded.calls
    report = json.loads(report_json)
    assert row.verdict == "fail" == report["g1"]["verdict"]  # a week of data, 4 trades
    assert report["verdict"] == "inconclusive"  # the runner's own 2x-cost verdict is kept
    flags = {k: v for k, v in (row.metrics or {}).items() if k.startswith(run.G1_FLAG)}
    assert set(flags) == {f"{run.G1_FLAG}{c}" for c in g1.CRITERIA}
    assert set(flags.values()) <= {"0", "1"}
    assert flags["g1_trade_count"] == "0" and flags["g1_data_coverage"] == "0"
    # B1: the sideways rule is still a proposal (#223), so the verdict is recorded as provisional.
    assert (row.metrics or {})[run.G1_RULE_MARKER] == g1.SIDEWAYS_RULE_STATUS == "proposed"
    reasons = report["g1"]["reasons"]
    assert reasons and all(isinstance(r, str) for r in reasons)
    values = {str(v) for level in report["costs"].values() for v in level["metrics"].values()}
    numbers = {v for v in values if v not in {"None", "0"} and not v.isdigit()}
    assert not any(n in r for n in numbers for r in reasons)  # no metric value (A32)
    assert set(report["g1"]) == {"verdict", "reasons"}  # summary only: no criteria detail
    assert b"- G1 verdict: **fail**" in report_md


def test_the_same_inputs_give_the_same_hash_and_report(files: dict[str, Path]) -> None:
    first, second = Recorded(), Recorded()
    assert run.main(argv(files), ENV, seams(files, record=first)) == 0
    assert run.main(argv(files), ENV, seams(files, record=second)) == 0
    assert first.calls[0][0] == second.calls[0][0]  # byte-identical report
    assert first.calls[0][2].inputs_hash == second.calls[0][2].inputs_hash
    changed = Recorded()
    other_commit = {"BACKTEST_CODE_COMMIT": "d" * 40}
    assert run.main(argv(files), other_commit, seams(files, record=changed)) == 0
    assert changed.calls[0][2].inputs_hash != first.calls[0][2].inputs_hash  # code is an input


def test_a_planted_gap_refuses_the_run(files: dict[str, Path]) -> None:
    data = series(("BTC/USDT", "ETH/USDT", "BNB/USDT"))
    del data["BTC/USDT"][100:103]
    recorded = Recorded()
    err = io.StringIO()
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr("sys.stderr", err)
        code = run.main(argv(files), ENV, seams(files, data=data, record=recorded))
    assert code == run.REFUSED
    assert "gaps" in err.getvalue() and "(3)" in err.getvalue()
    assert recorded.calls == []


@pytest.mark.parametrize(
    ("extra", "pairs", "message"),
    [
        ((), "DOGE/USDT", "not approved"),
        (("--balance", "0"), "BTC/USDT", "positive"),
        (("--entry-window", "0"), "BTC/USDT", "positive"),
    ],
)
def test_bad_arguments_are_refused(
    files: dict[str, Path], extra: tuple[str, ...], pairs: str, message: str
) -> None:
    err = io.StringIO()
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr("sys.stderr", err)
        assert run.main(argv(files, *extra, pairs=pairs), ENV, seams(files)) == run.REFUSED
    assert message in err.getvalue()


def test_a_missing_strategy_file_or_calibration_is_refused(files: dict[str, Path]) -> None:
    files["strategy"].unlink()
    assert run.main(argv(files), ENV, seams(files)) == run.REFUSED
    files["strategy"].write_text("x")
    files["calibration"].unlink()
    assert run.main(argv(files), ENV, seams(files)) == run.REFUSED


def test_a_naive_period_is_refused_by_the_parser(files: dict[str, Path]) -> None:
    args = argv(files)
    args[args.index("--from") + 1] = "2026-01-01T00:00:00"
    with pytest.raises(SystemExit):
        run.main(args, ENV, seams(files))


def test_a_freqtrade_failure_writes_no_report(files: dict[str, Path]) -> None:
    recorded = Recorded()
    assert (
        run.main(argv(files), ENV, seams(files, exported="not json", record=recorded))
        == run.FREQTRADE_FAILED
    )
    assert recorded.calls == []


def test_an_export_with_another_pair_is_refused(files: dict[str, Path]) -> None:
    other = [trade("ETH/USDT", at(60), at(80), "3000", "3001")]
    assert run.main(argv(files), ENV, seams(files, exported=export(STRATEGY, other))) == run.REFUSED


def test_a_store_failure_is_exit_4_and_no_summary(files: dict[str, Path]) -> None:
    def broken(*_: object) -> tuple[str, str]:
        raise RuntimeError("catalog down")

    s = seams(files, record=broken)
    assert run.main(argv(files), ENV, s) == run.STORE_FAILED
    assert s.out.getvalue() == ""  # type: ignore[attr-defined]


def test_an_existing_export_file_can_be_reused(files: dict[str, Path]) -> None:
    path = files["tmp"] / "export.json"
    path.write_text(export(STRATEGY, default_trades()))
    s = seams(files, exported="never read")
    assert run.main(argv(files, "--export", str(path)), ENV, s) == 0


def test_two_pairs_split_by_pair(files: dict[str, Path]) -> None:
    recorded = Recorded()
    eth = candles("ETH/USDT", COUNT)
    trades = [
        *default_trades(),
        trade("ETH/USDT", at(60), at(80), str(eth[61].high), str(eth[80].low)),
    ]
    s = seams(files, exported=export(STRATEGY, trades), record=recorded)
    assert run.main(argv(files, pairs="BTC/USDT,ETH/USDT"), ENV, s) == 0
    report = json.loads(recorded.calls[0][0])
    assert set(report["costs"]["x1"]["by_pair"]) == {"BTC/USDT", "ETH/USDT"}
    # Every metric per pair (ADR-013): the parts add up to the whole, at both cost levels.
    for level in report["costs"].values():
        parts = level["metrics_by_pair"]
        assert set(parts) == {"BTC/USDT", "ETH/USDT"}
        for name in ("net_pnl", "trade_count", "total_fees"):
            whole = Decimal(str(level["metrics"][name]))
            added = sum(Decimal(str(p["metrics"][name])) for p in parts.values())
            assert abs(added - whole) < Decimal("1e-20")  # the last digit of 28 is rounded
        for pair, seen in parts.items():
            assert seen["metrics"]["net_pnl"] == level["by_pair"][pair]["net_pnl"]
    found = report["g1_by_pair"]
    assert {v["own_verdict"] for v in found.values()} == {"fail"}
    assert "trade_count" in found["ETH/USDT"]["failed"]
    out = s.out.getvalue()  # type: ignore[attr-defined]
    assert " pairs=[BTC/USDT own=fail with_whole_run=fail failed=data_coverage," in out
    numbers = {str(v) for p in parts.values() for v in p["metrics"].values() if "." in str(v)}
    assert numbers and not any(n in out for n in numbers)  # no metric value is printed (A32)
    assert "| ETH/USDT | fail | fail |" in recorded.calls[0][1].decode()


def test_the_catalog_name_of_a_strategy_class() -> None:
    assert run.catalog_name("SignalWithStop") == "signal_with_stop"
    assert run.catalog_name("EmaRsiTrend2") == "ema_rsi_trend2"
    for bad in ("signal", "Bad-Name", "", "X" * 65):
        with pytest.raises(ValueError):
            run.catalog_name(bad)


def test_the_code_commit_comes_from_git_or_the_override(monkeypatch: pytest.MonkeyPatch) -> None:
    assert run._code_commit({"BACKTEST_CODE_COMMIT": "abc"}) == "abc"
    head = run._code_commit({})
    assert len(head.split("+")[0]) == 40
    monkeypatch.setattr(shutil, "which", lambda _: None)
    with pytest.raises(ValueError, match="code commit"):
        run._code_commit({})


# Candles and gaps -------------------------------------------------------------------------------


def test_gaps_are_grouped_into_ranges() -> None:
    data = candles("BTC/USDT", 20)
    holes = [c for i, c in enumerate(data) if i not in {3, 4, 10, 19}]
    found = gaps({"BTC/USDT": holes}, "5m", START, at(20))
    assert found == [
        Gap("BTC/USDT", at(3), at(4), 2),
        Gap("BTC/USDT", at(10), at(10), 1),
        Gap("BTC/USDT", at(19), at(19), 1),
    ]
    assert gaps({"BTC/USDT": data}, "5m", START, at(20)) == []


@pytest.mark.parametrize("timeframe", ["15m", "1h", "4h", "1d"])
def test_gaps_are_found_at_every_research_timeframe(timeframe: str) -> None:
    step = TIMEFRAMES[timeframe]
    one = Decimal(1)
    data = [Candle(START + i * step, one, one, one, one, one) for i in range(6) if i != 3]
    found = gaps({"BTC/USDT": data}, timeframe, START, START + 6 * step)
    assert [(g.start, g.end, g.missing) for g in found] == [(START + 3 * step, START + 3 * step, 1)]


@pytest.mark.parametrize(
    ("pairs", "timeframe", "start", "end", "message"),
    [
        ([], "5m", START, END, "at least one"),
        (["BTC/USDT", "BTC/USDT"], "5m", START, END, "twice"),
        (["BTC/USDT"], "2h", START, END, "timeframe"),
        (["BTC/USDT"], "5m", START.replace(tzinfo=None), END, "timezone"),
        (["BTC/USDT"], "5m", END, START, "end after"),
    ],
)
def test_the_period_is_checked(
    pairs: list[str], timeframe: str, start: datetime, end: datetime, message: str
) -> None:
    with pytest.raises(ValueError, match=message):
        check_period(pairs, timeframe, start, end)


class FakeCursor:
    def __init__(self, rows: dict[str, list[tuple[Any, ...]]]) -> None:
        self.rows, self.pair = rows, ""

    def __enter__(self) -> FakeCursor:
        return self

    def __exit__(self, *args: object) -> None:
        return None

    def execute(self, sql: str, params: dict[str, Any]) -> None:
        assert params["exchange"] == "binance" and params["tf"] == "5m"
        self.pair = params["pair"]

    def fetchall(self) -> list[tuple[Any, ...]]:
        return self.rows[self.pair]


class FakeConn:
    def __init__(self, rows: dict[str, list[tuple[Any, ...]]]) -> None:
        self.rows = rows

    def cursor(self) -> FakeCursor:
        return FakeCursor(self.rows)


def test_candles_load_from_the_database_and_refuse_a_gap() -> None:
    rows = [
        (c.open_time, c.open, c.high, c.low, c.close, c.volume) for c in candles("BTC/USDT", 12)
    ]
    loaded = load_candles(FakeConn({"BTC/USDT": rows}), ["BTC/USDT"], "5m", START, at(12))
    assert len(loaded["BTC/USDT"]) == 12 and loaded["BTC/USDT"][0].open_time == START
    with pytest.raises(GapError) as refused:
        load_candles(FakeConn({"BTC/USDT": rows[:5] + rows[6:]}), ["BTC/USDT"], "5m", START, at(12))
    assert refused.value.gaps == (Gap("BTC/USDT", at(5), at(5), 1),)


# Regimes, rules, report pieces ------------------------------------------------------------------


def test_regime_labels_warm_up_then_follow_the_trend() -> None:
    table = labels(candles("BTC/USDT", 300))
    values = list(table.values())
    # The trend needs TREND_PERIOD averages plus their slope window: the first label is at 99.
    assert values[0] == WARMUP and values[98] == WARMUP and values[99] != WARMUP
    later = set(values[200:])
    assert later <= {f"{t}_{v}" for t in ("up", "down", "flat") for v in ("high", "low")}
    assert {"up", "down"} <= {label.split("_")[0] for label in later}
    assert label_at(table, None) == WARMUP
    assert label_at(table, datetime(2030, 1, 1, tzinfo=UTC)) == WARMUP


def test_rules_come_from_the_committed_snapshot() -> None:
    rules = rules_from_snapshot(MARKETS, ["BTC/USDT", "ETH/USDT", "BNB/USDT"])
    assert rules["BTC/USDT"].tick_size == Decimal("0.01")
    assert rules["BTC/USDT"].step_size == Decimal("0.00001")
    assert rules["ETH/USDT"].step_size == Decimal("0.0001")
    assert rules["BNB/USDT"].min_qty == Decimal("0.001")
    assert rules["BNB/USDT"].tick_size == Decimal("0.1")  # 0.01 until December 2026
    assert all(r.min_notional == Decimal(5) for r in rules.values())


def test_nocost_is_refused_in_a_report() -> None:
    with pytest.raises(rpt.NoCostError):
        rpt.PerPairCosts({"BTC/USDT": NoCost()})
    with pytest.raises(rpt.NoCostError):
        rpt.PerPairCosts({})
    data = series()
    with pytest.raises(rpt.NoCostError):
        rpt.build(
            strategy=STRATEGY,
            pairs=["BTC/USDT"],
            timeframe="5m",
            step=STEP,
            start=START,
            end=END,
            candles=data,
            baseline_candles=data["BTC/USDT"],
            rules=rules_from_snapshot(MARKETS, ["BTC/USDT"]),
            levels=[rpt.Level(1, [], NoCost()), rpt.Level(2, [], NoCost())],
            regimes={},
            start_balance=Decimal(1000),
            inputs="0" * 64,
            entry_index=15,
            minutes=minutes_of(data),
        )


def test_a_report_needs_both_cost_levels() -> None:
    data = series()
    with pytest.raises(ValueError, match="1x and the 2x"):
        rpt.build(
            strategy=STRATEGY,
            pairs=["BTC/USDT"],
            timeframe="5m",
            step=STEP,
            start=START,
            end=END,
            candles=data,
            baseline_candles=data["BTC/USDT"],
            rules={},
            levels=[rpt.Level(1, [], NoCost())],
            regimes={},
            start_balance=Decimal(1000),
            inputs="0" * 64,
            entry_index=15,
            minutes=minutes_of(data),
        )


@pytest.mark.parametrize(
    ("net", "trades", "baselines", "lost", "expected"),
    [
        (Decimal(5), 10, [Decimal(0)], 0, "inconclusive"),
        (Decimal(5), 30, [Decimal(0), Decimal(4)], 0, "pass"),
        (Decimal(5), 30, [Decimal(0), Decimal(4)], 1, "inconclusive"),
        (Decimal(5), 30, [Decimal(0), Decimal(6)], 0, "fail"),
        (Decimal(-1), 40, [Decimal(-5)], 0, "fail"),
    ],
)
def test_the_verdict(
    net: Decimal, trades: int, baselines: list[Decimal], lost: int, expected: str
) -> None:
    assert rpt.verdict(net, trades, baselines, lost=lost) == expected


def test_buy_and_hold_needs_room_and_data(files: dict[str, Path]) -> None:
    data = candles("BTC/USDT", 40)
    rules = rules_from_snapshot(MARKETS, ["BTC/USDT"])
    costs = run._cost_models(run.DEFAULT_FEES, files["calibration"], ["BTC/USDT"], 1)
    minutes = minutes_of({"BTC/USDT": data})

    def hold(index: int, held_minutes: Minutes = minutes) -> Any:
        return rpt.buy_and_hold(
            data,
            rules["BTC/USDT"],
            costs,
            Decimal(1000),
            STEP,
            entry_index=index,
            minutes=held_minutes,
        )

    with pytest.raises(ValueError, match="before and after"):
        hold(0)
    with pytest.raises(rpt.CostInputsError, match="volume or ATR"):
        hold(2)  # ten minutes of history: too little for the ATR
    with pytest.raises(rpt.CostInputsError, match="1m candle is missing"):
        hold(20, Minutes.of({}))
    equity, (held,) = hold(20)
    assert equity[:20] == (Decimal(1000),) * 20 and held.fees > 0


def test_an_open_position_is_marked_at_each_close() -> None:
    from backtest.fills import Fill  # noqa: PLC0415

    data = series()
    still_open = Fill(
        0,
        "BTC/USDT",
        "open_at_end",
        None,
        Decimal("0.01"),
        entry_time=at(10),
        entry_price=data["BTC/USDT"][10].open,
    )
    acc = rpt.account([still_open], data, Decimal(1000))
    assert acc.trades == () and acc.counts == {"open_at_end": 1}
    assert acc.equity[5] == Decimal(1000)
    closes = data["BTC/USDT"]
    assert acc.equity[20] == Decimal(1000) + (closes[20].close - closes[10].open) * Decimal("0.01")


@pytest.mark.parametrize("status", ["proposed", "approved"])
def test_the_catalog_accepts_only_a_rule_status_besides_decimal_strings(status: str) -> None:
    fields: dict[str, Any] = {
        "strategy": "signal_with_stop",
        "run_kind": "backtest",
        "period_start": datetime(2026, 1, 1, tzinfo=UTC),
        "period_end": datetime(2026, 2, 1, tzinfo=UTC),
        "pairs": ["BTC/USDT"],
        "config_hash": "a" * 64,
        "inputs_hash": "b" * 64,
    }
    Run(**fields, metrics={"net_pnl": "1.5", "g1rule_sideways": status})
    for bad in ({"g1rule_sideways": "maybe"}, {"g1rule_sideways": "1"}, {"net_pnl": "proposed"}):
        with pytest.raises(ValueError, match="metric"):
            Run(**fields, metrics=bad)


def test_the_one_minute_candles_are_part_of_the_inputs_hash(files: dict[str, Path]) -> None:
    """TD-46: other 1-minute data can change every cost, so it cannot share a hash."""
    hashes = []
    for digest in ("a", "a", "b"):
        recorded = Recorded()
        s = seams(files, record=recorded)
        made = s.minutes
        assert made is not None

        found = made(["BTC/USDT"], START, END)
        found.digests, found.missing = {"BTC/USDT": digest}, {"BTC/USDT": 7}
        s.minutes = lambda pairs, start, end, found=found: found
        assert run.main(argv(files), ENV, s) == 0
        ((report_json, report_md, row, _commit),) = recorded.calls
        assert json.loads(report_json)["missing_minutes"] == {"BTC/USDT": 7}
        used = json.loads(report_json)["exchange_rules"]
        assert used == {"snapshot": MARKETS.name, "price_step": {"BTC/USDT": "0.01"}}
        assert f"- Order rules: `{MARKETS.name}`; price step BTC/USDT 0.01\n".encode() in report_md
        assert b"1m candles missing (a fill there is no_data): {'BTC/USDT': 7}" in report_md
        hashes.append(row.inputs_hash)
    assert hashes[0] == hashes[1] != hashes[2]


def test_a_missing_minute_under_the_baseline_refuses_and_closes(
    files: dict[str, Path], capsys: pytest.CaptureFixture[str]
) -> None:
    closed: list[bool] = []
    recorded = Recorded()
    s = seams(files, record=recorded)
    s.minutes = lambda pairs, start, end: Minutes(
        lambda pair, since, until: [], close=lambda: closed.append(True)
    )
    assert run.main(argv(files), ENV, s) == run.REFUSED
    assert "a 1m candle is missing" in capsys.readouterr().err
    assert recorded.calls == [] and closed == [True]


def test_a_one_minute_run_uses_its_own_candles() -> None:
    def never(pairs: Sequence[str], start: datetime, end: datetime) -> Minutes:
        raise AssertionError("a 1m run already has the 1m candles")

    held = series()
    minutes = run.minutes_for(run.Seams(minutes=never), {}, held, "1m", START, END)
    found = minutes.opening("BTC/USDT", START)
    assert found is not None and found.volume == held["BTC/USDT"][0].volume
    with pytest.raises(ValueError, match="DATABASE_URL is not set"):
        run.minutes_for(run.Seams(), {}, held, "5m", START, END)
