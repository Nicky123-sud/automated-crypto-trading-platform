"""S3-04: the Freqtrade step, without Docker (the pinned image runs in the PR's local evidence).

``subprocess.run`` is replaced: the tests check the exact command (pinned image, no network, guard
first, read-only mounts) and every failure path (non-zero exit, timeout, no export)."""

from __future__ import annotations

import json
import subprocess
import zipfile
from datetime import timedelta
from pathlib import Path
from typing import Any

import pytest
from backtest import freqtrade_job as job
from backtest_synthetic import START, candles

STRATEGY = "SignalWithStop"


@pytest.fixture
def workdir(tmp_path: Path) -> Path:
    strategy = tmp_path / "fixture.py"
    strategy.write_text("class SignalWithStop: pass\n")
    root = tmp_path / "work"
    root.mkdir()
    job.prepare(root, {"BTC/USDT": candles("BTC/USDT", 30)}, "5m", 1000, strategy)
    return root


def test_prepare_writes_data_config_markets_and_strategy(workdir: Path) -> None:
    rows = json.loads((workdir / "data" / "binance" / "BTC_USDT-5m.json").read_text())
    assert len(rows) == 30 and rows[0][0] == int(START.timestamp()) * 1000
    assert all(isinstance(v, str) for v in rows[0][1:])  # written from Decimal text
    config = json.loads((workdir / "config.json").read_text())
    assert config["dry_run"] is True and config["trading_mode"] == "spot"
    assert config["exchange"]["key"] == "" and config["exchange"]["secret"] == ""
    assert config["exchange"]["pair_whitelist"] == ["BTC/USDT"]
    assert config["exchange"]["ccxt_config"]["urls"]["api"]["public"] == job.MARKET_URL
    assert (workdir / "market" / "api" / "v3" / "exchangeInfo").read_bytes() == (
        job.MARKETS.read_bytes()
    )
    assert (workdir / "strategies" / "fixture.py").is_file()


def test_the_prepared_config_passes_the_dry_run_guard(workdir: Path) -> None:
    from engine.guard.validate_config import problems  # noqa: PLC0415

    assert problems(json.loads((workdir / "config.json").read_text())) == []


def test_the_image_is_the_compose_pin() -> None:
    image = job.pinned_image()
    assert image.startswith("freqtradeorg/freqtrade:") and "@sha256:" in image


def test_a_compose_file_without_a_pin_is_refused(tmp_path: Path) -> None:
    compose = tmp_path / "compose.yaml"
    compose.write_text("services:\n  freqtrade:\n    image: freqtradeorg/freqtrade:latest\n")
    with pytest.raises(job.FreqtradeError, match="no pinned"):
        job.pinned_image(compose)


class FakeRun:
    def __init__(
        self, code: int = 0, *, write: str | None = "json", log: str = "boom\nlast line"
    ) -> None:
        self.code, self.write, self.log = code, write, log
        self.command: list[str] = []

    def __call__(self, command: list[str], **kwargs: Any) -> subprocess.CompletedProcess[str]:
        self.command = command
        assert kwargs["timeout"] > 0 and kwargs["check"] is False
        results = Path(next(v.split(":/work")[0] for v in command if v.endswith(":/work:rw")))
        results = results / "results"
        body = json.dumps({"strategy": {STRATEGY: {"trades": []}}})
        if self.write == "json":
            (results / "backtest-result-2026.json").write_text(body)
            (results / "backtest-result-2026.meta.json").write_text("{}")
        elif self.write == "zip":
            with zipfile.ZipFile(results / "backtest-result-2026.zip", "w") as archive:
                archive.writestr("backtest-result-2026.json", body)
                archive.writestr("backtest-result-2026_config.json", "{}")
        return subprocess.CompletedProcess(command, self.code, "", self.log)


@pytest.mark.parametrize("write", ["json", "zip"])
def test_run_in_docker_returns_the_export(
    workdir: Path, monkeypatch: pytest.MonkeyPatch, write: str
) -> None:
    fake = FakeRun(write=write)
    monkeypatch.setattr("backtest.freqtrade_job.subprocess.run", fake)
    text = job.run_in_docker(workdir, STRATEGY, START, START + timedelta(days=1), image="img@x")
    assert json.loads(text)["strategy"][STRATEGY]["trades"] == []
    command = fake.command
    assert command[:3] == ["docker", "run", "--rm"]
    assert command[command.index("--network") + 1] == "none"  # no exchange call
    assert "img@x" in command
    script = command[-1]
    assert script.index("validate_config.py") < script.index("freqtrade backtesting")
    assert "http.server" in script and f"--strategy {STRATEGY}" in script
    mounts = [command[i + 1] for i, v in enumerate(command) if v == "-v"]
    assert all(m.endswith(":ro") for m in mounts if not m.endswith(":/work:rw"))


LOG = """\
2026-01-01 - engine.strategy.base - INFO - entry_refused stage=size reason=exposure_cap_pair
2026-01-01 - engine.strategy.base - INFO - entry_refused stage=size reason=exposure_cap_pair
2026-01-01 - engine.strategy.base - INFO - entry_refused stage=approve reason=above_sized_quantity
2026-01-01 - engine.strategy.base - WARNING - entry_refused stage=size error=MoneyError
2026-01-01 - freqtrade.optimize.backtesting - INFO - Backtesting with data
"""


def exported(**fields: Any) -> str:
    return json.dumps({"strategy": {STRATEGY: {"trades": [], **fields}}})


def test_refused_entries_are_counted_by_reason(workdir: Path) -> None:
    (workdir / job.LOG_NAME).write_text(LOG)
    assert job.refused_entries(workdir, exported(rejected_signals=7), STRATEGY) == {
        "MoneyError": 1,
        "above_sized_quantity": 1,
        "exposure_cap_pair": 2,
        "max_open_trades": 7,
    }
    assert "max_open_trades" not in (job.refused_entries(workdir, exported(), STRATEGY) or {})


def test_without_a_log_the_refusals_are_unknown_not_zero(workdir: Path) -> None:
    assert job.refused_entries(workdir, exported(), STRATEGY) is None


def test_run_in_docker_keeps_the_log_the_refusals_are_counted_in(
    workdir: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("backtest.freqtrade_job.subprocess.run", FakeRun(log=LOG))
    text = job.run_in_docker(workdir, STRATEGY, START, START + timedelta(days=1), image="i")
    refused = job.refused_entries(workdir, text, STRATEGY)
    assert refused is not None and refused["exposure_cap_pair"] == 2


def test_the_strategy_base_still_logs_refusals_in_the_counted_form() -> None:
    """The count reads the bot's own log line; a new wording there must not count as zero."""
    source = (job.REPO_ROOT / "engine" / "strategy" / "base.py").read_text(encoding="utf-8")
    logged = [line for line in source.splitlines() if '"entry_refused ' in line]
    assert len(logged) == source.count("entry_refused ") >= 6
    assert all(job._REFUSED.search(line.replace("%s", "x")) for line in logged)


def test_run_in_docker_uses_the_pinned_image_by_default(
    workdir: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    fake = FakeRun()
    monkeypatch.setattr("backtest.freqtrade_job.subprocess.run", fake)
    job.run_in_docker(workdir, STRATEGY, START, START + timedelta(days=1))
    assert job.pinned_image() in fake.command


def test_a_failed_backtest_raises_with_the_tail(
    workdir: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("backtest.freqtrade_job.subprocess.run", FakeRun(code=2, write=None))
    with pytest.raises(job.FreqtradeError, match="exited 2") as failed:
        job.run_in_docker(workdir, STRATEGY, START, START + timedelta(days=1), image="i")
    assert "last line" in str(failed.value)


def test_a_timeout_raises(workdir: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    def slow(command: list[str], **kwargs: Any) -> None:
        raise subprocess.TimeoutExpired(command, kwargs["timeout"])

    monkeypatch.setattr("backtest.freqtrade_job.subprocess.run", slow)
    with pytest.raises(job.FreqtradeError, match="timed out"):
        job.run_in_docker(workdir, STRATEGY, START, START + timedelta(days=1), image="i", timeout=5)


def test_no_export_raises(workdir: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("backtest.freqtrade_job.subprocess.run", FakeRun(write=None))
    with pytest.raises(job.FreqtradeError, match="no backtest export"):
        job.run_in_docker(workdir, STRATEGY, START, START + timedelta(days=1), image="i")


def test_an_archive_without_a_result_raises(tmp_path: Path) -> None:
    with zipfile.ZipFile(tmp_path / "backtest-result-1.zip", "w") as archive:
        archive.writestr("backtest-result-1_config.json", "{}")
    with pytest.raises(job.FreqtradeError, match="holds no result"):
        job.export_text(tmp_path)


def test_rules_need_the_pair_and_its_filters(tmp_path: Path) -> None:
    with pytest.raises(job.FreqtradeError, match="no exchange rules for DOGE/USDT"):
        job.rules_from_snapshot(job.MARKETS, ["DOGE/USDT"])
    snapshot = tmp_path / "info.json"
    snapshot.write_text(json.dumps({"symbols": [{"symbol": "BTCUSDT", "filters": []}]}))
    with pytest.raises(job.FreqtradeError, match="lacks"):
        job.rules_from_snapshot(snapshot, ["BTC/USDT"])
