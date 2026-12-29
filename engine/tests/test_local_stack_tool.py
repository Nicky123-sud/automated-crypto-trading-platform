"""TD-40 (#321): the owner's start/stop tool, against a fake ``docker`` (no container, no network).

The real run is the CI ``local-start`` job (``.github/scripts/local_start_check.py``).
"""

from __future__ import annotations

import base64
import importlib.util
import json
import re
import stat
import sys
from collections.abc import Mapping, Sequence
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest
from riskengine.notify import WORDS

ROOT = Path(__file__).resolve().parents[2]
ACCOUNT = "7f3c2b1a-0000-4000-8000-000000000001"
OTHER = "7f3c2b1a-0000-4000-8000-000000000002"
WALLET = json.loads((ROOT / "engine/config/config.dry-run.json").read_text())["dry_run_wallet"]


def _load() -> ModuleType:
    sys.path.insert(0, str(ROOT / "scripts"))  # as when the script itself is run
    spec = importlib.util.spec_from_file_location("afrikafx", ROOT / "scripts" / "afrikafx.py")
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules["afrikafx"] = module  # dataclasses resolve their module by name
    spec.loader.exec_module(module)
    return module


tool = _load()
MARKER = "s3cret-value-that-must-never-be-printed"


def full_env(**changes: str) -> dict[str, str]:
    values = {name: f"{MARKER}-{name.lower()}" for name in tool.REQUIRED}
    return {**values, **changes}


class FakeRun:
    """Records every command and answers it by the first matching word."""

    def __init__(self, **answers: tuple[int, str]) -> None:
        self.answers = answers
        self.calls: list[tuple[tuple[str, ...], dict[str, str]]] = []

    def __call__(self, command: Sequence[str], env: Mapping[str, str]) -> object:
        self.calls.append((tuple(command), dict(env)))
        for word, (code, out) in self.answers.items():
            if word in command:
                return tool.Result(code, out)
        return tool.Result(0, "")

    def commands(self) -> list[str]:
        return [" ".join(command) for command, _ in self.calls]


@pytest.fixture
def env_file(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    path = tmp_path / ".env"
    example = (ROOT / "infra" / "compose" / ".env.example").read_text(encoding="utf-8")
    (tmp_path / ".env.example").write_text(example, encoding="utf-8")
    monkeypatch.setattr(tool, "ENV_FILE", path)
    return path


def write_env(path: Path, values: Mapping[str, str]) -> None:
    path.write_text("".join(f"{k}={v}\n" for k, v in values.items()), encoding="utf-8")


# The settings file --------------------------------------------------------------------------------


def test_a_first_start_generates_every_required_value(env_file: Path) -> None:
    made = tool.ensure_env(env_file, env_file.with_name(".env.example"), database_exists=False)
    values = tool.parse_env(env_file.read_text())
    assert sorted(made) == sorted(tool.REQUIRED)
    assert tool.missing_names(values) == []
    assert len({values[name] for name in tool.REQUIRED}) == len(tool.REQUIRED)
    for name in ("TOTP_KEK", "PII_KEK"):
        assert len(base64.b64decode(values[name], validate=True)) == 32
    if sys.platform != "win32":
        assert stat.S_IMODE(env_file.stat().st_mode) == 0o600


def test_a_complete_file_is_left_byte_for_byte(env_file: Path) -> None:
    write_env(env_file, full_env())
    before = env_file.read_bytes()
    assert tool.ensure_env(env_file, env_file, database_exists=True) == []
    assert env_file.read_bytes() == before


@pytest.mark.parametrize("name", tool.PROTECTED)
@pytest.mark.parametrize("value", ["", "change-me"])
def test_a_lost_protected_key_is_never_replaced_once_data_exists(
    env_file: Path, name: str, value: str
) -> None:
    write_env(env_file, full_env(**{name: value}))
    before = env_file.read_bytes()
    with pytest.raises(tool.StackError) as refused:
        tool.ensure_env(env_file, env_file, database_exists=True)
    assert name in refused.value.what
    assert MARKER not in refused.value.what + refused.value.fix
    assert env_file.read_bytes() == before


def test_a_missing_file_with_an_existing_database_is_refused(env_file: Path) -> None:
    with pytest.raises(tool.StackError):
        tool.ensure_env(env_file, env_file.with_name(".env.example"), database_exists=True)
    assert not env_file.exists()


def test_safe_values_are_filled_in_and_nothing_else_changes(env_file: Path) -> None:
    write_env(env_file, full_env(RISK_SERVICE_KEY=""))
    made = tool.ensure_env(env_file, env_file, database_exists=True)
    values = tool.parse_env(env_file.read_text())
    assert made == ["RISK_SERVICE_KEY"]
    assert len(values["RISK_SERVICE_KEY"]) >= 32
    del values["RISK_SERVICE_KEY"]
    assert values == {k: v for k, v in full_env().items() if k != "RISK_SERVICE_KEY"}


def test_parse_env_reads_windows_files() -> None:
    text = "\ufeffA=1\r\n# B=2\r\n\r\nC=\"x=y\"\r\nexport D='z'\r\n"
    assert tool.parse_env(text) == {"A": "1", "C": "x=y", "D": "z"}


# What compose is given ----------------------------------------------------------------------------


def test_compose_gets_the_local_settings_and_the_owners_account() -> None:
    stack = tool.Stack(FakeRun(psql=(0, f"{ACCOUNT}\n")), {"PATH": "x"})
    stack.values = full_env()
    env = stack.compose_env()
    assert env["API_ENV"] == "local"
    assert env["WEBAUTHN_RP_ID"] == "localhost"
    assert env["FREQTRADE_DRYRUN_ACCOUNT_ID"] == ACCOUNT


def books(*rows: str, account: str = "") -> Any:
    """A stack whose owner has one account and whose capital table holds ``rows``."""

    def runner(command: Sequence[str], _env: Mapping[str, str]) -> object:
        if tool.PRACTICE_CAPITAL_SQL in command:
            return tool.Result(0, "".join(f"{row}\n" for row in rows))
        return tool.Result(0, f"{ACCOUNT}\n" if tool.OWNER_ACCOUNT_SQL in command else "")

    stack = tool.Stack(runner, {"TRADEPLAT_ACCOUNT_ID": "from-the-shell"})
    stack.values = full_env(TRADEPLAT_ACCOUNT_ID=account)
    return stack


def test_the_bot_and_the_books_get_the_account_once_its_balance_is_set() -> None:
    stack = books(f"{ACCOUNT}:simulated:{WALLET}.00")
    assert stack.practice_books().ready
    assert stack.compose_env()["TRADEPLAT_ACCOUNT_ID"] == ACCOUNT


@pytest.mark.parametrize(
    ("rows", "words"),
    [
        ([], "starting balance first"),
        ([f"{OTHER}:simulated:{WALLET}"], "starting balance first"),
        ([f"{ACCOUNT}:testnet:{WALLET}"], "not a practice account"),
        ([f"{ACCOUNT}:simulated:{WALLET}1"], "must be equal"),
    ],
)
def test_without_a_matching_practice_balance_nothing_is_joined(rows: list[str], words: str) -> None:
    stack = books(*rows)
    found = stack.practice_books()
    assert not found.ready
    assert words in found.note
    assert "TRADEPLAT_ACCOUNT_ID" not in stack.compose_env()


def test_the_account_in_the_settings_file_wins() -> None:
    stack = books(f"{ACCOUNT}:simulated:{WALLET}", account=OTHER)
    assert not stack.practice_books().ready
    assert stack.compose_env()["TRADEPLAT_ACCOUNT_ID"] == OTHER


@pytest.mark.parametrize("answer", ["", f"{ACCOUNT}\n{ACCOUNT}\n", "not-a-uuid\n"])
def test_without_exactly_one_owner_account_nobody_is_bound(answer: str) -> None:
    stack = tool.Stack(FakeRun(psql=(0, answer)), {})
    stack.values = full_env()
    assert "FREQTRADE_DRYRUN_ACCOUNT_ID" not in stack.compose_env()


def test_a_shell_variable_never_overrides_the_settings_file() -> None:
    stack = tool.Stack(FakeRun(), {"POSTGRES_PASSWORD": "from-the-shell"})
    stack.values = full_env()
    assert "POSTGRES_PASSWORD" not in stack.compose_env()


def test_the_database_password_is_escaped_in_the_url() -> None:
    stack = tool.Stack(FakeRun(), {})
    stack.values = full_env(**{"POSTGRES_PASSWORD": "a/b@c"})
    assert "trading_owner:a%2Fb%40c@127.0.0.1" in stack.database_env()["DATABASE_URL"]


# The state of the bot -----------------------------------------------------------------------------


def bot(config: object, status: int = 200) -> tuple[Any, str]:
    line, mode = tool.bot_mode({}, lambda _port, _path, _auth: (status, json.dumps(config)))
    return line, mode


def test_a_stopped_bot_is_never_described_as_trading() -> None:
    line, mode = bot({"state": "stopped", "dry_run": True, "strategy": "TrendEmaRsi"})
    assert line.ok
    assert "NOT trading" in mode
    assert "Practice mode" in mode


def test_a_running_bot_with_the_placeholder_says_it_never_trades() -> None:
    _, mode = bot({"state": "running", "dry_run": True, "strategy": "NoSignalStrategy"})
    assert "never opens a trade" in mode


@pytest.mark.parametrize("dry_run", [False, None, "true", 1])
def test_anything_but_practice_mode_is_a_problem(dry_run: object) -> None:
    line, mode = bot({"state": "running", "dry_run": dry_run})
    assert not line.ok
    assert mode.startswith("WARNING")


@pytest.mark.parametrize(("config", "status"), [({}, 200), ({"state": "running"}, 401), ({}, 0)])
def test_an_unreadable_bot_is_unknown(config: object, status: int) -> None:
    line, mode = bot(config, status)
    assert not line.ok
    assert "unknown" in mode


# The report ---------------------------------------------------------------------------------------


def test_backend_down_makes_the_database_unknown_not_healthy() -> None:
    lines = tool.api_lines(lambda *_: (0, ""))
    assert [line.ok for line in lines] == [False, False, False]


def test_old_tables_are_named() -> None:
    body = json.dumps({"checks": {"database": "ok", "redis": "ok", "migrations": "fail"}})
    lines = {line.name: line for line in tool.api_lines(lambda *_: (503, body))}
    assert not lines["Database"].ok
    assert "Run start again" in lines["Database"].detail
    assert lines["Redis"].ok


UP = "INFO connected streams=3\n"
DOWN = "WARNING reconnect attempt=1 reason=gaierror\n"


@pytest.mark.parametrize(
    ("state", "log", "ok", "words"),
    [
        ("running", DOWN + UP, True, "connected"),
        ("running", UP + DOWN, False, "not connected"),
        ("running", "", False, "not connected"),
        ("stopped", UP, False, "not running"),
        ("", "", False, "not running"),
    ],
)
def test_prices(state: str, log: str, ok: bool, words: str) -> None:
    line = tool.price_line(state, log)
    assert line.ok is ok
    assert words in line.detail
    assert not line.essential


GOOD = "[info] practice_tick    check=None equity_known=True\n"
UNKNOWN = "[warning] practice_tick    check=None equity_known=False\n"
NO_PRICES = "[warning] practice_prices_unavailable error_type=URLError\n"


@pytest.mark.parametrize(
    ("state", "log", "ok", "words"),
    [
        ("healthy", NO_PRICES + UNKNOWN + GOOD + GOOD, True, "every 10 seconds"),
        ("healthy", GOOD + NO_PRICES + GOOD, False, "prices cannot be read"),
        ("healthy", GOOD + UNKNOWN, False, "unknown"),
        ("healthy", "", False, "unknown"),
        ("unhealthy", GOOD, False, "logs practicefeed"),
        ("starting", "", False, "still starting"),
        ("stopped", GOOD, False, "Run start again"),
        ("", "", False, "Run start again"),
    ],
)
def test_the_practice_account(state: str, log: str, ok: bool, words: str) -> None:
    line = tool.practice_line(tool.PracticeBooks(ACCOUNT, True), state, log)
    assert line.ok is ok
    assert words in line.detail
    assert not line.essential


def test_the_practice_service_is_started_only_when_it_can_run(
    env_file: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    write_env(env_file, full_env())
    monkeypatch.setattr(tool, "fetch", lambda *_: (200, "{}"))
    monkeypatch.setattr(tool, "wait_for_dashboard", lambda: None)

    def started(rows: str) -> bool:
        fake = FakeRun(**{tool.PRACTICE_CAPITAL_SQL: (0, rows), "psql": (0, f"{ACCOUNT}\n")})
        tool.main(["start", "--no-browser"], tool.Stack(fake, {}))
        ups = [command for command in fake.commands() if " up -d" in command]
        return any(command.endswith(" practicefeed") for command in ups)

    assert started(f"{ACCOUNT}:simulated:{WALLET}\n")
    assert not started("")


def test_both_compose_ps_formats() -> None:
    rows = [
        {"Service": "api", "State": "running", "Health": "healthy"},
        {"Service": "web", "State": "running", "Health": ""},
        {"Service": "risk", "State": "exited", "Health": ""},
    ]
    expected = {"api": "healthy", "web": "running", "risk": "stopped"}
    assert tool.parse_ps("\n".join(json.dumps(r) for r in rows)) == expected
    assert tool.parse_ps(json.dumps(rows)) == expected


def test_services_that_came_back_by_themselves_are_counted() -> None:
    fake = FakeRun(ps=(0, "a1\nb2\n"), inspect=(0, "api 0\nfreqtrade 3\n"))
    counted = tool.Stack(fake, {}).restarts()
    assert counted == {"api": 0, "freqtrade": 3}
    line = tool.restart_line(counted)
    assert (line.ok, line.essential) == (False, False)
    assert "freqtrade 3. See: logs freqtrade" in line.detail
    assert tool.restart_line({"api": 0}).ok
    assert not tool.restart_line(tool.Stack(FakeRun(ps=(1, "no")), {}).restarts()).ok


@pytest.mark.parametrize(
    ("rows", "ok", "essential", "words"),
    [
        (["12:::0"], True, True, "nothing is wrong"),
        (["60:::0"], True, True, "nothing is wrong"),
        (["61:::0"], False, True, "nobody is watching the bot"),
        (["999999:0:balance_unknown:0"], False, True, "nobody is watching the bot"),
        (
            ["12:1:bot_silent,halted:0"],
            False,
            True,
            "logs freqtrade; the system halted",
        ),
        (["12:1:stop_missing:0"], False, True, "no protective stop"),
        (["12:0:balance_unknown:0"], False, False, "the balance is unknown"),
        (["12:0:prices_stale:1"], False, False, "the message outside could not be sent"),
        ([], False, True, "cannot be read"),
        (["ERROR"], False, True, "cannot be read"),
    ],
)
def test_the_alerts_line_never_takes_a_silent_watcher_for_no_alerts(
    rows: list[str], ok: bool, essential: bool, words: str
) -> None:
    line = tool.watch_line(rows)
    assert (line.ok, line.essential) == (ok, essential)
    assert words in line.detail


def test_a_nearly_full_computer_is_a_problem() -> None:
    gib = 1 << 30
    assert tool.disk_line(5 * gib).ok
    low = tool.disk_line(5 * gib - 1)
    assert (low.ok, low.essential) == (False, True)
    assert "only 4 GB free" in low.detail


def test_every_alert_the_monitor_raises_has_words() -> None:
    # 0044 (TD-69) is the newest migration that writes the list; its upgrade comes first.
    source = (ROOT / "db/migrations/versions/0044_exchange_rules.py").read_text(encoding="utf-8")
    kinds = set(re.findall(r"'([a-z_]+)'", source.split("CHECK (kind IN (")[1].split("))")[0]))
    assert len(kinds) == 9
    assert set(tool.ALERTS) == kinds == set(WORDS)


def test_every_service_restarts_is_limited_and_keeps_a_small_log() -> None:
    text = (ROOT / "infra" / "compose" / "compose.yaml").read_text(encoding="utf-8")
    services = text.split("\nservices:\n")[1].split("\nnetworks:\n")[0]
    names = re.findall(r"^  ([a-z]+):$", services, re.M)
    assert len(names) == 10
    for name in names:
        head = services.split(f"  {name}:\n", 1)[1].splitlines()[:3]
        assert head[0] == "    <<: *unattended", name
        assert head[1].startswith("    mem_limit: ") and head[2].startswith("    cpus: "), name
    assert text.count("restart:") == 1  # nobody opts out


# Safety -------------------------------------------------------------------------------------------


def test_stop_keeps_the_data_even_with_an_incomplete_settings_file(env_file: Path) -> None:
    write_env(env_file, full_env(PII_KEK=""))
    fake = FakeRun()
    assert tool.main(["stop"], tool.Stack(fake, {})) == 0
    (command, env) = fake.calls[-1]
    assert command[-1] == "stop"  # never `down`: it would drop the bot's simulated trades
    assert not {"down", "rm", "-v", "--volumes", "--rmi"} & set(command)
    assert env["PII_KEK"]  # compose can read its file; the value is never stored


def test_no_command_clears_a_halt_or_starts_the_bot(
    env_file: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    write_env(env_file, full_env())
    monkeypatch.setattr(tool, "fetch", lambda *_: (200, "{}"))
    monkeypatch.setattr(tool, "wait_for_dashboard", lambda: None)
    fake = FakeRun(ps=(0, json.dumps({"Service": "api", "State": "running"})))
    tool.main(["start", "--no-browser"], tool.Stack(fake, {}))
    everything = "\n".join(fake.commands())
    assert "up -d" in everything
    for word in ("halt_state", "UPDATE", "DELETE", "/start", "dry_run", " -v", "prune"):
        assert word not in everything


def test_failures_are_redacted_and_say_what_to_do(
    env_file: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    values = full_env()
    write_env(env_file, values)
    leaked = f"password authentication failed using {values['POSTGRES_PASSWORD']}"
    fake = FakeRun(alembic=(1, leaked))
    assert tool.main(["start", "--no-browser"], tool.Stack(fake, {})) == 1
    printed = capsys.readouterr().out
    assert MARKER not in printed
    assert "***" in printed
    assert "Put the original value back" in printed


def test_docker_not_running_and_not_installed(capsys: pytest.CaptureFixture[str]) -> None:
    assert tool.main(["status"], tool.Stack(FakeRun(info=(1, "cannot connect")), {})) == 1
    assert "Open Docker Desktop" in capsys.readouterr().out

    def missing(_command: Sequence[str], _env: Mapping[str, str]) -> object:
        raise FileNotFoundError

    assert tool.main(["status"], tool.Stack(missing, {})) == 1
    assert "Install Docker Desktop" in capsys.readouterr().out


@pytest.mark.parametrize(
    ("output", "words"),
    [
        ("Bind for 127.0.0.1:5432 failed: port is already allocated", "another program"),
        ("write /x: no space left on device", "disk is full"),
        ("network abc not found", "keeps the database"),
        ("something else", "status command"),
    ],
)
def test_advice(output: str, words: str) -> None:
    assert words in tool.advice(output).lower()


def test_the_windows_command_runs_the_tool() -> None:
    text = (ROOT / "afrikafx.cmd").read_bytes().decode("ascii")
    assert "uv run --quiet --locked --python 3.12 python scripts\\afrikafx.py %*" in text
    assert "exit /b %ERRORLEVEL%" in text


# Market data (S3-15) ------------------------------------------------------------------------------


def up_and_healthy(**answers: tuple[int, str]) -> FakeRun:
    ps = json.dumps({"Service": "db", "State": "running", "Health": "healthy"})
    return FakeRun(ps=(0, ps), **answers)


def test_market_data_is_remembered_and_stays_off_until_asked_for(env_file: Path) -> None:
    write_env(env_file, full_env())
    fake = up_and_healthy()
    assert tool.main(["market-data"], tool.Stack(fake, {})) == 0
    assert any("up -d --build candles recorder" in line for line in fake.commands())
    assert tool.parse_env(env_file.read_text())["MARKET_DATA"] == "on"
    assert tool.main(["market-data", "--off"], tool.Stack(fake, {})) == 0
    assert "stop candles recorder" in fake.commands()[-1]
    assert tool.parse_env(env_file.read_text())["MARKET_DATA"] == "off"


@pytest.mark.parametrize(("setting", "started"), [({}, False), ({"MARKET_DATA": "on"}, True)])
def test_start_brings_the_market_data_back_only_when_it_was_on(
    env_file: Path, monkeypatch: pytest.MonkeyPatch, setting: dict[str, str], started: bool
) -> None:
    write_env(env_file, full_env(**setting))
    monkeypatch.setattr(tool, "fetch", lambda *_: (200, "{}"))
    monkeypatch.setattr(tool, "wait_for_dashboard", lambda: None)
    fake = FakeRun()
    tool.main(["start", "--no-browser"], tool.Stack(fake, {}))
    assert any("candles" in line for line in fake.commands() if " up -d " in line) == started


def test_market_data_needs_a_running_system(
    env_file: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    write_env(env_file, full_env())
    assert tool.main(["market-data"], tool.Stack(FakeRun(), {})) == 1
    assert "Run the start command first" in capsys.readouterr().out
    assert "MARKET_DATA" not in env_file.read_text()


@pytest.mark.parametrize(
    ("states", "rows", "ok", "words"),
    [
        ({"candles": "healthy", "recorder": "healthy"}, ["24"], True, "candles current"),
        ({"candles": "healthy", "recorder": "healthy"}, ["23"], False, "23 of 24"),
        ({"candles": "healthy", "recorder": "healthy"}, [], False, "0 of 24"),
        ({"candles": "healthy", "recorder": "stopped"}, ["24"], False, "recorder is not"),
        ({}, ["24"], False, "candles is not"),
        ({"candles": "healthy", "recorder": "healthy"}, ["24:"], True, "candles current"),
        ({"candles": "unhealthy", "recorder": "healthy"}, ["3:12"], False, "about 12 more min"),
    ],
)
def test_the_market_data_line(
    states: dict[str, str], rows: list[str], ok: bool, words: str
) -> None:
    line = tool.market_data_line(states, rows)
    assert (line.ok, line.essential) == (ok, False)
    assert words in line.detail


@pytest.mark.parametrize("code", [0, 1])
def test_the_long_run_breaks_the_services_off_once_and_writes_a_report(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, code: int
) -> None:
    monkeypatch.setattr(tool, "MARKET_REPORTS", tmp_path / "reports")
    clock = [datetime(2026, 12, 27, 12, tzinfo=UTC)]
    log = "x WARNING reconnect 1 in 1 s\nx WARNING resync 1 for BTCUSDT\nx WARNING reconnect 2\n"
    answers = {
        "engine.marketdata.check": (code, f"| {MARKER}-postgres_password |"),
        "logs": (0, log),
    }
    fake = FakeRun(**answers)
    stack = tool.Stack(fake, {})
    stack.values = full_env()
    done: list[tuple[datetime, str]] = []

    def run(command: Sequence[str], env: Mapping[str, str]) -> object:
        done.append((clock[0], " ".join(command)))
        return fake(command, env)

    stack._run = run

    def sleep(seconds: float) -> None:
        clock[0] += timedelta(seconds=seconds)

    assert tool.market_data_test(stack, 24, sleep, lambda: clock[0]) == code
    start = datetime(2026, 12, 27, 12, tzinfo=UTC)
    when = {word: at for at, line in done for word in ("kill", "up -d", "check") if word in line}
    assert when["kill"] == start + timedelta(hours=12)
    assert when["up -d"] == when["kill"] + timedelta(minutes=10)
    assert when["check"] == start + timedelta(hours=24)
    (report,) = (tmp_path / "reports").iterdir()
    text = report.read_text(encoding="utf-8")
    assert ("**PASSED**" in text) == (code == 0)
    assert "log: 2" in text and "update: 1" in text
    assert MARKER not in text


# The owner's login --------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("exists", "reset", "code", "restarts"),
    [("0", False, 0, True), ("1", True, 0, False), ("1", True, 2, False), ("0", False, 2, False)],
)
def test_a_reset_restarts_nothing(  # noqa: PLR0913, PLR0917
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    exists: str,
    reset: bool,
    code: int,
    restarts: bool,
) -> None:
    """TD-79: the account stays the same, so a long test run is not disturbed by a new login."""
    fake = FakeRun(psql=(0, f"{exists}\n"))
    stack = tool.Stack(fake, {})
    monkeypatch.setattr(stack, "load", lambda: setattr(stack, "values", full_env()))
    asked: list[Sequence[str]] = []

    def run(command: Sequence[str], **_: object) -> object:
        asked.append(command)
        return tool.subprocess.CompletedProcess(command, code)

    monkeypatch.setattr(tool.subprocess, "run", run)
    assert tool.owner(stack, "o@example.invalid", reset) == (1 if code else 0)
    ((*_, last),) = asked
    assert (last == "--reset") is reset
    assert any(" up " in line for line in fake.commands()) is restarts
    out = capsys.readouterr().out
    assert ("Done. Sign in" in out) is (code == 0)
    assert MARKER not in out
