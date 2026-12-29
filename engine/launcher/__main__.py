"""Starts the bot with the approved configuration in force and keeps it there (S4-23, ADR-018).

    python -m engine.launcher            (the Freqtrade container's entry point)

1. Ask the risk service, over the bot's own signed connection, what the owner has approved.
   No answer within :data:`FIRST_ANSWER_SECONDS`: start in cash, and ask again.
2. Write the bot's settings into a private temporary directory (``plan.render``).
3. Check that the strategy holds exactly the approved parameters (``check``); if not, cash.
4. Run the guard on those settings, last: anything but dry-run, spot and no credentials stops
   here with exit code 1, whatever was approved.
5. Run Freqtrade. Every :data:`POLL_SECONDS` ask again; when the answer has changed, stop it the
   way ``docker stop`` does and go back to 2. Its database keeps the open positions and their
   stops. No answer changes nothing: the risk service then refuses every entry by itself.

If Freqtrade ends by itself, this process ends with its exit code. If it runs but its own web server
has not answered for :data:`SILENT_SECONDS` (it could not load the markets, or it hangs), it is
stopped and this process ends with 1. Compose then starts the container again (S6-14). It places no
order, holds no exchange key, and prints the strategy, the version or the reason for cash, never a
parameter.
"""

from __future__ import annotations

import json
import os
import shutil
import signal
import subprocess  # nosec B404 - fixed arguments, no shell
import sys
import tempfile
import time
import urllib.request
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from pathlib import Path
from threading import Event
from typing import Any, Final

import engine.strategy
import tradecore
from engine.launcher.plan import CONFIG_FILE, Plan, plan_of, render
from engine.strategy.risk_http import HttpRiskClient
from tradecore.strategycode import StrategyCodeError, strategy_code_hash

POLL_SECONDS: Final = 15.0
FIRST_ANSWER_SECONDS: Final = 30.0
STOP_SECONDS: Final = 60.0  # then the bot is killed; its database is transactional

SILENT_SECONDS: Final = 300.0  # no answer from the bot itself for this long: start it again
PING_URL: Final = "http://127.0.0.1:8080/api/v1/ping"

NOT_CONNECTED: Final = "risk_service_not_configured"
NO_ANSWER: Final = "risk_service_unavailable"
PARAMETERS: Final = "parameters_refused"

Ask = Callable[[], dict[str, Any] | None]


@dataclass(frozen=True)
class Settings:
    """Where things are inside the container."""

    base_config: Path
    strategies: Path
    guard: Path
    database: str
    image: str = ""  # the pinned image this container was made from

    @classmethod
    def from_env(cls, env: Mapping[str, str]) -> Settings:
        user_data = "/freqtrade/user_data"
        return cls(
            base_config=Path(env.get("FT_CONFIG", "/freqtrade/config/config.dry-run.json")),
            strategies=Path(env.get("TRADEPLAT_STRATEGIES", f"{user_data}/strategies")),
            guard=Path("/guard/validate_config.py"),
            database=f"sqlite:///{user_data}/tradesv3.dryrun.sqlite",
            image=env.get("TRADEPLAT_BOT_IMAGE", ""),
        )


def ask_from_env(env: Mapping[str, str]) -> Ask | None:
    """The question to the risk service, or ``None`` when the bot has no account or key."""
    url, account = env.get("TRADEPLAT_RISK_URL", ""), env.get("TRADEPLAT_ACCOUNT_ID", "")
    key = env.get("RISK_SERVICE_KEY", "")
    if not (url and account and key):
        return None
    try:
        client = HttpRiskClient(
            url,
            key.encode("utf-8"),
            account_id=account,
            strategy="launcher",
            config_version="none",
            key_id=env.get("RISK_SERVICE_KEY_ID") or None,
        )
    except ValueError:
        return None
    return client.configurations


def say(line: str) -> None:
    sys.stdout.write(f"launcher: {line}\n")
    sys.stdout.flush()


def answers() -> bool:
    """Whether the bot's own web server answers."""
    try:
        with urllib.request.urlopen(PING_URL, timeout=3) as response:  # nosec B310 - fixed http address
            return bool(response.status == 200)
    except OSError:
        return False


@dataclass
class Launcher:
    settings: Settings
    ask: Ask | None
    poll: float = POLL_SECONDS
    first: float = FIRST_ANSWER_SECONDS
    pause: Callable[[float], None] = time.sleep
    alive: Callable[[], bool] = answers
    silent: float = SILENT_SECONDS
    _child: subprocess.Popen[bytes] | None = field(default=None, init=False)
    _stopping: Event = field(default_factory=Event, init=False)

    def run(self) -> int:
        signal.signal(signal.SIGTERM, self._stop)
        signal.signal(signal.SIGINT, self._stop)
        wanted = self._first_plan()
        while not self._stopping.is_set():
            with tempfile.TemporaryDirectory(prefix="bot-") as private:
                changed, code = self._run_plan(wanted, Path(private))
            if changed is None:
                return code
            wanted = changed
        return 0

    def _stop(self, *_: object) -> None:
        self._stopping.set()
        if self._child is not None:
            self._child.terminate()

    def _next_plan(self) -> Plan | None:
        answer = None if self.ask is None else self.ask()
        return None if answer is None else plan_of(answer, self.settings.strategies)

    def _first_plan(self) -> Plan:
        if self.ask is None:
            return Plan(cash_reason=NOT_CONNECTED)
        waited = 0.0
        while (
            (plan := self._next_plan()) is None
            and waited < self.first
            and not self._stopping.is_set()
        ):
            self.pause(1.0)
            waited += 1.0
        return plan or Plan(cash_reason=NO_ANSWER)

    def _run_plan(self, wanted: Plan, private: Path) -> tuple[Plan | None, int]:
        """Run the bot for ``wanted``: the plan that replaces it, or ``None`` and an exit code."""
        running, work = wanted, private / "wanted"
        work.mkdir(mode=0o700)
        self._render(running, work)
        if running.approved is not None and not self._holds_parameters(work):
            running, work = Plan(cash_reason=PARAMETERS), private / "cash"
            work.mkdir(mode=0o700)
            self._render(running, work)
        guard = [sys.executable, str(self.settings.guard), str(work / CONFIG_FILE)]
        if subprocess.run(guard, check=False).returncode != 0:  # noqa: S603  # nosec B603 - fixed arguments
            return None, 1
        if self._stopping.is_set():
            return None, 0
        say(f"starting the bot: {running.status}")
        self._child = subprocess.Popen(  # noqa: S603  # nosec B603 - fixed arguments
            [
                *(shutil.which("freqtrade") or "freqtrade", "trade", "--dry-run"),
                *("--config", str(work / CONFIG_FILE)),
                *("--strategy-path", str(work / "strategies")),
                *("--db-url", self.settings.database),
            ],
            env={
                **os.environ,
                "TRADEPLAT_CONFIG_VERSION": running.version,
                "TRADEPLAT_CONFIG_STATUS": running.status,
                "TRADEPLAT_CODE_SHA256": self._code(running, work) or "",
            },
        )
        if self._stopping.is_set():  # the signal came between the check above and the start
            self._child.terminate()
        return self._watch(self._child, wanted)

    def _render(self, plan: Plan, work: Path) -> None:
        base = json.loads(self.settings.base_config.read_text(encoding="utf-8"))
        render(plan, base, self.settings.strategies, work)

    def _code(self, plan: Plan, work: Path) -> str | None:
        """S4-28: the hash of the very files the bot is about to load. The risk service compares it
        with its own; a missing or different one only ever refuses entries."""
        folders = [Path(package.__path__[0]) for package in (engine.strategy, tradecore)]
        started = time.monotonic()
        try:
            found = strategy_code_hash(
                work / "strategies" / f"{plan.strategy}.py", folders, self.settings.image
            )
            say(f"hashed the strategy code in {(time.monotonic() - started) * 1000:.0f} ms")
            return found
        except (StrategyCodeError, OSError) as error:
            say(f"the code cannot be hashed ({error}); the risk service refuses every entry")
            return None

    @staticmethod
    def _holds_parameters(work: Path) -> bool:
        command = [sys.executable, "-m", "engine.launcher.check", str(work)]
        return subprocess.run(command, check=False).returncode == 0  # noqa: S603  # nosec B603 - fixed arguments

    def _watch(self, child: subprocess.Popen[bytes], wanted: Plan) -> tuple[Plan | None, int]:
        heard = time.monotonic()
        while True:
            try:
                return None, child.wait(self.poll)
            except subprocess.TimeoutExpired:
                pass
            if self.alive():
                heard = time.monotonic()
            elif time.monotonic() - heard > self.silent and not self._stopping.is_set():
                say(f"the bot has not answered for {self.silent:.0f} seconds; ending it")
                self._end(child)
                return None, 1
            found = None if self._stopping.is_set() else self._next_plan()
            if found is None or found == wanted:
                continue
            say(f"the approved configuration changed: {found.status}; restarting the bot")
            self._end(child)
            return found, 0

    def _end(self, child: subprocess.Popen[bytes]) -> None:
        child.terminate()
        try:
            child.wait(STOP_SECONDS)
        except subprocess.TimeoutExpired:
            child.kill()
            child.wait()
        self._child = None


def main() -> int:
    env = os.environ
    return Launcher(Settings.from_env(env), ask_from_env(env)).run()


if __name__ == "__main__":
    raise SystemExit(main())
