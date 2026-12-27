"""S7-02 Part A (#94): what stops a chaos scenario, and that each scenario can fail.

No container is started: ``docker`` is a fake here. The scenarios themselves (``tests/chaos``) run
only on the owner's computer.
"""

from __future__ import annotations

import copy
import io
import json
import shutil
import subprocess
import sys
from collections.abc import Callable, Mapping, Sequence
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest

ROOT = Path(__file__).resolve().parents[2]
for folder in ("scripts", "tests/chaos"):
    sys.path.insert(0, str(ROOT / folder))

import afrikafx as tool  # noqa: E402 - after the path above
import c1_database_restart as c1  # noqa: E402 - after the path above
import c2_redis_outage as c2  # noqa: E402
import chaos_stack as chaos  # noqa: E402

SOCKET = "unix:///var/run/docker.sock"
SAFE: dict[str, Any] = {
    "name": "afrikafx-chaos",
    "services": {
        "db": {
            "image": "timescale",
            "environment": {"POSTGRES_PASSWORD": "x"},
            "ports": [{"host_ip": "127.0.0.1", "published": "15432", "target": 5432}],
            "volumes": [{"type": "volume", "source": "db-data"}],
        },
        "api": {"build": {}, "image": "afrikafx-chaos-api:local", "environment": None},
        "freqtrade": {
            "environment": {"ALERT_TELEGRAM_TOKEN": "", "FT_CONFIG": "x"},
            "volumes": [{"type": "bind", "source": "/x", "read_only": True}],
        },
    },
    "volumes": {"db-data": {"name": "afrikafx-chaos_db-data"}},
    "networks": {"default": {"name": "afrikafx-chaos_default"}},
}


class Keyboard(io.StringIO):
    def isatty(self) -> bool:
        return True


class FakeDocker:
    def __init__(self, endpoint: str = SOCKET, config: Mapping[str, Any] = SAFE) -> None:
        self.endpoint, self.config = endpoint, config
        self.calls: list[tuple[str, ...]] = []
        self.envs: list[dict[str, str]] = []

    def __call__(self, command: Sequence[str], env: Mapping[str, str]) -> tool.Result:
        self.calls.append(tuple(command))
        self.envs.append(dict(env))
        if "context" in command:
            return tool.Result(0, self.endpoint + "\n")
        if "config" in command:
            return tool.Result(0, json.dumps(self.config))
        return tool.Result(1, "nothing runs in this test")

    def started(self) -> bool:
        return any({"up", "down", "start", "stop", "kill"} & set(call) for call in self.calls)


@pytest.fixture(autouse=True)
def _clean_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in (*chaos.NOT_THE_OWNERS_COMPUTER, *chaos.ADDRESSES, "DOCKER_HOST"):
        monkeypatch.delenv(name, raising=False)


def _never(_stack: object) -> None:
    raise AssertionError("the scenario must not start")


def _run(docker: FakeDocker, answer: str = "yes\n") -> int:
    return chaos.main("a test", _never, stdin=Keyboard(answer), runner=docker)


# The safeguards ---------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("CI", "true"),
        ("GITHUB_ACTIONS", "true"),
        ("CLAUDE_CODE_REMOTE", "true"),
        ("BINANCE_TESTNET_API_KEY", "private-value"),
        ("BINANCE_TESTNET_API_SECRET", "private-value"),
        ("FREQTRADE__EXCHANGE__KEY", "private-value"),
        ("exchange_api_key", "private-value"),
        ("DOCKER_HOST", "tcp://10.0.0.5:2375"),
        ("DOCKER_HOST", "ssh://someone@server.example"),
        ("DATABASE_URL", "postgresql+psycopg://u:private-value@db.example/trading"),
        ("REDIS_URL", "redis://cache.example:6379/0"),
    ],
)
def test_the_environment_can_refuse(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], name: str, value: str
) -> None:
    monkeypatch.setenv(name, value)
    docker = FakeDocker()
    assert _run(docker) == 2
    said = capsys.readouterr().out
    assert "REFUSED" in said
    assert "private-value" not in said
    assert not docker.started()


@pytest.mark.parametrize("endpoint", ["tcp://10.0.0.5:2375", "ssh://server.example", ""])
def test_docker_elsewhere_is_refused(endpoint: str) -> None:
    docker = FakeDocker(endpoint)
    assert _run(docker) == 2
    assert not docker.started()


@pytest.mark.parametrize("answer", ["", "\n", "y\n", "YES\n", "no\n", "yes please\n"])
def test_only_the_whole_word_yes_starts(answer: str) -> None:
    docker = FakeDocker()
    assert _run(docker, answer) == 2
    assert not docker.started()


def test_a_yes_that_nobody_typed_is_refused() -> None:
    docker = FakeDocker()
    assert chaos.main("a test", _never, stdin=io.StringIO("yes\n"), runner=docker) == 2
    assert not docker.started()


def test_a_typed_yes_starts_and_always_removes_its_own_project() -> None:
    docker = FakeDocker()
    assert _run(docker) == 2  # this fake cannot start anything: NOT RUN
    assert docker.started()
    for call in docker.calls:
        if "compose" in call:
            assert call[2:4] == ("-p", "afrikafx-chaos")
            assert "tradeplat" not in " ".join(call)
    assert docker.calls[-1][-3:] == ("down", "--volumes", "--remove-orphans")


@pytest.mark.parametrize("text", ["{}", '{"dry_run": false}', '{"dry_run": "true"}'])
def test_a_bot_that_is_not_dry_run_is_refused(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, text: str
) -> None:
    config = tmp_path / "config.json"
    config.write_text(text)
    monkeypatch.setattr(tool, "BOT_CONFIG", config)
    docker = FakeDocker()
    assert _run(docker) == 2
    assert not docker.started()


def _port(config: dict[str, Any], **change: object) -> None:
    config["services"]["db"]["ports"][0].update(change)


@pytest.mark.parametrize(
    ("words", "change"),
    [
        ("not the throwaway", lambda c: c.update(name="tradeplat")),
        ("volumes", lambda c: c["volumes"]["db-data"].update(name="tradeplat_db-data")),
        ("volumes", lambda c: c["volumes"]["db-data"].update(external=True)),
        ("networks", lambda c: c["networks"]["default"].update(name="tradeplat_default")),
        ("beyond this computer", lambda c: _port(c, host_ip="0.0.0.0")),  # noqa: S104
        ("beyond this computer", lambda c: _port(c, host_ip=None)),
        ("port of the owner's", lambda c: _port(c, published="5432")),
        ("image name", lambda c: c["services"]["api"].update(image="tradeplat-api:local")),
        ("container name", lambda c: c["services"]["api"].update(container_name="api")),
        ("write to", lambda c: c["services"]["freqtrade"]["volumes"][0].update(read_only=False)),
        (
            "exchange key",
            lambda c: c["services"]["api"].update(environment={"BINANCE_API_KEY": "private"}),
        ),
        (
            "alert channel",
            lambda c: c["services"]["freqtrade"]["environment"].update(
                {"ALERT_TELEGRAM_TOKEN": "p"}
            ),
        ),
        (
            "replaces dry_run",
            lambda c: c["services"]["freqtrade"]["environment"].update(FREQTRADE__DRY_RUN="false"),
        ),
    ],
)
def test_a_stack_that_shares_anything_is_refused(
    capsys: pytest.CaptureFixture[str], words: str, change: Callable[[dict[str, Any]], None]
) -> None:
    config = copy.deepcopy(SAFE)
    chaos.refuse_shared(config)  # safe until the one change
    change(config)
    docker = FakeDocker(config=config)
    assert _run(docker) == 2
    said = capsys.readouterr().out
    assert words in said
    assert "private" not in said
    assert not docker.started()


def test_the_owners_settings_never_reach_the_throwaway_stack(tmp_path: Path) -> None:
    docker = FakeDocker()
    owners = {name: "the-owners" for name in chaos.compose_names()}
    owners |= {"COMPOSE_PROJECT_NAME": "tradeplat", "COMPOSE_FILE": "x", "PATH": "/bin"}
    stack = chaos.ChaosStack(tmp_path, docker, owners)
    stack.config()
    assert "the-owners" not in docker.envs[-1].values()
    assert not [name for name in docker.envs[-1] if name.startswith("COMPOSE_")]
    call = docker.calls[-1]
    assert Path(call[call.index("--env-file") + 1]).read_text() == ""
    for value in stack.values.values():
        assert value not in " ".join(call) + stack.override.read_text()


def test_the_real_compose_files_pass_the_check(tmp_path: Path) -> None:
    """Only reads the files: ``docker compose config`` needs no running Docker."""
    docker = shutil.which("docker")
    if docker is None or subprocess.run([docker, "compose", "version"], check=False).returncode:  # noqa: S603
        pytest.skip("Docker Compose is not installed")
    config = chaos.ChaosStack(tmp_path).config()
    chaos.refuse_shared(config)
    assert set(config["services"]) == {
        "db", "redis", "api", "risk", "freqtrade", "marketfeed", "practicefeed",
    }  # fmt: skip
    (network,) = config["networks"].values()
    assert network["ipam"]["config"] == [{"subnet": chaos.SUBNET}]


# Each scenario can fail ---------------------------------------------------------------------------


def _until(ready: Callable[[], bool], seconds: float) -> float | None:
    return seconds if any(ready() for _ in range(3)) else None


class Database:
    """A platform that behaves, except for the one ``fault``."""

    def __init__(self, fault: str = "") -> None:
        self.fault = fault
        self.halt = "initial"
        self.cleared = self.runs = self.requests = 0
        self.away = self.returned = False
        self.reasons = ""

    def sql(self, statement: str) -> str:
        if statement == c1.RELEASE:
            self.halt = ""
        elif statement == c1.SET:
            self.halt = "L2 at 10:00"
            return "set"
        elif "FROM reconciliation_runs WHERE id > " in statement:
            self.runs += 1
            wrong = {"never compared": "", "difference": "unexplained"}
            return wrong.get(self.fault, "clean") if self.returned else "clean"
        known = {c1.HALT: self.halt, c1.CLEARED: self.cleared, c1.NEWEST_RUN: self.runs}
        return str(known.get(statement, ""))

    def must(self, _step: str, *args: str) -> str:
        self.away = args[0] in ("stop", "kill")
        if not self.away:
            self.returned = True
            if self.fault == "halt lost":
                self.halt = ""
            if self.fault == "halt set again":
                self.halt = "L2 at 10:01"
            if self.fault == "cleared":
                self.cleared = 1
        return ""

    def ask_entry(self) -> bool:
        if self.away:
            return self.fault == "approved while away"
        self.requests += 1
        self.reasons = "platform_halt:L2" if self.halt else "reconciliation_missing"
        if self.returned and self.fault == "another reason":
            self.reasons = "reconciliation_missing"
        if self.fault == "always the halt":
            self.reasons = "platform_halt:L2"
        return self.returned and self.fault == "approved"

    def last_refusal(self) -> str:
        return f"{self.requests}:{self.reasons}"


def test_c1_passes_on_a_platform_that_behaves() -> None:
    c1.scenario(Database(), _until)


@pytest.mark.parametrize(
    "fault",
    [
        "halt lost",
        "halt set again",
        "cleared",
        "another reason",
        "approved",
        "approved while away",
        "never compared",
        "difference",
        "always the halt",
    ],
)
def test_c1_fails_on(fault: str) -> None:
    with pytest.raises(chaos.FailedError):
        c1.scenario(Database(fault), _until)


LIVE = {"source": "live", "bid": "1", "ask": "1", "last": "1", "stale": False}
GONE = {"source": "unavailable", "bid": None, "ask": None, "last": None, "stale": None}
START = datetime(2026, 12, 27, 10, tzinfo=UTC)


class Redis:
    """The API as a client sees it, with a clock that only ``sleep`` moves."""

    def __init__(self, fault: str = "") -> None:
        self.fault, self.seconds = fault, 0.0
        self.away = self.returned = False

    def now(self) -> datetime:
        return START + timedelta(seconds=self.seconds)

    def sleep(self, seconds: float) -> None:
        self.seconds += seconds

    def must(self, _step: str, *args: str) -> str:
        self.away = args[0] == "stop"
        self.returned = not self.away
        self.seconds += 1
        return ""

    def sign_in(self) -> tuple[int, Redis]:
        if self.away:
            return (200 if self.fault == "sign-in open" else 503), self
        return (503 if self.returned and self.fault == "no sign-in back" else 200), self

    def request(self, _method: str, path: str) -> tuple[int, dict[str, Any]]:
        if path == c2.READY:
            down = self.away and self.fault != "never away"
            return (503, {"checks": {"redis": "fail"}}) if down else (200, {})
        self.seconds += 1
        price = dict(LIVE, symbol="BTC/USDT", exchange_ts=self.now().isoformat())
        if self.fault == "no price at first":
            price = dict(GONE, symbol="BTC/USDT")
        if self.away:
            price = {
                "old price as live": price,
                "number without a source": dict(price, source="unavailable"),
                "stale": dict(price, stale=True),
            }.get(self.fault, dict(GONE, symbol="BTC/USDT"))
        if self.returned and self.fault == "old price after it":
            price["exchange_ts"] = START.isoformat()
        if self.away and self.fault == "error":
            return 500, {}
        return 200, {"prices": [price]}


def _outage(fault: str) -> Redis:
    redis = Redis(fault)
    c2.scenario(redis, _until, sleep=redis.sleep, clock=lambda: redis.seconds, now=redis.now)
    return redis


@pytest.mark.parametrize("behaviour", ["", "stale"])
def test_c2_passes_and_watches_the_whole_minute(behaviour: str) -> None:
    assert _outage(behaviour).seconds > 60


@pytest.mark.parametrize(
    "fault",
    [
        "old price as live",
        "number without a source",
        "sign-in open",
        "no sign-in back",
        "old price after it",
        "error",
    ],
)
def test_c2_fails_on(fault: str) -> None:
    with pytest.raises(chaos.FailedError):
        _outage(fault)


@pytest.mark.parametrize("fault", ["no price at first", "never away"])
def test_c2_without_its_preconditions_is_not_a_pass(fault: str) -> None:
    with pytest.raises(chaos.NotRunError):
        _outage(fault)
