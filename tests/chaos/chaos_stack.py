"""S7-02 Part A (#94): the throwaway local stack of the chaos scenarios, and what stops them (A69).

A scenario runs on its own compose project (``afrikafx-chaos``) with its own volumes, network, ports
and image names, and removes all of it afterwards. The stack the owner uses (``tradeplat``) and
``infra/compose/.env`` are never touched or read: every key is made up here and kept in memory.

Before anything is started, :func:`refuse_unsafe` stops the run if

- it is in CI or in a cloud session, or nobody sits at the keyboard,
- a variable that looks like an exchange key is set (its name is printed, never its value),
- Docker, or a database, Redis or service address in the environment, is not on this computer,
- the bot's configuration does not say ``dry_run: true``,
- the stack Compose would start shares a volume, port, image or network with the owner's stack,
  listens beyond this computer, or holds a key or an alert channel.

Then the person types ``yes``. There is no option that skips any of this. ``dry_run`` is read again
from the running bot before and after the scenario.
"""

from __future__ import annotations

import base64
import contextlib
import http.client
import json
import os
import re
import secrets
import sys
import tempfile
import time
from collections.abc import Callable, Iterator, Mapping
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any, Final, Protocol, TextIO
from urllib.parse import urlsplit

ROOT: Final = Path(__file__).resolve().parents[2]
for _folder in (ROOT, ROOT / "scripts", ROOT / ".github" / "scripts"):
    sys.path.insert(0, str(_folder))

import afrikafx as tool  # noqa: E402 - after the path above
import pyotp  # noqa: E402
import stack_auth_smoke as smoke  # noqa: E402
from engine.strategy.risk_client import EntryRequest  # noqa: E402
from engine.strategy.risk_http import HttpRiskClient  # noqa: E402

PROJECT: Final = "afrikafx-chaos"
OWNERS_PROJECT: Final = "tradeplat"
SUBNET: Final = "10.231.94.0/24"
HOST: Final = "127.0.0.1"
DB_PORT, API_PORT, BOT_PORT, RISK_PORT = 15432, 18000, 18080, 18100
PORTS: Final = {
    "db": (DB_PORT, 5432),
    "api": (API_PORT, 8000),
    "freqtrade": (BOT_PORT, 8080),
    "risk": (RISK_PORT, 8100),
}
BUILT: Final = ("api", "risk", "marketfeed", "practicefeed")
CAPITAL: Final = 1000  # simulated; the bot's own practice wallet

LOCAL_HOSTS: Final = frozenset({"localhost", "127.0.0.1", "::1"})
ADDRESSES: Final = (
    "DATABASE_URL",
    "REDIS_URL",
    "FREQTRADE_API_URL",
    "TRADEPLAT_RISK_URL",
    "RISK_HEALTH_URL",
)
EXCHANGE_KEY: Final = re.compile(
    r"FREQTRADE__EXCHANGE__"
    r"|(BINANCE|EXCHANGE|TESTNET|BYBIT|KRAKEN|COINBASE|OKX).*(KEY|SECRET|TOKEN|PASS)",
    re.IGNORECASE,
)
NOT_THE_OWNERS_COMPUTER: Final = ("CI", "GITHUB_ACTIONS", "CLAUDE_CODE_REMOTE", "CODESPACES")


class RefusedError(Exception):
    """A safeguard stopped the run. Nothing was started."""


class NotRunError(Exception):
    """The scenario could not be prepared, so it says nothing about the system."""


class FailedError(Exception):
    """The system did not do what the scenario expects."""


# The safeguards ---------------------------------------------------------------------------------


def refuse_place(environ: Mapping[str, str]) -> None:
    for name in NOT_THE_OWNERS_COMPUTER:
        if environ.get(name, "").lower() not in ("", "0", "false"):
            raise RefusedError(
                f"{name} is set: this only runs on the owner's own computer, never in CI"
            )


def refuse_keys(environ: Mapping[str, str]) -> None:
    found = sorted(name for name, value in environ.items() if value and EXCHANGE_KEY.search(name))
    if found:
        raise RefusedError(f"exchange key variables are set: {', '.join(found)}. Remove them first")


def refuse_addresses(environ: Mapping[str, str], docker_endpoint: str) -> None:
    for endpoint in (environ.get("DOCKER_HOST", ""), docker_endpoint):
        if endpoint and urlsplit(endpoint).scheme not in ("unix", "npipe"):
            raise RefusedError("Docker is not the one on this computer")
    if not docker_endpoint:
        raise RefusedError("Docker does not say where it runs. Start Docker Desktop first")
    for name in ADDRESSES:
        value = environ.get(name, "")
        if value and urlsplit(value).hostname not in LOCAL_HOSTS:
            raise RefusedError(f"{name} does not point to this computer")


def refuse_bot_config(path: Path) -> None:
    config = json.loads(path.read_text(encoding="utf-8"))
    if config.get("dry_run") is not True:
        raise RefusedError(f"{path.name} does not say dry_run: true")


def refuse_shared(config: Mapping[str, Any]) -> None:
    """``config`` is what Compose would start (``docker compose config``). It holds the made-up
    keys, so no value of it is ever printed."""
    problems: list[str] = []
    if config.get("name") != PROJECT:
        problems.append("the project is not the throwaway one")
    for kind in ("volumes", "networks"):
        for item in config.get(kind, {}).values():
            if item.get("external") or not str(item.get("name", "")).startswith(f"{PROJECT}_"):
                problems.append(f"one of the {kind} is not the project's own")
    for name, service in config.get("services", {}).items():
        problems += [f"{name}: {what}" for what in _service_problems(name, service)]
    if problems:
        raise RefusedError("; ".join(sorted(set(problems))))


def _service_problems(name: str, service: Mapping[str, Any]) -> Iterator[str]:
    if service.get("container_name"):
        yield "a fixed container name"
    if "build" in service and not str(service.get("image", "")).startswith(f"{PROJECT}-"):
        yield "an image name of the owner's stack"
    for port in service.get("ports", ()):
        if port.get("host_ip") != HOST:
            yield "a port open beyond this computer"
        if (int(port["published"]), int(port["target"])) != PORTS.get(name):
            yield "a port of the owner's stack"
    for mount in service.get("volumes", ()):
        if mount.get("type") == "bind" and not mount.get("read_only"):
            yield "a folder of this computer it can write to"
    for variable, value in (service.get("environment") or {}).items():
        if value and EXCHANGE_KEY.search(variable):
            yield "an exchange key"
        if value and variable.startswith("ALERT_TELEGRAM"):
            yield "an alert channel"
        if variable.upper().startswith("FREQTRADE__DRY_RUN"):
            yield "a variable that replaces dry_run"


def ask_yes(scenario: str, stdin: TextIO | None = None) -> None:
    """Only a person who types the whole word goes on."""
    source = sys.stdin if stdin is None else stdin
    if not source.isatty():
        raise RefusedError("nobody is at the keyboard: run it yourself in a terminal")
    print(f"{scenario}\nThis uses its own throwaway stack ({PROJECT}) and simulated money only.")
    print('Type "yes" to start: ', end="", flush=True)
    if source.readline().strip() != "yes":
        raise RefusedError('the answer was not "yes"')


# The throwaway stack ----------------------------------------------------------------------------


def override() -> str:
    """The Compose file on top of ``infra/compose/compose.yaml``; it holds no secret."""
    lines = ["services:"]
    for service in dict.fromkeys((*PORTS, *BUILT, "web")):
        lines.append(f"  {service}:")
        if service in BUILT:
            lines.append(f"    image: {PROJECT}-{service}:local")
        if service in PORTS:
            published, target = PORTS[service]
            lines += ["    ports: !override", f'      - "{HOST}:{published}:{target}"']
        if service == "web":  # not part of any scenario: the profile below is never started
            lines += ["    image: afrikafx-chaos-web:local", "    ports: !reset []"]
            lines += ["    networks: !reset null", '    profiles: !override ["not-used"]']
    lines += ["networks:", "  default:", "    ipam: !override", "      config:"]
    lines.append(f"        - subnet: {SUBNET}")
    return "\n".join(lines) + "\n"


def compose_names() -> frozenset[str]:
    text = tool.COMPOSE_FILE.read_text(encoding="utf-8")
    return frozenset(re.findall(r"\$\{([A-Z_][A-Z0-9_]*)", text))


# In use the owner sets this once through the API with a security key; this stack has no owner.
PRACTICE_BALANCE: Final = """
INSERT INTO capital_floor_state
       (account_id, starting_capital, label, floor, high_water_equity, set_by)
SELECT m.account_id, 1000, 'simulated', 900, 1000, u.id
  FROM users u JOIN account_memberships m ON m.user_id = u.id AND m.role = 'account_owner'
 WHERE u.platform_role = 'owner'
"""
STRATEGY: Final = "chaos_probe"  # approved nowhere: this request can never become an entry
CONFIG_VERSION: Final = "00000000-0000-4000-8000-000000000094"


class ChaosStack:
    """The throwaway stack; ``runner`` runs ``docker`` and is replaced in the tests."""

    def __init__(
        self,
        folder: Path,
        runner: tool.Runner = tool.run,
        environ: Mapping[str, str] | None = None,
    ) -> None:
        self._run = runner
        own = compose_names()
        self.environ = {
            name: value
            for name, value in (os.environ if environ is None else environ).items()
            if name not in own and not name.startswith("COMPOSE_")
        }
        self.values = {name: tool.new_value(name) for name in tool.REQUIRED}
        self.settings = dict(tool.LOCAL_API_SETTINGS)
        self.override = folder / "override.yaml"
        self.override.write_text(override(), encoding="utf-8")
        # Named on every call, or Compose would read the owner's infra/compose/.env.
        self.no_env = folder / "empty.env"
        self.no_env.write_text("", encoding="utf-8")
        self.account = ""
        self.password = secrets.token_urlsafe(24)
        self.totp = ""

    def compose(self, *args: str) -> tool.Result:
        command = ("docker", "compose", "-p", PROJECT, "--env-file", str(self.no_env))
        files = ("-f", str(tool.COMPOSE_FILE), "-f", str(self.override))
        profiles = ("--profile", "marketfeed", "--profile", "practice")
        env = {**self.environ, **self.settings, **self.values}
        return self._run((*command, *files, *profiles, *args), env)

    def must(self, step: str, *args: str) -> str:
        done = self.compose(*args)
        if done.code != 0:
            tail = "\n".join(tool.redact(done.out, self.values).splitlines()[-12:])
            raise NotRunError(f"{step} failed:\n{tail}")
        return done.out

    def endpoint(self) -> str:
        shown = ("docker", "context", "inspect", "--format", "{{.Endpoints.docker.Host}}")
        done = self._run(shown, self.environ)
        return done.out.strip() if done.code == 0 else ""

    def config(self) -> dict[str, Any]:
        done = self.compose("config", "--format", "json")
        if done.code != 0:
            raise RefusedError("Compose cannot read the throwaway stack's settings")
        found: dict[str, Any] = json.loads(done.out)
        return found

    def database_url(self) -> str:
        password = self.values["POSTGRES_PASSWORD"]
        return f"postgresql+psycopg://trading_owner:{password}@{HOST}:{DB_PORT}/trading"

    def sql(self, statement: str) -> str:
        login = ("psql", "-U", "trading_owner", "-d", "trading", "-v", "ON_ERROR_STOP=1")
        done = self.compose("exec", "-T", "db", *login, "-qtAc", statement)
        if done.code != 0:
            raise NotRunError("the throwaway database did not answer a question of this script")
        return done.out.strip()

    def python(self, step: str, *args: str) -> None:
        env = {**self.environ, **self.values, "DATABASE_URL": self.database_url()}
        done = self._run((sys.executable, *args), env)
        if done.code != 0:
            tail = "\n".join(tool.redact(done.out, self.values).splitlines()[-12:])
            raise NotRunError(f"{step} failed:\n{tail}")

    def start(self) -> None:
        """From nothing: database, tables, a made-up owner with a practice balance, services."""
        self.remove()  # what an interrupted run left behind
        wait = ("--wait", "--wait-timeout", str(tool.WAIT_SECONDS))
        self.must("Starting the database", "up", "-d", *wait, "db", "redis")
        self.python(
            "Creating the tables", "-m", "alembic", "-c", "db/alembic.ini", "upgrade", "head"
        )
        for role in ("provision-api-login", "provision-risk-login", "provision-feed-login"):
            self.python("Creating the database logins", "-m", "db.roles", role)
        os.environ.update({**self.values, "DATABASE_URL": self.database_url()})
        self.totp = smoke.bootstrap(self.password)
        self.sql(PRACTICE_BALANCE)
        self.account = self.sql(tool.OWNER_ACCOUNT_SQL)
        self.settings["TRADEPLAT_ACCOUNT_ID"] = self.account
        self.settings["FREQTRADE_DRYRUN_ACCOUNT_ID"] = self.account
        self.must(
            "Starting the services", "up", "-d", "--build", *wait, "api", "risk", "practicefeed"
        )
        self.must("Starting the bot and the prices", "up", "-d", "marketfeed", "freqtrade")

    def remove(self) -> None:
        """This project's containers, network and volumes. ``-p`` names it, so nothing else."""
        self.must("Removing the throwaway stack", "down", "--volumes", "--remove-orphans")

    # What the scenarios ask -----------------------------------------------------------------------

    def bot_is_dry_run(self) -> bool:
        """What the running bot itself was started with, and what it answers when it can."""
        code = (
            "import json, os;"
            "print(json.load(open(os.environ['FT_CONFIG']))['dry_run'] is True"
            " and not any(n.upper().startswith('FREQTRADE__DRY_RUN') for n in os.environ))"
        )
        done = self.compose("exec", "-T", "freqtrade", "python", "-c", code)
        if done.code != 0 or done.out.strip() != "True":
            return False
        answer = self.bot_answer()
        return answer is None or answer.get("dry_run") is True

    def bot_answer(self) -> dict[str, Any] | None:
        """None: it does not answer (without Binance's public prices it cannot start trading)."""
        login = f"{self.values['FREQTRADE_API_USERNAME']}:{self.values['FREQTRADE_API_PASSWORD']}"
        headers = {"Authorization": "Basic " + base64.b64encode(login.encode()).decode()}
        try:
            connection = http.client.HTTPConnection(HOST, BOT_PORT, timeout=10)
            connection.request("GET", "/api/v1/show_config", headers=headers)
            found: dict[str, Any] = json.loads(connection.getresponse().read())
        except (OSError, http.client.HTTPException, ValueError):
            return None
        return found

    def ask_entry(self) -> bool:
        """One signed request for a practice entry, as the bot signs it. True: approved."""
        client = HttpRiskClient(
            f"http://{HOST}:{RISK_PORT}",
            self.values["RISK_SERVICE_KEY"].encode(),
            account_id=self.account,
            strategy=STRATEGY,
            config_version=CONFIG_VERSION,
        )
        request = EntryRequest(
            "BTC/USDT",
            Decimal(100),
            Decimal(97),
            Decimal(0),
            Decimal("0.001"),
            Decimal(CAPITAL),
            datetime.now(UTC),
        )
        return client.size(request).approved

    def last_refusal(self) -> str:
        """``<number of requests on record>:<reasons of the newest one>``."""
        return self.sql(
            "SELECT count(*) || ':' || coalesce((SELECT array_to_string(reasons, ',')"
            " FROM risk_approvals ORDER BY decided_at DESC LIMIT 1), '') FROM risk_approvals"
        )

    def sign_in(self) -> tuple[int, smoke.Client]:
        """The first status that is not 200, or 200 once signed in."""
        smoke.PORT = API_PORT
        client = smoke.Client()
        status, body = client.request("GET", f"{smoke.AUTH}/csrf")
        client.csrf = str(body.get("csrf", ""))
        if status == 200:
            login = {"email": smoke.EMAIL, "password": self.password}
            status, _ = client.request("POST", f"{smoke.AUTH}/login", login)
        if status == 200:
            code = {"code": pyotp.TOTP(self.totp).now()}
            status, _ = client.request("POST", f"{smoke.AUTH}/totp", code)
        return status, client


# Running one scenario ---------------------------------------------------------------------------


class Until(Protocol):
    def __call__(self, ready: Callable[[], bool], seconds: float) -> float | None: ...


def until(
    ready: Callable[[], bool],
    seconds: float,
    *,
    sleep: Callable[[float], None] = time.sleep,
    clock: Callable[[], float] = time.monotonic,
) -> float | None:
    """How long it took, or None if it was not so within ``seconds``."""
    began = clock()
    while clock() - began < seconds:
        with contextlib.suppress(OSError, http.client.HTTPException, NotRunError):
            if ready():
                return clock() - began
        sleep(1)
    return None


def expect(what: str, held: bool) -> None:
    print(f"  {'ok  ' if held else 'FAIL'} {what}", flush=True)
    if not held:
        raise FailedError(what)


def refuse_unsafe(stack: ChaosStack, environ: Mapping[str, str]) -> None:
    refuse_place(environ)
    refuse_keys(environ)
    refuse_addresses(environ, stack.endpoint())
    refuse_bot_config(tool.BOT_CONFIG)
    refuse_shared(stack.config())


def main(
    title: str,
    scenario: Callable[[ChaosStack], None],
    *,
    stdin: TextIO | None = None,
    runner: tool.Runner = tool.run,
) -> int:
    """0 passed, 1 failed, 2 not run or refused."""
    with tempfile.TemporaryDirectory(prefix="afrikafx-chaos-") as folder:
        stack = ChaosStack(Path(folder), runner)
        try:
            refuse_unsafe(stack, dict(os.environ))
            ask_yes(title, stdin)
        except RefusedError as error:
            print(f"REFUSED: {error}. Nothing was started.")
            return 2
        try:
            stack.start()
            expect("the bot runs with dry_run: true before the scenario", stack.bot_is_dry_run())
            scenario(stack)
            expect("the bot runs with dry_run: true after the scenario", stack.bot_is_dry_run())
        except NotRunError as error:
            print(f"NOT RUN: {error}")
            return 2
        except FailedError as error:
            print(f"FAILED: {error}")
            return 1
        finally:
            left = stack.compose("down", "--volumes", "--remove-orphans").code
            if left != 0:
                print(f"The throwaway stack is still there: docker compose -p {PROJECT} down -v")
    print("PASSED")
    return 0
