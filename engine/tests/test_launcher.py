"""S4-23 (#328): the launcher on the host. Freqtrade and the guard are small stand-in programs that
record how they were started; the real ones run in the practice end-to-end run and in the pinned
image (``engine/strategy/container_tests/test_approved_configuration.py``).
"""

from __future__ import annotations

import json
import os
import signal
import subprocess
import sys
import threading
import time
from dataclasses import replace
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest
from backtest.freqtrade_job import pinned_image
from backtest.walkforward_run import CODE_FOLDERS

from engine.launcher import __main__ as launcher
from engine.launcher.plan import Approved, Plan, class_name, plan_of, render
from engine.strategy.risk_http import strategy_name
from tradecore.strategycode import strategy_code_hash

ROOT = Path(__file__).resolve().parents[2]
STRATEGIES = ROOT / "engine" / "user_data" / "strategies"
BASE = ROOT / "engine" / "config" / "config.dry-run.json"
D = Decimal


def answer(*found: dict[str, Any], invalid: int = 0) -> dict[str, Any]:
    return {"configurations": list(found), "invalid": invalid}


def approved(**changes: Any) -> dict[str, Any]:
    fields = {
        "strategy": "trend_ema_rsi",
        "version": 3,
        "pairs": ["BTC/USDT"],
        "allocation": "0.4",
        "params": {"ema_fast": "11", "ema_slow": "49", "atr_mult": "2.5"},
        "timeframe": "1h",
    }
    return fields | changes


# What to run --------------------------------------------------------------------------------


def test_the_one_approved_configuration_is_the_plan() -> None:
    plan = plan_of(answer(approved()), STRATEGIES)
    assert plan.approved == Approved(
        "trend_ema_rsi",
        3,
        ("BTC/USDT",),
        D("0.4"),
        {"ema_fast": D(11), "ema_slow": D(49), "atr_mult": D("2.5")},
        "1h",
    )
    assert (plan.version, plan.status) == ("3", "trend_ema_rsi version 3 (approved)")


@pytest.mark.parametrize(
    ("given", "reason"),
    [
        (answer(), "no_approved_configuration"),
        (answer(invalid=1), "configuration_invalid"),
        (answer(approved(), invalid=1), "configuration_invalid"),
        (
            answer(approved(), approved(strategy="range_mean_reversion")),
            "several_strategies_in_force",
        ),
        (answer(approved(strategy="something_else")), "strategy_not_available"),
        (answer(approved(strategy="no_signal_strategy")), "strategy_not_available"),
        (answer(approved(allocation="1.5")), "configuration_invalid"),
        (answer(approved(allocation="x")), "configuration_invalid"),
        (answer(approved(pairs=[])), "configuration_invalid"),
        (answer(approved(params=None)), "configuration_invalid"),
        (answer(approved(timeframe="1m")), "configuration_invalid"),
        (answer(approved(timeframe=None)), "configuration_invalid"),
        (answer({}), "configuration_invalid"),
        ({}, "configuration_invalid"),
    ],
)
def test_anything_unclear_is_cash_with_its_reason(given: dict[str, Any], reason: str) -> None:
    plan = plan_of(given, STRATEGIES)
    assert plan == Plan(cash_reason=reason)
    assert (plan.strategy, plan.version) == ("no_signal_strategy", "none")
    assert plan.status == f"cash: {reason}"


def test_every_strategy_file_holds_the_class_its_name_says() -> None:
    for path in [*STRATEGIES.glob("*.py"), *(ROOT / "risk/e2e/strategies").glob("*.py")]:
        assert f"class {class_name(path.stem)}(" in path.read_text(encoding="utf-8")
        assert strategy_name(class_name(path.stem)) == path.stem


# What the bot starts from -------------------------------------------------------------------


def test_the_settings_carry_the_approval_and_change_nothing_else(tmp_path: Path) -> None:
    base = json.loads(BASE.read_text(encoding="utf-8"))
    config = json.loads(
        render(plan_of(answer(approved()), STRATEGIES), base, STRATEGIES, tmp_path).read_text()
    )
    changed = {k for k in config if config[k] != base.get(k)}
    assert changed == {
        "strategy",
        "initial_state",
        "tradable_balance_ratio",
        "exchange",
        "timeframe",
    }
    assert config["timeframe"] == "1h"
    assert (config["strategy"], config["initial_state"]) == ("TrendEmaRsi", "running")
    assert D(str(config["tradable_balance_ratio"])) == D("0.4")
    assert config["exchange"] == base["exchange"] | {"pair_whitelist": ["BTC/USDT"]}
    params = json.loads((tmp_path / "strategies" / "trend_ema_rsi.json").read_text())
    assert params == {
        "strategy_name": "TrendEmaRsi",
        "params": {"buy": {"ema_fast": 11, "ema_slow": 49, "atr_mult": 2.5}},
    }
    private = [tmp_path / "config.json", tmp_path / "approved.json"]
    assert all(path.stat().st_mode & 0o077 == 0 for path in private)
    assert (tmp_path / "strategies").stat().st_mode & 0o077 == 0


def test_cash_runs_the_strategy_that_never_signals(tmp_path: Path) -> None:
    base = json.loads(BASE.read_text(encoding="utf-8"))
    config = json.loads(render(Plan(cash_reason="x"), base, STRATEGIES, tmp_path).read_text())
    assert config == base | {"strategy": "NoSignalStrategy", "initial_state": "running"}
    assert [p.name for p in (tmp_path / "strategies").iterdir()] == ["no_signal_strategy.py"]


# The process --------------------------------------------------------------------------------

BOT = """#!{python}
import json, os, signal, sys, time
names = ("CONFIG_VERSION", "CONFIG_STATUS", "CODE_SHA256")
line = {{"TRADEPLAT_" + k: os.environ["TRADEPLAT_" + k] for k in names}}
config = json.load(open(sys.argv[sys.argv.index("--config") + 1]))
line |= {{"argv": sys.argv[1:], "strategy": config["strategy"]}}
signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))
with open({log!r}, "a") as log:
    log.write(json.dumps(line) + "\\n")
if {ends}: sys.exit(7)
time.sleep(60)
"""


class Stage:
    """A launcher whose answers, guard and bot the test controls."""

    def __init__(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        self.log = tmp_path / "started.log"
        self.bin = tmp_path / "bin"
        self.bin.mkdir()
        self.bot(ends=False)
        monkeypatch.setenv("PATH", f"{self.bin}{os.pathsep}{os.environ['PATH']}")
        monkeypatch.setattr(launcher.Launcher, "_holds_parameters", staticmethod(self.holds))
        self.parameters_hold = True
        self.now: dict[str, Any] | None = answer(approved())
        self.base = tmp_path / "base.json"
        self.base.write_text(BASE.read_text(encoding="utf-8"), encoding="utf-8")
        settings = launcher.Settings(
            self.base,
            STRATEGIES,
            ROOT / "engine/guard/validate_config.py",
            "sqlite:///x",
            pinned_image(),
        )
        self.launcher = launcher.Launcher(
            settings, lambda: self.now, poll=0.05, first=3.0, pause=lambda _: None
        )
        self.launcher.alive = lambda: True
        self.code: int | None = None
        # signal.signal works only in the main thread; the handler itself is tested below.
        monkeypatch.setattr(signal, "signal", lambda *_: None)

    def holds(self, _work: Path) -> bool:
        return self.parameters_hold

    def bot(self, *, ends: bool) -> None:
        path = self.bin / "freqtrade"
        path.write_text(BOT.format(python=sys.executable, log=str(self.log), ends=ends))
        path.chmod(0o755)

    def started(self) -> list[dict[str, Any]]:
        if not self.log.exists():
            return []
        return [json.loads(line) for line in self.log.read_text().splitlines()]

    def wait_for(self, count: int) -> list[dict[str, Any]]:
        until = time.monotonic() + 20
        while len(self.started()) < count and time.monotonic() < until:
            time.sleep(0.02)
        assert len(self.started()) == count
        return self.started()

    def __enter__(self) -> Stage:
        self.thread = threading.Thread(target=lambda: setattr(self, "code", self.launcher.run()))
        self.thread.start()
        return self

    def __exit__(self, *_: object) -> None:
        self.launcher._stop()
        self.thread.join(20)
        assert not self.thread.is_alive()


@pytest.fixture
def stage(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Stage:
    return Stage(tmp_path, monkeypatch)


def test_the_bot_starts_with_the_approved_configuration(stage: Stage) -> None:
    with stage:
        (bot,) = stage.wait_for(1)
        time.sleep(0.3)  # several polls with the same answer
        assert len(stage.started()) == 1
    assert bot["strategy"] == "TrendEmaRsi"
    assert bot["TRADEPLAT_CONFIG_VERSION"] == "3"
    assert bot["argv"][:2] == ["trade", "--dry-run"]
    # S4-28: the same hash as the research command records for this strategy.
    tested = strategy_code_hash(STRATEGIES / "trend_ema_rsi.py", CODE_FOLDERS, pinned_image())
    assert bot["TRADEPLAT_CODE_SHA256"] == tested
    assert stage.code == 0


def test_code_that_cannot_be_hashed_starts_the_bot_without_a_hash(stage: Stage) -> None:
    """The risk service then refuses every entry; exits go on."""
    stage.launcher.settings = replace(stage.launcher.settings, image="freqtrade:stable")
    with stage:
        (bot,) = stage.wait_for(1)
    assert bot["TRADEPLAT_CODE_SHA256"] == ""


def test_a_change_restarts_the_bot_and_an_outage_does_not(stage: Stage) -> None:
    with stage:
        stage.wait_for(1)
        stage.now = None  # the risk service is down: it refuses every entry by itself
        time.sleep(0.3)
        assert len(stage.started()) == 1
        stage.now = answer(approved(version=4, allocation="0.3"))
        assert stage.wait_for(2)[1]["TRADEPLAT_CONFIG_VERSION"] == "4"
        stage.now = answer()
        third = stage.wait_for(3)[2]
    assert third["strategy"] == "NoSignalStrategy"
    assert third["TRADEPLAT_CONFIG_STATUS"] == "cash: no_approved_configuration"


def test_parameters_the_strategy_does_not_hold_mean_cash_without_a_restart_loop(
    stage: Stage,
) -> None:
    stage.parameters_hold = False
    with stage:
        (bot,) = stage.wait_for(1)
        time.sleep(0.3)
        assert len(stage.started()) == 1
    assert bot["TRADEPLAT_CONFIG_STATUS"] == "cash: parameters_refused"
    assert bot["TRADEPLAT_CONFIG_VERSION"] == "none"


def test_without_an_answer_the_bot_starts_in_cash_and_keeps_asking(stage: Stage) -> None:
    stage.now = None
    with stage:
        assert stage.wait_for(1)[0]["TRADEPLAT_CONFIG_STATUS"] == "cash: risk_service_unavailable"
        stage.now = answer(approved())
        assert stage.wait_for(2)[1]["strategy"] == "TrendEmaRsi"


def test_without_an_account_or_key_it_stays_in_cash(stage: Stage) -> None:
    stage.launcher.ask = launcher.ask_from_env({"TRADEPLAT_RISK_URL": "http://risk:8100"})
    assert stage.launcher.ask is None
    with stage:
        (bot,) = stage.wait_for(1)
    assert bot["TRADEPLAT_CONFIG_STATUS"] == "cash: risk_service_not_configured"


def test_the_guard_has_the_last_word(stage: Stage, capfd: pytest.CaptureFixture[str]) -> None:
    live = json.loads(stage.base.read_text()) | {"dry_run": False}
    stage.base.write_text(json.dumps(live))
    assert stage.launcher.run() == 1
    assert "REFUSED: dry_run must be exactly true" in capfd.readouterr().err
    assert stage.started() == []


def test_a_bot_that_ends_by_itself_ends_the_launcher(stage: Stage) -> None:
    stage.bot(ends=True)
    assert stage.launcher.run() == 7


def test_a_silent_bot_is_ended_so_that_its_container_starts_again(
    stage: Stage, capfd: pytest.CaptureFixture[str]
) -> None:
    stage.launcher.alive = lambda: False
    stage.launcher.silent = 0.3
    began = time.monotonic()
    assert stage.launcher.run() == 1
    assert time.monotonic() - began > 0.3
    assert len(stage.started()) == 1
    assert "has not answered" in capfd.readouterr().out


def test_one_answer_starts_the_silence_again(stage: Stage) -> None:
    replies = iter([False, False, True] * 1000)
    stage.launcher.alive = lambda: next(replies)
    stage.launcher.silent = 0.4
    with stage:
        stage.wait_for(1)
        time.sleep(1.2)
        assert stage.code is None
    assert stage.code == 0


def test_the_bot_is_asked_on_its_own_address(monkeypatch: pytest.MonkeyPatch) -> None:
    assert launcher.PING_URL.startswith("http://127.0.0.1:")
    monkeypatch.setattr(launcher, "PING_URL", "http://127.0.0.1:1/api/v1/ping")
    assert launcher.answers() is False  # nothing listens there


def test_the_log_names_no_parameter_and_no_allocation(
    stage: Stage, capfd: pytest.CaptureFixture[str]
) -> None:
    with stage:
        stage.wait_for(1)
    said = capfd.readouterr().out
    assert "launcher: starting the bot: trend_ema_rsi version 3 (approved)" in said
    assert not any(value in said for value in ("2.5", "49", "0.4", "ema_fast"))


def test_the_key_and_account_make_the_question() -> None:
    env = {
        "TRADEPLAT_RISK_URL": "http://127.0.0.1:1",
        "TRADEPLAT_ACCOUNT_ID": "11111111-1111-4111-8111-111111111111",
        "RISK_SERVICE_KEY": "k" * 40,
    }
    ask = launcher.ask_from_env(env)
    assert ask is not None and ask() is None  # nothing listens there
    assert launcher.ask_from_env(env | {"TRADEPLAT_ACCOUNT_ID": "nobody"}) is None


def test_docker_stop_reaches_the_bot(stage: Stage, tmp_path: Path) -> None:
    """The real process: SIGTERM to the launcher ends the bot, then the launcher, cleanly."""
    user_data = tmp_path / "strategies"
    user_data.symlink_to(STRATEGIES)
    guard = ROOT / "engine" / "guard" / "validate_config.py"
    code = (
        "from pathlib import Path; from engine.launcher import __main__ as m;"
        f"s = m.Settings(Path({str(BASE)!r}), Path({str(user_data)!r}), Path({str(guard)!r}), 'x');"
        "raise SystemExit(m.Launcher(s, None).run())"
    )
    child = subprocess.Popen([sys.executable, "-c", code], cwd=ROOT)  # noqa: S603
    try:
        stage.wait_for(1)
        child.send_signal(signal.SIGTERM)
        assert child.wait(20) == 0
    finally:
        child.kill()
