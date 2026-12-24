"""Start, check and stop AfrikaFX on this computer with one command (TD-40, #321).

On Windows, from the repository root, in PowerShell::

    .\\afrikafx.cmd start     # start everything, then open the dashboard in the browser
    .\\afrikafx.cmd status    # what is running, what is not, and what to do about it
    .\\afrikafx.cmd owner     # create your login (or replace a lost password or authenticator)
    .\\afrikafx.cmd logs api  # the last messages of one service
    .\\afrikafx.cmd stop      # stop everything and keep all data

It wraps the documented steps of docs/operations/LOCAL_STACK_RUNBOOK.md (compose, migrations, login
roles) and changes nothing about what the bot may do:

- **Practice mode only.** It starts the compose stack as it is: Freqtrade runs with ``--dry-run``
  behind ``engine/guard``. This tool never starts trading, clears a halt or touches a risk limit.
- **Secrets stay in** ``infra/compose/.env``. No value is ever printed; a known secret in another
  program's output is replaced by ``***``. Missing passwords that are safe to generate are added to
  that file. The three keys that protect stored data (``PROTECTED``) are generated only when no
  database exists yet, because a new key would make the existing logins unreadable.
- **Data is never deleted.** ``stop`` runs ``docker compose stop``: it keeps the database volume and
  the containers. The practice bot keeps its simulated trades inside its container, so ``down``
  would lose them.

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
import secrets
import shutil
import subprocess  # nosec B404
import sys
import time
import webbrowser
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Final
from urllib.parse import quote
from uuid import UUID

ROOT: Final = Path(__file__).resolve().parents[1]
ENV_FILE: Final = ROOT / "infra" / "compose" / ".env"
COMPOSE_FILE: Final = ROOT / "infra" / "compose" / "compose.yaml"
DATA_VOLUME: Final = "tradeplat_db-data"
PROFILES: Final = ("web", "marketfeed")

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
SERVICES: Final = ("db", "redis", *ESSENTIAL, *OPTIONAL)
WAIT_SECONDS: Final = 300
BOT_WAIT_SECONDS: Final = 120
DASHBOARD_WAIT_SECONDS: Final = 60
MIN_FREE_GB: Final = 10
STALE_PRICE_SECONDS: Final = 60

OWNER_ACCOUNT_SQL: Final = (
    "SELECT m.account_id FROM account_memberships m JOIN users u ON u.id = m.user_id"
    " WHERE u.platform_role = 'owner' AND m.role = 'account_owner'"
)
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
    updated = with_values(text, {name: new_value(name) for name in missing})
    temporary = path.with_name(path.name + ".new")
    descriptor = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(descriptor, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(updated)
    temporary.replace(path)
    return missing


def redact(text: str, values: Mapping[str, str]) -> str:
    for name in REQUIRED:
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
        return env

    def database_env(self) -> dict[str, str]:
        url = (
            f"postgresql+psycopg://trading_owner:{quote(self.values['POSTGRES_PASSWORD'], safe='')}"
            "@127.0.0.1:5432/trading"
        )
        return {**self._environ, **self.values, "DATABASE_URL": url, "PYTHONUTF8": "1"}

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

    def compose(self, *args: str, env: Mapping[str, str] | None = None) -> Result:
        profiles = [part for name in PROFILES for part in ("--profile", name)]
        return self.docker("compose", "-f", str(COMPOSE_FILE), *profiles, *args, env=env)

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

    def states(self) -> dict[str, str]:
        """Service name to ``healthy``, ``running``, ``starting``, ``unhealthy`` or ``stopped``."""
        done = self.compose("ps", "--all", "--format", "json")
        if done.code != 0:
            return {}
        return parse_ps(done.out)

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
            " docker compose -f infra/compose/compose.yaml --profile web --profile marketfeed down",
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


def price_line(state: str, latest: str, now: datetime) -> Line:
    name = "Live prices"
    if state == "stopped" or not state:
        return Line(name, False, "the price service is not running. See: logs marketfeed", False)
    received = _json(latest).get("received_ts")
    if not isinstance(received, str):
        return Line(
            name,
            False,
            "running, but no price has arrived yet. Binance may be blocked on this network",
            False,
        )
    try:
        age = int((now - datetime.fromisoformat(received)).total_seconds())
    except (TypeError, ValueError):
        return Line(name, False, "the last price has no readable time", False)
    fresh = age <= STALE_PRICE_SECONDS
    return Line(
        name, fresh, f"last price {max(age, 0)} s ago" + ("" if fresh else ": out of date"), False
    )


def collect(
    stack: Stack, get: Fetch = fetch, now: datetime | None = None
) -> tuple[list[Line], str]:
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
    latest = stack.compose("exec", "-T", "redis", "redis-cli", "GET", "prices:last:BTCUSDT").out
    lines += [bot, price_line(states.get("marketfeed", ""), latest, now or datetime.now(UTC))]
    return lines, mode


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
    done = stack.python("-m", "alembic", "-c", "db/alembic.ini", "upgrade", "head")
    if done.code != 0:
        raise stack.explain("Updating the database tables", done.out)
    for role in ("provision-api-login", "provision-risk-login"):
        done = stack.python("-m", "db.roles", role)
        if done.code != 0:
            raise stack.explain("Setting up the database logins", done.out)

    say("[4/6] Starting the backend, the risk service and the dashboard")
    env = stack.compose_env()  # read again: the owner account may exist now
    fresh = ("--build",) if build else ("--no-build",)
    done = stack.compose("up", "-d", *fresh, *wait, *ESSENTIAL, env=env)
    if done.code != 0:
        raise stack.explain("Starting the backend and dashboard", done.out + stack.failed_logs())

    say("[5/6] Starting the practice bot and the price service")
    # These two need Binance's public market data. If this network blocks it, the dashboard still
    # works and says what is unavailable, so a failure here is reported, not fatal.
    done = stack.compose("up", "-d", *fresh, *OPTIONAL, env=env)
    if done.code != 0:
        say("      One of them did not start; the check below says which.")
    if stack.states().get("freqtrade") in ("starting", "unhealthy") and (
        stack.bot_cannot_reach_binance()
    ):
        # Left over from an earlier start without internet: it does not recover by itself.
        # `restart` keeps the container, and with it the simulated trades.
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
    deadline = time.monotonic() + BOT_WAIT_SECONDS
    while time.monotonic() < deadline:
        if stack.states().get("freqtrade", "stopped") != "starting":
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
    say("Then a line starting with otpauth:// is shown once. In your authenticator app choose")
    say("'Enter a setup key' and type the letters between 'secret=' and the next '&'.")
    say("Do not send that line to anyone, and do not take a screenshot of it.")
    say()
    address = email or input("Your email address: ").strip()
    command = [sys.executable, "-m", "tradeapi.bootstrap_owner", "--email", address]
    # Inherits this window, so the password and the authenticator secret go to the person only.
    done = subprocess.run(  # nosec B603
        command + (["--reset"] if reset else []), cwd=ROOT, env=stack.database_env(), check=False
    )
    if done.returncode != 0:
        return 1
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
        "logs": lambda: logs(stack, args.service),
    }
    try:
        return commands[args.command]()
    except StackError as error:
        say()
        say(f"PROBLEM: {error.what}")
        say(f"WHAT TO DO: {error.fix}")
        return 1
    except KeyboardInterrupt:
        say("\nCancelled.")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
