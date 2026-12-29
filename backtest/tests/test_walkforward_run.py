"""S3-06: the Freqtrade walk-forward source and the walk-forward command (no Docker, no database).

A fake ``freqtrade backtesting`` stands in for the pinned image: it reads the candle file and the
parameter file the source wrote into the work directory, and trades like Freqtrade at the end of
the data (no entry without a next candle; a position still open is closed on the last candle).
Everything else (intents, the re-fill at 1x and 2x costs, the walk-forward, the verdict and the
report) is the real code. The strategy runs against the pinned image in the PR's local evidence.
"""

from __future__ import annotations

import io
import json
from collections.abc import Sequence
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest
from backtest import walkforward_run as wfr
from backtest.fills import Candle
from backtest.freqtrade_job import MARKETS, pinned_image
from backtest.freqtrade_source import FreqtradeSource, parameter_file
from backtest.run import Seams
from backtest.store import LocalStore
from backtest.store.catalog import Run
from backtest_synthetic import START, STEP, calibration_toml, candles, export, minutes_of, trade

from tradecore.strategycode import strategy_code_hash

STRATEGY = "TrendEmaRsi"
DAYS = 8
COUNT = DAYS * 288
ENV = {"BACKTEST_CODE_COMMIT": "c" * 40}


def at_ms(ms: int) -> datetime:
    return datetime.fromtimestamp(ms // 1000, tz=UTC)


class FakeFreqtrade:
    """Reads what a real backtest would read; enters every ``every`` candles, holds ``hold``."""

    def __init__(self) -> None:
        self.calls: list[tuple[datetime, datetime, dict[str, Any]]] = []

    def __call__(self, workdir: Path, strategy: str, start: datetime, end: datetime) -> str:
        assert (workdir / "config.json").is_file()
        params_file = next((workdir / "strategies").glob("*.json"))
        params = json.loads(params_file.read_text(encoding="utf-8"))
        assert params["strategy_name"] == strategy
        buy = params["params"]["buy"]
        self.calls.append((start, end, buy))
        rows = json.loads((workdir / "data" / "binance" / "BTC_USDT-5m.json").read_text())
        times = [at_ms(r[0]) for r in rows]
        assert max(times) < end  # the walk-forward never hands a later candle
        inside = [i for i, t in enumerate(times) if t >= start]
        trades = []
        every, hold = int(buy["every"]), int(buy.get("hold", 3))
        i = inside[0] if inside else len(rows)
        while i + 1 < len(rows):
            if (i - inside[0]) % every == 0:
                u = min(i + hold, len(rows) - 1)
                nxt = rows[i + 1]
                trades.append(
                    trade(
                        "BTC/USDT",
                        times[i],
                        times[u],
                        nxt[2],  # a limit at the next candle's high always trades through
                        rows[u][3],
                        stop=str((Decimal(nxt[3]) * Decimal("0.9")).quantize(Decimal("0.01"))),
                    )
                )
                i = u + 1
            else:
                i += 1
        return export(strategy, trades)


@pytest.fixture
def files(tmp_path: Path) -> dict[str, Path]:
    calibration = tmp_path / "costs.toml"
    calibration.write_text(calibration_toml())
    strategy = tmp_path / "trend_ema_rsi.py"
    strategy.write_text("class TrendEmaRsi: pass\n")
    store = tmp_path / "store"
    store.mkdir()
    return {"calibration": calibration, "strategy": strategy, "store": store}


class Recorded:
    def __init__(self) -> None:
        self.calls: list[tuple[bytes, bytes, Run, str]] = []

    def __call__(
        self, store: object, report_json: bytes, report_md: bytes, row: Run, commit: str
    ) -> tuple[str, str]:
        self.calls.append((report_json, report_md, row, commit))
        return "a" * 64, "run-1"


def seams(files: dict[str, Path], fake: FakeFreqtrade, recorded: Recorded) -> Seams:
    data = {"BTC/USDT": candles("BTC/USDT", COUNT)}

    def load(
        pairs: Sequence[str], timeframe: str, start: datetime, end: datetime
    ) -> dict[str, list[Candle]]:
        return {p: data[p] for p in pairs}

    return Seams(
        load=load,
        minutes=lambda pairs, start, end: minutes_of({p: data[p] for p in pairs}),
        backtest=fake,
        record=recorded,
        store=lambda env: LocalStore(files["store"]),
        out=io.StringIO(),
    )


def argv(files: dict[str, Path], *extra: str) -> list[str]:
    return [
        "--strategy",
        STRATEGY,
        "--strategy-file",
        str(files["strategy"]),
        "--from",
        START.isoformat(),
        "--to",
        (START + timedelta(days=DAYS)).isoformat(),
        "--pairs",
        "BTC/USDT",
        "--calibration",
        str(files["calibration"]),
        "--windows",
        "5",
        "--in-sample-days",
        "2",
        "--out-of-sample-days",
        "1",
        "--warmup-candles",
        "30",
        "--grid",
        "every=12,24",
        "--seed",
        "7",
        *extra,
    ]


# The parameter file -------------------------------------------------------------------------------


def test_the_parameter_file_is_freqtrades_format_written_from_text() -> None:
    text = parameter_file(STRATEGY, {"ema_fast": 12, "atr_mult": Decimal("2.5")})
    assert json.loads(text) == {
        "strategy_name": STRATEGY,
        "params": {"buy": {"atr_mult": 2.5, "ema_fast": 12}},
    }
    assert '"atr_mult": 2.5' in text  # the Decimal's own digits


@pytest.mark.parametrize(
    ("params", "error"),
    [
        ({"Bad-Name": 1}, ValueError),
        ({"x": 0.5}, TypeError),
        ({"x": True}, TypeError),
        ({"x": Decimal("NaN")}, ValueError),
    ],
)
def test_the_parameter_file_refuses_bad_values(params: dict[str, Any], error: type) -> None:
    with pytest.raises(error):
        parameter_file(STRATEGY, params)


def test_the_source_hands_freqtrade_the_variant_and_only_the_given_candles(
    files: dict[str, Path],
) -> None:
    fake = FakeFreqtrade()
    source = FreqtradeSource(STRATEGY, files["strategy"], "5m", 1000, backtest=fake)
    series = candles("BTC/USDT", 600)
    start, end = series[100].open_time, series[400].open_time
    handed = {"BTC/USDT": [c for c in series if c.open_time < end]}
    intents = source(handed, {"every": 24}, start, end)
    assert fake.calls == [(start, end, {"every": 24})]
    assert intents
    assert all(start <= i.entry_time < end and i.exit_time < end for i in intents)


# The command --------------------------------------------------------------------------------------


def test_the_command_runs_the_walk_forward_and_records_a_private_report(
    files: dict[str, Path],
) -> None:
    fake, recorded = FakeFreqtrade(), Recorded()
    s = seams(files, fake, recorded)
    assert wfr.main(argv(files), ENV, s) == 0
    report_json, report_md, row, commit = recorded.calls[0]
    report = json.loads(report_json)
    assert report["report_version"] == "s3-05/v5"
    assert "the permission gate" in report["not_simulated"]  # S3-16
    assert report["exchange_rules"]["snapshot"] == MARKETS.name
    assert report["trials"] == 10  # 2 variants in each of 5 windows
    assert len(report["windows"]) == 5
    assert report["verdict"]["verdict"] in {"pass", "fail"}
    assert len(report["inputs_hash"]) == 64
    assert row.run_kind == "walk_forward"
    assert row.strategy == "trend_ema_rsi"
    assert row.verdict == report["verdict"]["verdict"]
    assert commit == "c" * 40
    assert b"# Walk-forward" in report_md
    # Every variant was handed to Freqtrade through its parameter file.
    assert {call[2]["every"] for call in fake.calls} == {12, 24}


def test_standard_output_is_the_redacted_summary_only(files: dict[str, Path]) -> None:
    fake, recorded = FakeFreqtrade(), Recorded()
    s = seams(files, fake, recorded)
    assert wfr.main(argv(files), ENV, s) == 0
    out = s.out.getvalue()  # type: ignore[attr-defined]
    assert out.startswith(f"strategy={STRATEGY} verdict=")
    assert "report=" + "a" * 64 in out and "run=run-1" in out
    report = json.loads(recorded.calls[0][0])
    chosen = {str(w["params"]["every"]) for w in report["windows"]}
    for value in chosen:
        assert f"every={value}" not in out
    assert "1000" not in out
    (seen,) = [found["verdict"] for found in report["by_pair"].values()]
    assert f" pairs=[BTC/USDT own={seen['own_verdict']} with_whole_run=" in out
    trades = [t for w in report["windows"] for t in w["costs"]["x1"]["trades"]]
    assert trades and not any(t["net_pnl"] in out or t["before_costs"] in out for t in trades)


def test_the_report_names_what_was_tested(files: dict[str, Path]) -> None:
    def tested(code: str) -> dict[str, Any]:
        files["strategy"].write_text(code)
        recorded = Recorded()
        assert wfr.main(argv(files), ENV, seams(files, FakeFreqtrade(), recorded)) == 0
        found: dict[str, Any] = json.loads(recorded.calls[0][0])["tested"]
        return found

    first = tested("# one\n")
    assert first == {
        "strategy": "trend_ema_rsi",
        "timeframe": "5m",
        "pairs": ["BTC/USDT"],
        "code_sha256": strategy_code_hash(files["strategy"], wfr.CODE_FOLDERS, pinned_image()),
        "code_commit": "c" * 40,
    }
    assert [folder.is_dir() for folder in wfr.CODE_FOLDERS] == [True, True]
    assert tested("# two\n")["code_sha256"] != first["code_sha256"]


def test_the_same_inputs_give_the_same_report(files: dict[str, Path]) -> None:
    first, second = Recorded(), Recorded()
    assert wfr.main(argv(files), ENV, seams(files, FakeFreqtrade(), first)) == 0
    assert wfr.main(argv(files), ENV, seams(files, FakeFreqtrade(), second)) == 0
    assert first.calls[0][0] == second.calls[0][0]


@pytest.mark.parametrize(
    ("extra", "message"),
    [
        (["--windows", "4"], "at least 5 windows"),
        (["--in-sample-days", "30"], "do not fit"),
        (["--grid", "every"], "expected name=value"),
        (["--grid", "hold=1,x"], "not a number"),
        (["--grid", "every=3"], "given twice"),
        (["--balance", "0"], "must be positive"),
    ],
)
def test_bad_arguments_are_refused(
    files: dict[str, Path], extra: list[str], message: str, capsys: pytest.CaptureFixture[str]
) -> None:
    fake, recorded = FakeFreqtrade(), Recorded()
    assert wfr.main(argv(files, *extra), ENV, seams(files, fake, recorded)) == wfr.REFUSED
    assert message in capsys.readouterr().err
    assert recorded.calls == []


def test_a_missing_strategy_file_is_refused(files: dict[str, Path]) -> None:
    files["strategy"].unlink()
    s = seams(files, FakeFreqtrade(), Recorded())
    assert wfr.main(argv(files), ENV, s) == wfr.REFUSED


def test_a_freqtrade_failure_is_reported(
    files: dict[str, Path], capsys: pytest.CaptureFixture[str]
) -> None:
    from backtest.freqtrade_job import FreqtradeError  # noqa: PLC0415

    def broken(workdir: Path, strategy: str, start: datetime, end: datetime) -> str:
        raise FreqtradeError("Freqtrade exited 1")

    s = seams(files, FakeFreqtrade(), Recorded())
    s.backtest = broken
    assert wfr.main(argv(files), ENV, s) == wfr.FREQTRADE_FAILED
    assert "Freqtrade exited 1" in capsys.readouterr().err


def test_a_store_failure_leaves_no_row(
    files: dict[str, Path], capsys: pytest.CaptureFixture[str]
) -> None:
    def failing(*args: object) -> tuple[str, str]:
        raise RuntimeError("store down")

    s = seams(files, FakeFreqtrade(), Recorded())
    s.record = failing
    assert wfr.main(argv(files), ENV, s) == wfr.STORE_FAILED
    assert "store down" in capsys.readouterr().err


def test_parse_grid_keeps_ints_and_decimals() -> None:
    grid = wfr.parse_grid(["ema_fast=8,12", "atr_mult=1.5,2.0"])
    assert grid.axes == (("ema_fast", (8, 12)), ("atr_mult", (Decimal("1.5"), Decimal("2.0"))))


def test_start_and_step_are_the_synthetic_series() -> None:
    assert timedelta(minutes=5) == STEP
    assert START.tzinfo is not None


def test_a_gap_in_the_candles_refuses_the_run(
    files: dict[str, Path], capsys: pytest.CaptureFixture[str]
) -> None:
    from backtest.candles import Gap, GapError  # noqa: PLC0415

    def gapped(
        pairs: Sequence[str], timeframe: str, start: datetime, end: datetime
    ) -> dict[str, list[Candle]]:
        raise GapError([Gap("BTC/USDT", start, start + STEP, 2)])

    s = seams(files, FakeFreqtrade(), Recorded())
    s.load = gapped
    assert wfr.main(argv(files), ENV, s) == wfr.REFUSED
    assert capsys.readouterr().err.startswith("REFUSED:")
