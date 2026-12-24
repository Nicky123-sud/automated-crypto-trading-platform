"""TD-40 (#321): the owner's start/stop tool, against a fake ``docker`` (no container, no network).

The real run is the CI ``local-start`` job (``.github/scripts/local_start_check.py``).
"""

from __future__ import annotations

import base64
import importlib.util
import json
import stat
import sys
from collections.abc import Mapping, Sequence
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest

ROOT = Path(__file__).resolve().parents[2]
ACCOUNT = "7f3c2b1a-0000-4000-8000-000000000001"


def _load() -> ModuleType:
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


NOW = datetime(2026, 12, 24, 12, 0, tzinfo=UTC)


@pytest.mark.parametrize(
    ("state", "age", "ok", "words"),
    [
        ("running", 3, True, "3 s ago"),
        ("running", 600, False, "out of date"),
        ("running", None, False, "no price has arrived"),
        ("stopped", 3, False, "not running"),
    ],
)
def test_prices(state: str, age: int | None, ok: bool, words: str) -> None:
    received = None if age is None else (NOW - timedelta(seconds=age)).isoformat()
    line = tool.price_line(state, json.dumps({"received_ts": received}), NOW)
    assert line.ok is ok
    assert words in line.detail
    assert not line.essential


def test_both_compose_ps_formats() -> None:
    rows = [
        {"Service": "api", "State": "running", "Health": "healthy"},
        {"Service": "web", "State": "running", "Health": ""},
        {"Service": "risk", "State": "exited", "Health": ""},
    ]
    expected = {"api": "healthy", "web": "running", "risk": "stopped"}
    assert tool.parse_ps("\n".join(json.dumps(r) for r in rows)) == expected
    assert tool.parse_ps(json.dumps(rows)) == expected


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
