"""Start, check and stop AfrikaFX on this computer with one command (TD-40, #321).

On Windows, from the repository root, in PowerShell::

    .\\afrikafx.cmd start     # start everything, then open the dashboard in the browser
    .\\afrikafx.cmd status    # what is running, what is not, and what to do about it
    .\\afrikafx.cmd owner     # create your login (or replace a lost password or authenticator)
    .\\afrikafx.cmd logs api  # the last messages of one service
    .\\afrikafx.cmd backup --folder D:\\AfrikaFX-backups   # an encrypted copy of the database
    .\\afrikafx.cmd restore-check   # prove that the newest backup restores
    .\\afrikafx.cmd market-data   # also keep public market data current and record it (--off)
    .\\afrikafx.cmd practice-test   # test whole practice trades beside AfrikaFX, never in it
    .\\afrikafx.cmd stop      # stop everything and keep all data

It wraps the documented steps of docs/operations/LOCAL_STACK_RUNBOOK.md (compose, migrations, login
roles) and changes nothing about what the bot may do:

- **Practice mode only.** It starts the compose stack as it is: Freqtrade runs with ``--dry-run``
  behind ``engine/guard``. This tool never approves a strategy, sets a balance, clears a halt or
  touches a risk limit.
- **Secrets stay in** ``infra/compose/.env``. No value is ever printed; a known secret in another
  program's output is replaced by ``***``. Missing passwords that are safe to generate are added to
  that file. The three keys that protect stored data (``PROTECTED``) are generated only when no
  database exists yet, because a new key would make the existing logins unreadable.
- **Data is never deleted.** ``stop`` runs ``docker compose stop``: it keeps the database volume and
  the containers. ``restore`` fills an empty database only (S6-15).

Exit codes: 0 all essential services are healthy; 1 something needs attention (it says what);
2 wrong usage.
"""

from __future__ import annotations

import argparse
import base64
import contextlib
import http.client
import json
import os
import re
import secrets
import shutil
import subprocess  # nosec B404
import sys
import time
import webbrowser
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Final
from urllib.parse import quote
from uuid import UUID

import afrikafx_backup as backups
import afrikafx_practice as practice

ROOT: Final = Path(__file__).resolve().parents[1]
ENV_FILE: Final = ROOT / "infra" / "compose" / ".env"
COMPOSE_FILE: Final = ROOT / "infra" / "compose" / "compose.yaml"
BOT_CONFIG: Final = ROOT / "engine" / "config" / "config.dry-run.json"
DATA_VOLUME: Final = "tradeplat_db-data"
PROFILES: Final = ("web", "marketfeed", "practice", "marketdata")

DASHBOARD: Final = "http://localhost:3000"
API_HEALTH: Final = "http://localhost:8000/api/v1/health"
API_READY: Final = "http://localhost:8000/api/v1/ready"
API_DOCS: Final = "http://localhost:8000/api/docs"
FREQTRADE_UI: Final = "http://localhost:8080"

# Created after the database exists, or used by nothing stored: a new value only needs a restart.
GENERATED: Final = (
    "FREQTRADE_API_USERNAME",
    "FREQTRADE_API_PASSWORD",
    "FREQTRADE_JWT_SECRET",
    "API_DB_PASSWORD",
    "RISK_DB_PASSWORD",
    "FEED_DB_PASSWORD",
    "MARKET_DB_PASSWORD",
    "RISK_SERVICE_KEY",
)
# Losing or changing one of these makes stored data unreadable or the database unreachable.
PROTECTED: Final = ("POSTGRES_PASSWORD", "TOTP_KEK", "AUTH_HMAC_KEY", "PII_KEK")
BASE64_KEYS: Final = frozenset({"TOTP_KEK", "PII_KEK"})
REQUIRED: Final = (*PROTECTED, *GENERATED)
PLACEHOLDER: Final = "change-me"

# Local-only API settings. They need API_ENV=local, which only this tool sets.
LOCAL_API_SETTINGS: Final = {
    "API_ENV": "local",
    "WEB_ORIGINS": "http://localhost:3000,http://127.0.0.1:3000",
    "WEBAUTHN_RP_ID": "localhost",
    "WEBAUTHN_ORIGINS": "http://localhost:3000",
}
ESSENTIAL: Final = ("risk", "api", "web")
OPTIONAL: Final = ("freqtrade", "marketfeed")
PRACTICE_FEED: Final = "practicefeed"
MARKET_DATA: Final = ("candles", "recorder")  # S3-15: public market data, off until turned on
MARKET_DATA_ON: Final = "MARKET_DATA"  # remembered in the settings file: on or off
SERVICES: Final = ("db", "redis", *ESSENTIAL, *OPTIONAL, PRACTICE_FEED, *MARKET_DATA)
WAIT_SECONDS: Final = 300
BOT_WAIT_SECONDS: Final = 120
DASHBOARD_WAIT_SECONDS: Final = 60
MIN_FREE_GB: Final = 10
# S6-15: chosen by the owner, and the key of the backups. Neither is needed to start.
BACKUP_FOLDER: Final = "BACKUP_DIR"
BACKUP_KEY: Final = "BACKUP_KEY"
BACKUP_BEFORE_START: Final = timedelta(hours=20)
BACKUP_TASK: Final = "AfrikaFX backup"
BACKUP_AT: Final = "03:00"
MARKET_REPORTS: Final = ROOT / "reports" / "market-data"
PRACTICE_REPORTS: Final = ROOT / "reports" / "practice-test"
MARKET_SERIES: Final = 24  # three pairs, each with six timeframes, order books and trades
OUTAGE_SECONDS: Final = 600
RECOVERY_SECONDS: Final = 300
# How many series were complete, or recorded, in the last five minutes.
MARKET_DATA_SQL: Final = (
    "SELECT concat((SELECT count(*) FROM market_data_status WHERE exchange = 'binance'"
    " AND last_success_at > clock_timestamp() - interval '5 minutes'), ':',"
    " (SELECT ceil(extract(epoch FROM quiet_until - clock_timestamp()) / 60)"
    " FROM market_rounds WHERE quiet_until > clock_timestamp()))"
)

OWNER_ACCOUNT_SQL: Final = (
    "SELECT m.account_id FROM account_memberships m JOIN users u ON u.id = m.user_id"
    " WHERE u.platform_role = 'owner' AND m.role = 'account_owner'"
)
PRACTICE_CAPITAL_SQL: Final = (
    "SELECT concat_ws(':', account_id, label, starting_capital) FROM capital_floor_state"
)
WATCH_SECONDS: Final = 60  # the risk service looks every 10 seconds (S6-16)
DISK_LOW_GB: Final = 5
WATCH_SQL: Final = (
    "SELECT concat(coalesce((SELECT floor(extract(epoch FROM clock_timestamp() - finished_at))"
    " FROM monitor_rounds), 999999), (SELECT concat(':', max(CASE severity WHEN 'critical' THEN 1"
    " ELSE 0 END), ':', string_agg(DISTINCT kind, ',' ORDER BY kind), ':', count(*) FILTER"
    " (WHERE notified_at IS NULL AND acknowledged_at IS NULL"
    " AND seen_at - opened_at > interval '2 minutes'))"
    " FROM alerts WHERE resolved_at IS NULL))"
)
ALERTS: Final = {
    "bot_silent": "the trading bot is silent. See: logs freqtrade",
    "balance_unknown": "the balance is unknown, so no entry is possible. See: logs practicefeed",
    "stop_missing": "an open position has no protective stop. See: logs freqtrade",
    "halted": "the system halted trading. Look at the dashboard",
    "prices_stale": "prices could not be read for two minutes. See: logs practicefeed",
    "exchange_rules_changed": "Binance changed the order rules of a pair. See the dashboard",
    "backup_failed": "the last backup failed or is late. Run: backup",
    "disk_low": "Docker's disk is almost full. In Docker Desktop, remove unused images",
    "memory_low": "Docker's memory is almost full. Close other programs",
}
OWNER_EXISTS_SQL: Final = "SELECT count(*) FROM users WHERE platform_role = 'owner'"


class StackError(Exception):
    """Something the person can act on: ``what`` happened and ``fix``, both in plain words."""

    def __init__(self, what: str, fix: str) -> None:
        super().__init__(what)
        self.what = what
        self.fix = fix


@dataclass(frozen=True)
class Result:
    code: int
    out: str


@dataclass(frozen=True)
class PracticeBooks:
    """The practice account (ADR-017): ``ready`` when its price and balance service can run."""

    account: str | None
    ready: bool
    note: str = ""


Runner = Callable[[Sequence[str], Mapping[str, str]], Result]


def say(message: str = "") -> None:
    print(message, flush=True)


# The settings file --------------------------------------------------------------------------------


def parse_env(text: str) -> dict[str, str]:
    """``NAME=value`` lines; comments and blank lines are ignored. The last value wins."""
    values: dict[str, str] = {}
    for raw in text.splitlines():
        line = raw.strip().removeprefix("\ufeff")
        if not line or line.startswith("#") or "=" not in line:
            continue
        name, _, value = line.partition("=")
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
            value = value[1:-1]
        values[name.removeprefix("export ").strip()] = value
    return values


def missing_names(values: Mapping[str, str]) -> list[str]:
    return [name for name in REQUIRED if values.get(name, "") in ("", PLACEHOLDER)]


def new_value(name: str) -> str:
    if name in BASE64_KEYS:
        return base64.b64encode(secrets.token_bytes(32)).decode()
    return secrets.token_urlsafe(32)


def with_values(text: str, new: Mapping[str, str]) -> str:
    """``text`` with each name set once: an existing (empty or placeholder) line is replaced."""
    left = dict(new)
    lines = []
    for line in text.splitlines():
        name = line.partition("=")[0].strip()
        if not line.lstrip().startswith("#") and name in new:
            if name in left:
                lines.append(f"{name}={left.pop(name)}")
            continue
        lines.append(line)
    lines += [f"{name}={value}" for name, value in left.items()]
    return "\n".join(lines) + "\n"


def ensure_env(path: Path, example: Path, database_exists: bool) -> list[str]:
    """Make sure every required setting has a value; return the names that were generated.

    Refuses when a protected key is missing while a database already exists.
    """
    exists = path.exists()
    text = path.read_text(encoding="utf-8-sig") if exists else example.read_text(encoding="utf-8")
    missing = missing_names(parse_env(text))
    blocked = [name for name in missing if name in PROTECTED]
    if blocked and database_exists:
        raise StackError(
            f"infra/compose/.env has no value for {', '.join(blocked)}, but a database already"
            " exists on this computer.",
            "Put the original value back from your backup. A new key would make the stored logins"
            " unreadable, so this tool will not create one. If you have no backup, stop here and"
            " ask before doing anything else.",
        )
    if not missing:
        return []
    save_env(path, with_values(text, {name: new_value(name) for name in missing}))
    return missing


def save_env(path: Path, text: str) -> None:
    temporary = path.with_name(path.name + ".new")
    descriptor = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(descriptor, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(text)
    temporary.replace(path)


def redact(text: str, values: Mapping[str, str]) -> str:
    for name in (*REQUIRED, BACKUP_KEY):
        value = values.get(name, "")
        if len(value) >= 8 and value != PLACEHOLDER:
            text = text.replace(value, "***")
    return text


# Running other programs ---------------------------------------------------------------------------


def run(command: Sequence[str], env: Mapping[str, str]) -> Result:
    done = subprocess.run(  # nosec B603
        command,
        cwd=ROOT,
        env=dict(env),
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        encoding="utf-8",
        errors="replace",
        check=False,
    )
    return Result(done.returncode, done.stdout)


class Stack:
    """The local compose stack, driven through ``docker`` (injected in tests)."""

    def __init__(self, runner: Runner = run, environ: Mapping[str, str] | None = None) -> None:
        self._run = runner
        self._environ = dict(os.environ if environ is None else environ)
        self.values: dict[str, str] = {}

    # Environment ----------------------------------------------------------------------------------

    def load(self) -> None:
        if ENV_FILE.exists():
            self.values = parse_env(ENV_FILE.read_text(encoding="utf-8-sig"))

    def compose_env(self) -> dict[str, str]:
        """The process environment for compose: the local API settings, unless ``.env`` sets one."""
        env = dict(self._environ)
        for name in REQUIRED:  # a stray shell variable must never override the settings file
            env.pop(name, None)
        for name, value in LOCAL_API_SETTINGS.items():
            env[name] = self.values.get(name) or value
        if account := (self.values.get("FREQTRADE_DRYRUN_ACCOUNT_ID") or self.owner_account()):
            env["FREQTRADE_DRYRUN_ACCOUNT_ID"] = account
        # The bot and the practice books must serve the same account, so both get it or neither.
        env.pop("TRADEPLAT_ACCOUNT_ID", None)
        books = self.practice_books()
        if books.account and (books.ready or self.values.get("TRADEPLAT_ACCOUNT_ID")):
            env["TRADEPLAT_ACCOUNT_ID"] = books.account
        return env

    def database_env(self) -> dict[str, str]:
        url = (
            f"postgresql+psycopg://trading_owner:{quote(self.values['POSTGRES_PASSWORD'], safe='')}"
            "@127.0.0.1:5432/trading"
        )
        return {**self._environ, **self.values, "DATABASE_URL": url, "PYTHONUTF8": "1"}

    def database(self) -> backups.Database:
        """The database in use, for a backup or a restore into it while it is empty."""
        inside = ("docker", "compose", "-f", str(COMPOSE_FILE), "exec", "-T", "db")
        return backups.Database(self.database_env()["DATABASE_URL"], inside, self.compose_env())

    # Commands -------------------------------------------------------------------------------------

    def docker(self, *args: str, env: Mapping[str, str] | None = None) -> Result:
        try:
            return self._run(("docker", *args), self._environ if env is None else env)
        except FileNotFoundError:
            raise StackError(
                "Docker is not installed (the `docker` command was not found).",
                "Install Docker Desktop from https://www.docker.com/products/docker-desktop/,"
                " start it, then run this command again in a new PowerShell window.",
            ) from None

    def command(self, *args: str) -> Result:
        return self._run(args, self._environ)

    def compose(self, *args: str, env: Mapping[str, str] | None = None) -> Result:
        profiles = [part for name in PROFILES for part in ("--profile", name)]
        return self.docker("compose", "-f", str(COMPOSE_FILE), *profiles, *args, env=env)

    @property
    def environ(self) -> Mapping[str, str]:
        """This window's own environment: nothing from the settings file."""
        return self._environ

    def run_with(self, command: Sequence[str], env: Mapping[str, str]) -> Result:
        return self._run(command, env)

    def commit(self) -> str:
        try:
            done = self.command("git", "rev-parse", "--short=8", "HEAD")
            changed = self.command("git", "status", "--porcelain", "--untracked-files=no")
        except FileNotFoundError:
            return "unknown"
        if done.code != 0:
            return "unknown"
        return done.out.strip() + (", with local changes" if changed.out.strip() else "")

    def python(self, *args: str) -> Result:
        return self._run((sys.executable, *args), self.database_env())

    def query(self, sql: str) -> list[str]:
        done = self.compose(
            "exec", "-T", "db", "psql", "-U", "trading_owner", "-d", "trading", "-qtAc", sql
        )
        return done.out.split() if done.code == 0 else []

    # Facts ----------------------------------------------------------------------------------------

    def check_docker(self) -> None:
        if self.docker("info", "--format", "{{.ServerVersion}}").code != 0:
            raise StackError(
                "Docker Desktop is not running.",
                "Open Docker Desktop from the Start menu, wait until it says 'Engine running'"
                " (about a minute), then run this command again.",
            )

    def database_exists(self) -> bool:
        return self.docker("volume", "inspect", DATA_VOLUME).code == 0

    def owner_exists(self) -> bool | None:
        found = self.query(OWNER_EXISTS_SQL)
        return None if len(found) != 1 else found[0] != "0"

    def owner_account(self) -> str | None:
        """The owner's one account, which the practice bot's balance is shown for. More than one,
        or none yet: nobody's, and the dashboard says UNAVAILABLE."""
        found = self.query(OWNER_ACCOUNT_SQL)
        if len(found) != 1:
            return None
        with contextlib.suppress(ValueError):
            return str(UUID(found[0]))
        return None

    def practice_books(self) -> PracticeBooks:
        """Whether the practice account has the starting balance its books begin with. The owner
        sets it once, through the API with a security key; this tool only reads it."""
        account = self.values.get("TRADEPLAT_ACCOUNT_ID") or self.owner_account()
        rows = [row.split(":") for row in self.query(PRACTICE_CAPITAL_SQL)]
        found = {row[0]: (row[1], Decimal(row[2])) for row in rows if len(row) == 3}
        if account is None or account not in found:
            note = "not started: it needs your login and a practice starting balance first"
            return PracticeBooks(account, False, note)
        label, capital = found[account]
        if label != "simulated":
            return PracticeBooks(account, False, "not started: this is not a practice account")
        config = json.loads(BOT_CONFIG.read_text(encoding="utf-8"), parse_float=Decimal)
        wallet = Decimal(config["dry_run_wallet"])
        if capital != wallet:
            note = (
                f"not started: the starting balance is {capital:f} but the practice bot has"
                f" {wallet:f}. They must be equal"
            )
            return PracticeBooks(account, False, note)
        return PracticeBooks(account, True)

    def states(self) -> dict[str, str]:
        """Service name to ``healthy``, ``running``, ``starting``, ``unhealthy`` or ``stopped``."""
        done = self.compose("ps", "--all", "--format", "json")
        if done.code != 0:
            return {}
        return parse_ps(done.out)

    def restarts(self) -> dict[str, int]:
        """How often each service came back by itself since it was last started (S6-14)."""
        listed = self.compose("ps", "--all", "--quiet")
        ids = listed.out.split() if listed.code == 0 else []
        if not ids:
            return {}
        service = '{{index .Config.Labels "com.docker.compose.service"}}'
        done = self.docker("inspect", "--format", service + " {{.RestartCount}}", *ids)
        rows = [line.split() for line in done.out.splitlines()] if done.code == 0 else []
        return {row[0]: int(row[1]) for row in rows if len(row) == 2 and row[1].isdigit()}

    def bot_cannot_reach_binance(self) -> bool:
        """The bot gave up loading the market list. It then stays up but never answers."""
        done = self.compose("logs", "--no-log-prefix", "--tail", "40", "freqtrade")
        return "Could not load markets" in done.out

    def failed_logs(self) -> str:
        """The last messages of each essential service that did not come up."""
        states = self.states()
        failed = [s for s in ESSENTIAL if states.get(s, "stopped") not in ("healthy", "running")]
        # The dashboard waits for the backend: on its own it has nothing to say yet.
        parts = [
            f"\n{name}:\n" + self.compose("logs", "--no-log-prefix", "--tail", "6", name).out
            for name in failed
            if name != "web" or failed == ["web"]
        ]
        return "".join(parts)

    # Failures -------------------------------------------------------------------------------------

    def explain(self, step: str, output: str) -> StackError:
        text = redact(output, self.values)
        tail = "\n".join(f"    {line}" for line in text.strip().splitlines()[-12:])
        return StackError(f"{step} failed.\n{tail}", advice(text))


def parse_ps(output: str) -> dict[str, str]:
    """Compose prints one JSON object per line (current versions) or one JSON list (older ones)."""
    rows: list[dict[str, str]] = []
    for line in output.splitlines():
        with contextlib.suppress(ValueError):
            item = json.loads(line)
            rows += item if isinstance(item, list) else [item]
    states = {}
    for row in rows:
        running = row.get("State") == "running"
        states[str(row.get("Service", ""))] = (
            (row.get("Health") or "running") if running else "stopped"
        )
    return states


def advice(output: str) -> str:
    """The most likely fix for a failed step, from what the program printed."""
    text = output.lower()
    known = (
        (
            ("port is already allocated", "ports are not available", "address already in use"),
            "Another program is using one of the ports 3000, 5432, 8000 or 8080. Close it (often a"
            " separately installed PostgreSQL, or another project's server), then start again.",
        ),
        (
            ("no space left on device",),
            "The disk is full. Free some space, then start again.",
        ),
        (
            ("password authentication failed",),
            "The database was created with a different POSTGRES_PASSWORD than the one now in"
            " infra/compose/.env. Put the original value back. Do not delete the database.",
        ),
        (
            ("network", "not found"),
            "An old network is left over. Run this, which keeps the database, then start again:"
            " docker compose -f infra/compose/compose.yaml --profile web --profile marketfeed"
            " --profile practice down",
        ),
        (
            ("tls handshake timeout", "i/o timeout", "no such host", "failed to resolve"),
            "The internet connection dropped while downloading. Check it, then start again.",
        ),
    )
    all_of = {"network"}  # this entry needs both words; the others need any one
    for words, fix in known:
        hit = all(w in text for w in words) if words[0] in all_of else any(w in text for w in words)
        if hit:
            return fix
    return "Run the status command to see which service has the problem, then its logs."


# HTTP checks --------------------------------------------------------------------------------------


def fetch(port: int, path: str, auth: str | None = None) -> tuple[int, str]:
    """GET from this computer only. Status 0 means nothing answered."""
    connection = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
    try:
        connection.request("GET", path, headers={"Authorization": auth} if auth else {})
        response = connection.getresponse()
        return response.status, response.read().decode("utf-8", errors="replace")
    except (OSError, http.client.HTTPException):
        return 0, ""
    finally:
        connection.close()


Fetch = Callable[[int, str, str | None], tuple[int, str]]


@dataclass(frozen=True)
class Line:
    """One row of the status report."""

    name: str
    ok: bool
    detail: str
    essential: bool = True


def _json(body: str) -> dict[str, object]:
    with contextlib.suppress(ValueError):
        data = json.loads(body)
        if isinstance(data, dict):
            return data
    return {}


def api_lines(get: Fetch) -> list[Line]:
    status, body = get(8000, "/api/v1/ready", None)
    if status == 0:
        gone = "cannot be checked: the backend is not answering"
        return [
            Line("Backend (API)", False, "not answering. See: logs api"),
            Line("Database", False, gone),
            Line("Redis", False, gone),
        ]
    checks = _json(body).get("checks")
    checks = checks if isinstance(checks, dict) else {}
    migrated = checks.get("migrations") == "ok"
    database = checks.get("database") == "ok"
    return [
        Line("Backend (API)", True, "answering"),
        Line(
            "Database",
            database and migrated,
            "connected, tables up to date"
            if database and migrated
            else "connected, but its tables are out of date. Run start again"
            if database
            else "the backend cannot reach it. See: logs db",
        ),
        Line(
            "Redis",
            checks.get("redis") == "ok",
            "connected" if checks.get("redis") == "ok" else "not reachable. See: logs redis",
        ),
    ]


def bot_mode(values: Mapping[str, str], get: Fetch) -> tuple[Line, str]:
    """The bot's row, and one sentence on what it is doing. Never guesses: unknown is said so."""
    pair = f"{values.get('FREQTRADE_API_USERNAME', '')}:{values.get('FREQTRADE_API_PASSWORD', '')}"
    auth = "Basic " + base64.b64encode(pair.encode()).decode()
    status, body = get(8080, "/api/v1/show_config", auth)
    config = _json(body)
    if status != 200 or "state" not in config:
        return (
            Line("Trading bot (Freqtrade)", False, "not answering. See: logs freqtrade"),
            "The bot is not answering, so its state is unknown. It is not shown as trading.",
        )
    state = str(config.get("state")).lower()
    line = Line("Trading bot (Freqtrade)", True, f"answering, state: {state}")
    if config.get("dry_run") is not True:
        return (
            Line("Trading bot (Freqtrade)", False, "NOT in practice mode. Run stop now"),
            "WARNING: the bot does not report practice mode. Stop the system and ask for help.",
        )
    if state != "running":
        return line, f"Practice mode (simulated money). The bot is {state}: it is NOT trading."
    strategy = str(config.get("strategy") or "unknown")
    if strategy == "NoSignalStrategy":
        doing = "its placeholder strategy never opens a trade"
    else:
        doing = f"strategy {strategy}, simulated orders only"
    return line, f"Practice mode (simulated money). The bot is running: {doing}."


def price_line(state: str, log: str) -> Line:
    """From the price service's own log. The prices themselves are read by the dashboard only
    (TD-11: nothing else touches the price stream)."""
    name = "Live prices"
    if state in ("", "stopped"):
        return Line(name, False, "the price service is not running. See: logs marketfeed", False)
    connected, lost = log.rfind("connected streams="), log.rfind("reconnect attempt=")
    if connected > lost:
        return Line(name, True, "connected to Binance's public prices", False)
    detail = "running, but not connected yet. Binance may be blocked on this network"
    return Line(name, False, detail, False)


def practice_line(books: PracticeBooks, state: str, log: str) -> Line:
    """The practice account's price and balance service. Healthy means it recorded a round in the
    last 45 seconds; its log says whether that round knew the prices."""
    name = "Practice account"
    if not books.ready:
        return Line(name, False, books.note, False)
    if state != "healthy":
        detail = {
            "starting": "still starting. Run status again in a minute",
            "unhealthy": "running, but it cannot record the balance. See: logs practicefeed",
        }.get(state, "its service is not running. Run start again, then see: logs practicefeed")
        return Line(name, False, detail, False)
    last = [line for line in log.splitlines() if "practice_" in line][-2:]
    if any("practice_prices_unavailable" in line for line in last):
        detail = "running, but Binance's prices cannot be read, so new entries are refused"
        return Line(name, False, detail, False)
    if not last or "equity_known=True" not in last[-1]:
        detail = "running, but the balance is unknown, so new entries are refused"
        return Line(name, False, detail, False)
    return Line(name, True, "balance recorded every 10 seconds (simulated money)", False)


def collect(stack: Stack, get: Fetch = fetch) -> tuple[list[Line], str]:
    states = stack.states()
    lines = api_lines(get)
    risk = states.get("risk", "stopped")
    lines.append(
        Line(
            "Risk service",
            risk == "healthy",
            "healthy" if risk == "healthy" else f"{risk}. See: logs risk",
        )
    )
    web = get(3000, "/login", None)[0]
    lines.append(
        Line(
            "Dashboard",
            web == 200,
            "answering" if web == 200 else "not answering. See: logs web",
        )
    )
    bot, mode = bot_mode(stack.values, get)
    if not bot.ok and stack.bot_cannot_reach_binance():
        bot = Line(
            bot.name,
            False,
            "cannot load the market list from Binance. Check the internet connection, then start"
            " again. Some networks and countries block Binance",
        )
    feed = stack.compose("logs", "--no-log-prefix", "--tail", "40", "marketfeed").out
    lines += [bot, price_line(states.get("marketfeed", ""), feed)]
    practice = stack.compose("logs", "--no-log-prefix", "--tail", "10", PRACTICE_FEED).out
    lines.append(practice_line(stack.practice_books(), states.get(PRACTICE_FEED, ""), practice))
    if stack.values.get(MARKET_DATA_ON) == "on":
        lines.append(market_data_line(states, stack.query(MARKET_DATA_SQL)))
    lines.append(watch_line(stack.query(WATCH_SQL)))
    lines.append(restart_line(stack.restarts()))
    lines.append(disk_line(shutil.disk_usage(ROOT).free))
    lines.append(backup_line(stack.values))
    return lines, mode


def market_data_line(states: Mapping[str, str], rows: Sequence[str]) -> Line:
    """Never essential: nothing that trades reads this data."""
    name = "Market data"
    for service in MARKET_DATA:
        if states.get(service, "stopped") == "stopped":
            return Line(name, False, f"{service} is not running. Run market-data again", False)
    count, _, minutes = (rows[0] if len(rows) == 1 else "").partition(":")
    if minutes:
        detail = f"Binance asked for silence. Nothing is asked for about {minutes} more minutes"
        return Line(name, False, detail + "; do not restart", False)
    current = int(count) if count.isdigit() else 0
    if current < MARKET_SERIES:
        detail = (
            f"{current} of {MARKET_SERIES} series are current. Just started, or see: logs candles,"
            " logs recorder"
        )
        return Line(name, False, detail, False)
    return Line(name, True, "candles current, order books and trades recorded", False)


def watch_line(rows: Sequence[str]) -> Line:
    """The risk service watches the practice bot. Silence of the watcher is never "no alerts".
    A warning is a note, as in the other lines: with Binance blocked the stack itself is fine."""
    name = "Alerts"
    row = rows[0].split(":") if len(rows) == 1 else []
    if len(row) != 4 or not row[0].isdigit():
        return Line(name, False, "cannot be read. See: logs db")
    age, kinds = int(row[0]), [ALERTS.get(k, k) for k in row[2].split(",") if k]
    if age > WATCH_SECONDS:
        return Line(name, False, "nobody is watching the bot. See: logs risk")
    if row[3] not in {"", "0"}:
        kinds.append("the message outside could not be sent. See: logs risk")
    if kinds:
        return Line(name, False, "; ".join(kinds), essential=row[1] == "1")
    return Line(name, True, "the bot is watched, nothing is wrong")


def disk_line(free: int) -> Line:
    """This computer's own disk. The risk service sees only the disk that Docker uses."""
    room = free // (1 << 30)
    words = f"{room} GB free on this computer"
    if room < DISK_LOW_GB:
        return Line("Disk", False, f"only {words}. Make room, or the database stops")
    return Line("Disk", True, words)


def restart_line(restarts: Mapping[str, int]) -> Line:
    """A service that keeps failing must be seen, although it comes back each time."""
    failed = {name: count for name, count in sorted(restarts.items()) if count}
    if not restarts:
        return Line("Restarts", False, "cannot be counted", essential=False)
    if not failed:
        return Line("Restarts", True, "no service has failed since the last start")
    counts = ", ".join(f"{name} {count}" for name, count in failed.items())
    detail = f"failed and came back by itself: {counts}. See: logs {next(iter(failed))}"
    return Line("Restarts", False, detail, essential=False)


def backup_line(values: Mapping[str, str]) -> Line:
    """A failed, missing or late backup is a problem, once the owner has set backups up."""
    folder = values.get(BACKUP_FOLDER, "")
    if not folder:
        return Line("Backups", False, "not set up. See: backup --folder", essential=False)
    ok, detail = backups.last_result(Path(folder))
    return Line("Backups", ok, detail)


def report(lines: Sequence[Line], mode: str) -> int:
    say()
    for line in lines:
        mark = "OK     " if line.ok else "PROBLEM" if line.essential else "NOTE   "
        say(f"  {mark}  {line.name:<24} {line.detail}")
    say()
    say(f"  {mode}")
    say()
    return 0 if all(line.ok for line in lines if line.essential) else 1


def links() -> None:
    say(f"  Dashboard         {DASHBOARD}")
    say(f"  Backend health    {API_READY}")
    say(f"  API documentation {API_DOCS}")
    say(f"  Freqtrade UI      {FREQTRADE_UI}")
    say()


# Commands -----------------------------------------------------------------------------------------


def update_tables(stack: Stack) -> None:
    """The migrations and the logins, after a backup if the last one is not from today."""
    folder = stack.values.get(BACKUP_FOLDER, "")
    if folder and not backups.last_result(Path(folder), late=BACKUP_BEFORE_START)[0]:
        say("      Backing up the database first")
        try:
            backup(stack, None)
        except backups.BackupError as error:  # said here and in the check below, never fatal
            say(f"      Warning: {error.what}")
    done = stack.python("-m", "alembic", "-c", "db/alembic.ini", "upgrade", "head")
    if done.code != 0:
        raise stack.explain("Updating the database tables", done.out)
    for role in (
        "provision-api-login",
        "provision-risk-login",
        "provision-feed-login",
        "provision-market-login",
    ):
        done = stack.python("-m", "db.roles", role)
        if done.code != 0:
            raise stack.explain("Setting up the database logins", done.out)


def start(stack: Stack, build: bool, browser: bool) -> int:
    say("Starting AfrikaFX in practice mode. The first start takes several minutes.")
    say("[1/6] Checking Docker and the settings file")
    stack.check_docker()
    free = shutil.disk_usage(ROOT).free // 10**9
    if free < MIN_FREE_GB:
        say(f"      Warning: only {free} GB of disk space is free; {MIN_FREE_GB} GB is safer.")
    example = ENV_FILE.with_name(".env.example")
    made = ensure_env(ENV_FILE, example, stack.database_exists())
    if made:
        say(f"      Generated random values in infra/compose/.env for: {', '.join(made)}")
        if set(made) & set(PROTECTED):
            say("      Keep a private backup of that file. Never share it or commit it.")
    stack.load()

    say("[2/6] Starting the database and Redis")
    wait = ("--wait", "--wait-timeout", str(WAIT_SECONDS))
    done = stack.compose("up", "-d", *wait, "db", "redis", env=stack.compose_env())
    if done.code != 0:
        raise stack.explain("Starting the database", done.out)

    say("[3/6] Updating the database tables")
    update_tables(stack)

    say("[4/6] Starting the backend, the risk service and the dashboard")
    env = stack.compose_env()  # read again: the owner account may exist now
    fresh = ("--build",) if build else ("--no-build",)
    done = stack.compose("up", "-d", *fresh, *wait, *ESSENTIAL, env=env)
    if done.code != 0:
        raise stack.explain("Starting the backend and dashboard", done.out + stack.failed_logs())

    say("[5/6] Starting the practice bot and the price services")
    # These need Binance's public market data. If this network blocks it, the dashboard still
    # works and says what is unavailable, so a failure here is reported, not fatal.
    practice = (PRACTICE_FEED,) if stack.practice_books().ready else ()
    done = stack.compose("up", "-d", *fresh, *OPTIONAL, *practice, env=env)
    if done.code != 0:
        say("      One of them did not start; the check below says which.")
    if stack.values.get(MARKET_DATA_ON) == "on":
        done = stack.compose("up", "-d", *fresh, *MARKET_DATA, env=env)
        if done.code != 0:
            say("      Recording market data did not start; the check below says more.")
    if stack.states().get("freqtrade") in ("starting", "unhealthy") and (
        stack.bot_cannot_reach_binance()
    ):
        # Left over from an earlier start without internet: it does not recover by itself.
        stack.compose("restart", "freqtrade", env=env)
    wait_for_bot(stack)
    wait_for_dashboard()

    say("[6/6] Checking everything")
    code = report(*collect(stack))
    links()
    if stack.owner_exists() is False:
        say("  You have no login yet. Create it with:  .\\afrikafx.cmd owner")
        say()
    if browser:
        webbrowser.open(DASHBOARD)
    return code


def wait_for_dashboard(get: Fetch = fetch, sleep: Callable[[float], None] = time.sleep) -> None:
    """The dashboard container has no health check of its own: ask it for the sign-in page."""
    deadline = time.monotonic() + DASHBOARD_WAIT_SECONDS
    while get(3000, "/login", None)[0] != 200 and time.monotonic() < deadline:
        sleep(1)


def wait_for_bot(stack: Stack, sleep: Callable[[float], None] = time.sleep) -> None:
    """Until the bot and the practice service have left their start-up phase."""
    deadline = time.monotonic() + BOT_WAIT_SECONDS
    while time.monotonic() < deadline:
        states = stack.states()
        if "starting" not in (states.get("freqtrade"), states.get(PRACTICE_FEED)):
            return
        if stack.bot_cannot_reach_binance():
            return
        sleep(3)


def status(stack: Stack) -> int:
    stack.check_docker()
    stack.load()
    if all(state == "stopped" for state in stack.states().values()):
        say("AfrikaFX is stopped. Start it with:  .\\afrikafx.cmd start")
        return 1
    code = report(*collect(stack))
    links()
    return code


def stop(stack: Stack) -> int:
    stack.check_docker()
    stack.load()
    say("Stopping AfrikaFX. Your data is kept.")
    # Compose needs the file's variables to be readable, not to be right: an incomplete .env must
    # never prevent stopping.
    env = {**stack.compose_env(), **{n: "unused" for n in missing_names(stack.values)}}
    done = stack.compose("stop", env=env)
    if done.code != 0:
        raise stack.explain("Stopping", done.out)
    say("Stopped. Start again with:  .\\afrikafx.cmd start")
    return 0


def owner(stack: Stack, email: str | None, reset: bool) -> int:
    """Create or reset the owner's login. The person types the password; this tool never sees it."""
    stack.check_docker()
    stack.load()
    exists = stack.owner_exists()
    if exists is None:
        raise StackError("The database is not running yet.", "Run the start command first.")
    if exists and not reset:
        say("Your login already exists. Sign in at " + DASHBOARD)
        say("Lost the password or the authenticator? Run:  .\\afrikafx.cmd owner --reset")
        return 0
    say("You will type a password of at least 12 characters, twice. Nothing appears as you type.")
    say("Then a key is shown once. In your authenticator app choose 'Enter a setup key' and")
    say("'Time based', give it any name, and type the key. Then type the code the app shows.")
    say("Nothing is changed before that code is right.")
    say("Do not send the key to anyone, and do not take a screenshot of it.")
    say()
    address = email or input("Your email address: ").strip()
    command = [sys.executable, "-m", "tradeapi.bootstrap_owner", "--email", address]
    # Inherits this window, so the password and the authenticator secret go to the person only.
    done = subprocess.run(  # nosec B603
        command + (["--reset"] if reset else []), cwd=ROOT, env=stack.database_env(), check=False
    )
    if done.returncode != 0:
        return 1
    if exists:  # the account is the same: nothing needs to restart
        say()
        say(f"Done. Sign in at {DASHBOARD}")
        return 0
    # The dashboard shows the practice bot's balance for the owner's account: bind it now.
    bound = stack.compose(
        "up", "-d", "--no-build", "--no-deps", "--wait", "api", env=stack.compose_env()
    )
    if bound.code != 0:
        say("The login is ready, but the backend did not restart. Run the start command again.")
        return 1
    say()
    say(f"Done. Sign in at {DASHBOARD}")
    return 0


def backup(stack: Stack, folder: str | None) -> int:
    """One encrypted copy of the database in the owner's folder (S6-15)."""
    chosen = backups.folder_of(folder or stack.values.get(BACKUP_FOLDER, ""))
    new = {} if folder is None else {BACKUP_FOLDER: str(chosen)}
    if not stack.values.get(BACKUP_KEY):
        if backups.backups(chosen):
            raise backups.BackupError(
                "infra/compose/.env has no BACKUP_KEY, but that folder already holds backups.",
                "Put the original key back, or choose an empty folder. A new key could not open"
                " the backups that are there.",
            )
        new[BACKUP_KEY] = base64.b64encode(secrets.token_bytes(32)).decode()
        say("Created the key of your backups in infra/compose/.env.")
        say("Without that file no backup can be opened. Keep a copy of it, on paper or in a")
        say("password manager, and never in the same folder as the backups.")
    if new:
        save_env(ENV_FILE, with_values(ENV_FILE.read_text(encoding="utf-8-sig"), new))
        stack.load()
    path = backups.take(stack.database(), chosen, backups.key_of(stack.values[BACKUP_KEY]))
    say(f"      Backup made and read back: {path}")
    return 0


def backup_command(stack: Stack, folder: str | None, nightly: bool) -> int:
    if nightly:
        return nightly_backup(stack)
    stack.check_docker()
    stack.load()
    if not stack.values:
        raise StackError("There is no settings file yet.", "Run the start command first.")
    return backup(stack, folder)


def nightly_backup(stack: Stack, windows: bool = os.name == "nt") -> int:
    """Let Windows run ``backup`` every night, or at the next chance if the computer was off."""
    stack.load()
    backups.folder_of(stack.values.get(BACKUP_FOLDER, ""))
    if not windows:
        say("Add this line to your crontab:")
        say(f"0 3 * * * cd {ROOT} && python scripts/afrikafx.py backup")
        return 1
    quoted = {
        name: "'" + str(value).replace("'", "''") + "'"
        for name, value in (("tool", ROOT / "afrikafx.cmd"), ("root", ROOT), ("task", BACKUP_TASK))
    }
    command = (
        "$ErrorActionPreference = 'Stop';"
        f" $action = New-ScheduledTaskAction -Execute {quoted['tool']} -Argument 'backup'"
        f" -WorkingDirectory {quoted['root']};"
        f" $daily = New-ScheduledTaskTrigger -Daily -At '{BACKUP_AT}';"
        " $settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -AllowStartIfOnBatteries"
        " -DontStopIfGoingOnBatteries;"
        f" Register-ScheduledTask -TaskName {quoted['task']} -Action $action -Trigger $daily"
        " -Settings $settings -Force | Out-Null"
    )
    done = stack.command("powershell", "-NoProfile", "-NonInteractive", "-Command", command)
    if done.code != 0:
        raise stack.explain("Setting up the nightly backup", done.out)
    say(f"Done. Windows makes a backup every night at {BACKUP_AT}, or as soon as it can if the")
    say("computer was off. AfrikaFX must be started for it. The status command shows the last one.")
    say(f"To stop it, delete '{BACKUP_TASK}' in the Windows Task Scheduler.")
    return 0


def database_image() -> str:
    """The database's own pinned image, from the compose file."""
    found = re.search(
        r"^    image: (timescale/\S+@sha256:[0-9a-f]{64})$", COMPOSE_FILE.read_text(), re.M
    )
    if found is None:
        raise StackError(
            "The database image is not in compose.yaml.", "Restore that file from Git."
        )
    return found[1]


def restore_check(stack: Stack, file: str | None) -> int:
    """Prove that a backup restores, in a temporary database; the one in use is only read."""
    stack.check_docker()
    stack.load()
    folder = backups.folder_of(stack.values.get(BACKUP_FOLDER, ""))
    key = backups.key_of(stack.values.get(BACKUP_KEY, ""))
    chosen = Path(file) if file else None
    result = backups.check_restore(folder, key, database_image(), stack.database(), say, chosen)
    say()
    for line in result.lines:
        say(f"  {line}")
    return 0


def restore(stack: Stack, file: str) -> int:
    """Fill this computer's empty database from a backup. A database in use is never replaced."""
    stack.check_docker()
    stack.load()
    key = backups.key_of(stack.values.get(BACKUP_KEY, ""))
    path = Path(file).expanduser()
    if not path.is_file():
        raise StackError(f"There is no file {path}.", "Give the full path of a .backup file.")
    wait = ("--wait", "--wait-timeout", str(WAIT_SECONDS))
    done = stack.compose("up", "-d", *wait, "db", env=stack.compose_env())
    if done.code != 0:
        raise stack.explain("Starting the database", done.out)
    later = backups.later_erasures(path.parent, path, key, None)
    for line in backups.restore(stack.database(), path, key, say, later, for_use=True).lines:
        say(f"  {line}")
    say("Restored. Anyone erased after the newest backup in that folder must be erased again by")
    say("hand. So must a password change, a revoked security key or a disabled user from after")
    say("this backup: read BACKUP_AND_RECOVERY.md in docs/operations before you clear a halt.")
    say("Now start AfrikaFX with:  .\\afrikafx.cmd start")
    return 0


def market_data(stack: Stack, off: bool, test_hours: int | None) -> int:
    """Turn the two market-data services on or off (S3-15), or prove them with a long run."""
    stack.check_docker()
    stack.load()
    if missing_names(stack.values) or stack.states().get("db") != "healthy":
        raise StackError("AfrikaFX is not running.", "Run the start command first.")
    text = ENV_FILE.read_text(encoding="utf-8-sig")
    save_env(ENV_FILE, with_values(text, {MARKET_DATA_ON: "off" if off else "on"}))
    if off:
        done = stack.compose("stop", *MARKET_DATA, env=stack.compose_env())
        if done.code != 0:
            raise stack.explain("Stopping the market data", done.out)
        say("Market data is off. Everything recorded so far is kept.")
        return 0
    say("Turning on public market data: candles, order books and trades. No exchange key is used.")
    say("Order books and trades fill the disk slowly, and nothing is deleted. The status command")
    say("shows the free space. To turn it off:  .\\afrikafx.cmd market-data --off")
    turn_market_data_on(stack, "--build")
    if test_hours is not None:
        return market_data_test(stack, test_hours)
    say("On. In a few minutes the status command shows whether every series is current.")
    return 0


def turn_market_data_on(stack: Stack, build: str) -> None:
    done = stack.compose("up", "-d", build, *MARKET_DATA, env=stack.compose_env())
    if done.code != 0:
        raise stack.explain("Starting the market data", done.out)


def market_data_test(
    stack: Stack,
    hours: int,
    sleep: Callable[[float], None] = time.sleep,
    now: Callable[[], datetime] = lambda: datetime.now(UTC),
) -> int:
    """Run for ``hours``, break the services off half way, and write what the database holds."""

    def wait_until(moment: datetime) -> None:
        # In short steps by the clock: a computer that slept is then not waited for again.
        while (left := (moment - now()).total_seconds()) > 0:
            sleep(min(left, 60))

    started = now()
    end, middle = started + timedelta(hours=hours), started + timedelta(hours=hours) / 2
    say()
    say(f"The test runs until {end.astimezone():%A %H:%M}. Keep this window open and the computer")
    say("awake (Settings, System, Power: never sleep). The report is written at the end.")
    wait_until(middle)
    say("Half way: breaking both services off for ten minutes, on purpose.")
    broken = now()
    done = stack.compose("kill", *MARKET_DATA, env=stack.compose_env())
    if done.code != 0:
        raise stack.explain("Breaking the services off", done.out)
    sleep(OUTAGE_SECONDS)
    turn_market_data_on(stack, "--no-build")
    back = now()
    say("Both are on again.")
    wait_until(max(end, back + timedelta(seconds=RECOVERY_SECONDS)))
    checked = stack.python("-m", "engine.marketdata.check", "--since", started.isoformat())
    # Only the recorder reconnects; the candle service asks again every minute.
    log = stack.compose("logs", "--no-log-prefix", "--since", started.isoformat(), "recorder").out
    passed = checked.code == 0
    lines = [
        f"# Market data test, {hours} hours (S3-15, #324)",
        "",
        f"Result: **{'PASSED' if passed else 'NOT PASSED'}**",
        "",
        f"- Started {started:%Y-%m-%d %H:%M:%S} UTC, ended {now():%Y-%m-%d %H:%M:%S} UTC",
        f"- Both services broken off at {broken:%H:%M:%S} UTC and on again at {back:%H:%M:%S} UTC",
        f"- Reconnects in the recorder's log: {log.count(' WARNING reconnect ')}",
        f"- Order books built again after a skipped update: {log.count(' WARNING resync ')}",
        "",
        redact(checked.out, stack.values).strip(),
        "",
    ]
    MARKET_REPORTS.mkdir(parents=True, exist_ok=True)
    path = MARKET_REPORTS / f"market-data-{started:%Y-%m-%d-%H%M}.md"
    path.write_text("\n".join(lines), encoding="utf-8")
    say()
    say(f"{'PASSED' if passed else 'NOT PASSED'}. The report is in {path}")
    say("It holds only public market data counts. Send it to Claude.")
    say("Recording goes on. To turn it off:  .\\afrikafx.cmd market-data --off")
    return 0 if passed else 1


@practice.one_ctrl_c()
def practice_test(stack: Stack, parts: Sequence[str], clean: bool = False) -> int:
    """Test whole practice trades in containers of their own (S7-09 Part C). AfrikaFX may be running
    or not: its settings, database and containers are not used."""
    stack.check_docker()
    docker = (stack.run_with, stack.environ)
    test = practice.PracticeTest(docker, ROOT, database_image(), say)
    if clean:
        left = test.remove()
        test.remove_image()
        say(f"Still there: {', '.join(left)}" if left else "Nothing of the practice test is left.")
        return 1 if left else 0
    free = shutil.disk_usage(ROOT).free // 10**9
    if free < MIN_FREE_GB:
        raise StackError(
            f"Only {free} GB of disk space is free. The test needs {MIN_FREE_GB} GB.",
            "Free some space, for example unused images in Docker Desktop, then run it again.",
        )
    started = datetime.now(UTC)
    results: list[practice.Part] = []
    problem: practice.PracticeError | None = None
    try:
        test.prepare()
        for number, name in enumerate(parts, start=1):
            practice.wait_for_a_new_day(say)
            say()
            say(f"[{number}/{len(parts)}] {practice.PARTS[name][1]}. About eight minutes.")
            try:
                results.append(test.run_part(name))
            except practice.PracticeError as stopped:
                problem = stopped
                break
    finally:
        test.remove_image()
    version = stack.docker("version", "--format", "{{.Server.Version}}").out.strip()
    passed = problem is None and all(part.passed for part in results)
    why = problem.what.splitlines()[0] if problem else ""  # below it: Docker's own words
    path = PRACTICE_REPORTS / f"practice-test-{started:%Y-%m-%d-%H%M}.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    text = practice.summary(results, started, stack.commit(), version, why)
    path.write_text(text, encoding="utf-8")
    say()
    say(f"{'PASSED' if passed else 'NOT PASSED'}. The result is in {path}")
    if not passed:
        messages = path.with_suffix(".log")
        messages.write_text("\n".join(test.log), encoding="utf-8")
        say(f"The messages of the programs are in {messages}")
    if problem is not None:
        raise problem
    say("Everything the test started is removed. Send the result file to Claude.")
    return 0 if passed else 1


def logs(stack: Stack, service: str) -> int:
    stack.check_docker()
    stack.load()
    done = stack.compose("logs", "--no-color", "--tail", "80", service)
    say(redact(done.out, stack.values))
    return 0 if done.code == 0 else 1


def parser() -> argparse.ArgumentParser:
    top = argparse.ArgumentParser(
        prog="afrikafx", description="Run AfrikaFX on this computer, in practice mode only."
    )
    commands = top.add_subparsers(dest="command", required=True)
    begin = commands.add_parser("start", help="start everything and open the dashboard")
    begin.add_argument("--no-build", action="store_true", help="reuse the images already built")
    begin.add_argument("--no-browser", action="store_true", help="do not open the browser")
    commands.add_parser("status", help="show what is running")
    commands.add_parser("stop", help="stop everything; data is kept")
    login = commands.add_parser("owner", help="create your login, or reset it")
    login.add_argument("--email", help="your email address (asked for if left out)")
    login.add_argument("--reset", action="store_true", help="new password and authenticator entry")
    copy = commands.add_parser("backup", help="make an encrypted copy of the database")
    copy.add_argument("--folder", help="where backups go, outside this folder (remembered)")
    copy.add_argument("--nightly", action="store_true", help="let Windows do it every night")
    drill = commands.add_parser("restore-check", help="prove that a backup can be restored")
    drill.add_argument("--file", help="a .backup file (the newest one if left out)")
    back = commands.add_parser("restore", help="fill an empty database from a backup")
    back.add_argument("--file", required=True, help="the .backup file")
    market = commands.add_parser("market-data", help="keep public market data current")
    choice = market.add_mutually_exclusive_group()
    choice.add_argument("--off", action="store_true", help="stop recording; the data is kept")
    choice.add_argument(
        "--test-hours", type=int, choices=range(1, 73), metavar="HOURS", help="prove it (24)"
    )
    trial = commands.add_parser("practice-test", help="test whole practice trades, simulated")
    which = trial.add_mutually_exclusive_group()
    which.add_argument("--all", action="store_true", help="also failures and refusals (longer)")
    which.add_argument("--only", nargs="+", choices=tuple(practice.PARTS), help="these parts only")
    which.add_argument("--clean", action="store_true", help="remove what a cut-off test left")
    show = commands.add_parser("logs", help="the last messages of one service")
    show.add_argument("service", choices=SERVICES)
    return top


def main(argv: Sequence[str] | None = None, stack: Stack | None = None) -> int:
    args = parser().parse_args(argv)
    stack = stack or Stack()
    commands: dict[str, Callable[[], int]] = {
        "start": lambda: start(stack, build=not args.no_build, browser=not args.no_browser),
        "status": lambda: status(stack),
        "stop": lambda: stop(stack),
        "owner": lambda: owner(stack, args.email, args.reset),
        "backup": lambda: backup_command(stack, args.folder, args.nightly),
        "restore-check": lambda: restore_check(stack, args.file),
        "restore": lambda: restore(stack, args.file),
        "market-data": lambda: market_data(stack, args.off, args.test_hours),
        "practice-test": lambda: practice_test(
            stack, args.only or (tuple(practice.PARTS) if args.all else ("run",)), args.clean
        ),
        "logs": lambda: logs(stack, args.service),
    }
    try:
        return commands[args.command]()
    except (StackError, backups.BackupError, practice.PracticeError) as error:
        say()
        say(f"PROBLEM: {error.what}")
        say(f"WHAT TO DO: {error.fix}")
        return 1
    except KeyboardInterrupt:
        say("\nCancelled.")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
