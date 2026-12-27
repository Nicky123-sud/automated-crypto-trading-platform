"""CI check of the owner's one-command start and stop (TD-40, #321), against the real stack.

Run from the repository root on a machine with Docker and **no** ``infra/compose/.env``::

    uv run --locked python .github/scripts/local_start_check.py

It drives ``scripts/afrikafx.py`` exactly as the owner does and proves, in the running system:

1. ``start`` from nothing: settings generated, every essential service and the bot healthy.
2. Before the owner exists the simulated balance belongs to nobody (``unavailable``, no number).
3. After ``start`` again, the owner's dashboard reads the practice bot's balance as ``simulated``;
   security-key registration is configured.
4. Once the account has a practice starting balance, ``start`` also runs the practice price and
   balance service: it records the balance, and the bot serves the same account (TD-56).
5. ``stop`` then ``start`` keeps the data: the same session still works.
6. ``backup`` makes an encrypted copy, ``restore-check`` proves it in a separate database and erases
   again a person erased since, a damaged copy is refused and a failed backup shows in ``status``.
   With the database gone, a restore that fails halfway can be repeated; then ``restore`` and
   ``start`` bring everything back, halted although the backup was made without a halt. The old
   session is ended and the same login works (S6-15).
7. Unattended (S6-14): every service is ended in turn and comes back healthy by itself, a program
   that takes too much memory is ended and its service answers without help, and Docker itself is
   restarted. The halts are the same after each, once with every halt set and once without.
8. No secret from ``.env`` appears in anything the tool prints.

It prints statuses, source labels and the tool's own report: never a password, code or cookie.
"""

from __future__ import annotations

import base64
import contextlib
import http.client
import json
import os
import secrets
import shutil
import subprocess  # nosec B404
import sys
import tempfile
import time
from collections.abc import Callable
from functools import partial
from pathlib import Path
from typing import Any

import pyotp
from stack_auth_smoke import AUTH, EMAIL, Client, bootstrap

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
from afrikafx_backup import seal, unseal  # noqa: E402 - after the path above

ENV_FILE = ROOT / "infra" / "compose" / ".env"
TOOL = [sys.executable, str(ROOT / "scripts" / "afrikafx.py")]


def env_values() -> dict[str, str]:
    pairs = (line.partition("=") for line in ENV_FILE.read_text().splitlines())
    return {name: value for name, _, value in pairs if value and not name.startswith("#")}


def tool(*args: str, expect: int = 0) -> str:
    done = subprocess.run(  # nosec B603
        [*TOOL, *args], cwd=ROOT, capture_output=True, text=True, check=False
    )
    output = done.stdout + done.stderr
    for name, value in env_values().items():
        if len(value) >= 16 and value in output:
            raise SystemExit(f"::error::the value of {name} was printed by `{args[0]}`")
    print(f"$ afrikafx {' '.join(args)}\n{output}", flush=True)
    if done.returncode != expect:
        raise SystemExit(f"::error::`{args[0]}` exited {done.returncode}, expected {expect}")
    return output


def check(name: str, got: object, expected: object) -> None:
    print(f"{name}: {got} (expected {expected})", flush=True)
    if got != expected:
        raise SystemExit(f"::error::{name}: got {got}, expected {expected}")


def http_status(port: int, path: str) -> int:
    connection = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
    connection.request("GET", path)
    status = connection.getresponse().status
    connection.close()
    return status


def sign_in(password: str, secret: str) -> Client:
    client = Client()
    _, body = client.request("GET", f"{AUTH}/csrf")
    client.csrf = str(body.get("csrf", ""))
    status, _ = client.request("POST", f"{AUTH}/login", {"email": EMAIL, "password": password})
    check("login", status, 200)
    status, _ = client.request("POST", f"{AUTH}/totp", {"code": pyotp.TOTP(secret).now()})
    check("authenticator code", status, 200)
    return client


def portfolio(client: Client, expected: str) -> None:
    status, body = client.request("GET", "/api/v1/portfolio")
    check("portfolio status", status, 200)
    check("portfolio source", body.get("source"), expected)
    check("portfolio has a value", body.get("total_in_stake") is not None, expected == "simulated")


def sql(statement: str) -> str:
    compose = ("docker", "compose", "-f", "infra/compose/compose.yaml")
    psql = ("psql", "-U", "trading_owner", "-d", "trading", "-qtAc", statement)
    done = subprocess.run(  # nosec B603
        [*compose, "exec", "-T", "db", *psql], cwd=ROOT, capture_output=True, text=True, check=True
    )
    return done.stdout.strip()


def bot_version() -> object:
    values = env_values()
    login = f"{values['FREQTRADE_API_USERNAME']}:{values['FREQTRADE_API_PASSWORD']}"
    headers = {"Authorization": "Basic " + base64.b64encode(login.encode()).decode()}
    connection = http.client.HTTPConnection("127.0.0.1", 8080, timeout=10)
    connection.request("GET", "/api/v1/show_config", headers=headers)
    config = json.loads(connection.getresponse().read())
    connection.close()
    return config.get("strategy_version")


# In use the owner sets this once through the API with a security key; CI has none.
PRACTICE_BALANCE = """
INSERT INTO capital_floor_state
       (account_id, starting_capital, label, floor, high_water_equity, set_by)
SELECT m.account_id, 1000, 'simulated', 900, 1000, u.id
  FROM users u JOIN account_memberships m ON m.user_id = u.id AND m.role = 'account_owner'
 WHERE u.platform_role = 'owner'
"""


def practice_account() -> None:
    before = tool("status")
    check("no practice balance is said", "practice starting balance first" in before, True)
    sql(PRACTICE_BALANCE)
    tool("start", "--no-browser")
    # Prices come from Binance's public host. Without them an account that holds no coin still has
    # a known balance, so this does not depend on that host.
    check("practice balance recorded", sql("SELECT count(*) > 0 FROM equity_snapshots"), "t")
    halted = sql("SELECT bool_and(halted) FROM halt_state")
    check("every halt is still in place", halted, "t")
    # Not from its log: the line scrolls away behind Freqtrade's own messages.
    check(
        "the bot asked for this account's strategy",
        bot_version(),
        "cash: no_approved_configuration",
    )


HALTS = "SELECT string_agg(h::text, ' ' ORDER BY h::text) FROM halt_state h"
SERVICES = ("db", "redis", "api", "risk", "web", "marketfeed", "practicefeed", "freqtrade")


def docker(*args: str) -> str:
    done = subprocess.run(  # nosec B603 B607
        ["docker", *args], cwd=ROOT, capture_output=True, text=True, check=True
    )
    return done.stdout.strip()


def until(name: str, ready: Callable[[], bool], seconds: float) -> None:
    began = time.monotonic()
    while time.monotonic() - began < seconds:
        with contextlib.suppress(subprocess.CalledProcessError, OSError, http.client.HTTPException):
            if ready():
                print(f"{name}: yes, after {time.monotonic() - began:.0f} s", flush=True)
                return
        time.sleep(1)
    raise SystemExit(f"::error::{name}: not within {seconds:.0f} s")


def container(service: str) -> dict[str, Any]:
    found: dict[str, Any] = json.loads(docker("inspect", f"tradeplat-{service}-1"))[0]
    return found


def back(service: str, started: str) -> bool:
    """Started again since ``started``, and healthy where the service can say so."""
    state = container(service)["State"]
    healthy = state.get("Health", {}).get("Status", "healthy") == "healthy"
    page = service != "web" or http_status(3000, "/login") == 200
    return bool(state["Running"] and state["StartedAt"] != started and healthy and page)


def unattended() -> None:
    for service in SERVICES:
        host = container(service)["HostConfig"]
        limited = min(host["Memory"], host["NanoCpus"]) > 0
        kept = host["RestartPolicy"]["Name"], host["LogConfig"]["Config"].get("max-size")
        check(
            f"{service}: limited, restarted, small log",
            (limited, *kept),
            (True, "unless-stopped", "10m"),
        )

    halts = sql(HALTS)
    for service in SERVICES:
        state = container(service)["State"]
        # A crash as Docker sees one: `docker kill` would count as a stop on purpose.
        subprocess.run(["sudo", "kill", "-9", str(state["Pid"])], check=True)  # nosec B603 B607
        until(
            f"{service} is back by itself",
            partial(back, service, state["StartedAt"]),
            180,
        )
        check(f"halts after {service} failed", sql(HALTS) == halts, True)
    check("the failures are shown", "came back by itself" in tool("status"), True)

    greedy = "x = b'x' * 2_000_000_000"
    done = subprocess.run(  # nosec B603 B607
        ["docker", "exec", "tradeplat-api-1", "python", "-c", greedy], check=False
    )
    check("a program over the memory limit is ended", done.returncode, 137)
    # The system may end the backend itself as well, being in the same limit; it then restarts.
    ready = partial(http_status, 8000, "/api/v1/ready")
    until("the backend answers after it", lambda: ready() == 200, 180)
    check("halts after the memory limit", sql(HALTS) == halts, True)

    for halted in (True, False):
        if not halted:
            sql("UPDATE halt_state SET halted = false, level = NULL, reason = 'ci' WHERE halted")
        halts = sql(HALTS)
        started = {service: container(service)["State"]["StartedAt"] for service in SERVICES}
        subprocess.run(["sudo", "systemctl", "restart", "docker"], check=True)  # nosec B603 B607
        for service in SERVICES:
            until(f"{service} is back with Docker", partial(back, service, started[service]), 180)
        check(f"halts after Docker restarted (halted: {halted})", sql(HALTS) == halts, True)
    sql("UPDATE halt_state SET halted = true, level = 'L2', reason = 'ci'")


ADD_PERSON = """
INSERT INTO users (id, email_hash, email_ct, email_nonce, password_hash)
VALUES ('c0ffee00-0000-4000-8000-000000000333', repeat('3', 64), '\\x01',
        decode(repeat('00', 12), 'hex'), 'none')
"""
# In use the owner erases a person through the API with a security key; CI has none.
ERASE_PERSON = """
SELECT set_config('app.user_id', u.id::text, true), set_config('app.scope', 'platform', true),
       (SELECT result FROM platform_erase_user(u.id,
                'c0ffee00-0000-4000-8000-000000000333', gen_random_uuid()))
  FROM users u WHERE u.platform_role = 'owner'
"""


def wrong_facts(copy: Path, half: Path) -> None:
    """A backup that opens and restores, and then turns out not to hold what it says."""
    key = base64.b64decode(env_values()["BACKUP_KEY"])
    with copy.open("rb") as source, half.open("wb") as out:
        frames = unseal(source, key)
        facts = json.loads(next(frames))
        facts["tables"]["users"][1] = "0" * 32
        seal(out, key, (json.dumps(facts).encode(), *frames))


def backups(client: Client, password: str, secret: str) -> None:
    with tempfile.TemporaryDirectory(prefix="bk") as folder:
        sql(ADD_PERSON)
        # The backup is made without a halt: what comes back must be halted all the same.
        sql("UPDATE halt_state SET halted = false, level = NULL, reason = 'ci' WHERE halted")
        made = tool("backup", "--folder", folder)
        check("the key's own copy is asked for", "Keep a copy of it" in made, True)
        (copy,) = Path(folder).glob("*.backup")
        erased = sql(ERASE_PERSON).endswith("ok")
        check("a person is erased after the backup", erased, True)
        drill = tool("restore-check")
        for words in ("PASSED", "Capital ledger: identical", "1 erased again"):
            check(f"the restore check says '{words}'", words in drill, True)

        damaged = Path(folder) / "damaged"
        damaged.write_bytes(copy.read_bytes()[:-1])
        tool("restore-check", "--file", str(damaged), expect=1)
        refused = tool("restore", "--file", str(copy), expect=1)
        check("a database in use is not replaced", "not empty" in refused, True)

        compose = ("docker", "compose", "-f", "infra/compose/compose.yaml")
        profiles = [
            part
            for name in ("web", "marketfeed", "practice", "marketdata")
            for part in ("--profile", name)
        ]
        subprocess.run([*compose, *profiles, "down", "-v"], cwd=ROOT, check=True)  # nosec B603
        half = Path(folder) / "half"
        wrong_facts(copy, half)
        tool("restore", "--file", str(half), expect=1)
        back = tool("restore", "--file", str(copy))
        check("the restore says everything is halted", "everything is halted" in back, True)
        check("every halt is set", sql("SELECT bool_and(halted) FROM halt_state"), "t")
        tool("start", "--no-build", "--no-browser")
        status, _ = client.request("GET", "/api/v1/portfolio")
        check("the session from before the restore is ended", status, 401)
        portfolio(sign_in(password, secret), "simulated")
        check(
            "the backup's own person is back",
            sql("SELECT count(*) FROM users WHERE id = 'c0ffee00-0000-4000-8000-000000000333'"),
            "1",
        )

        tool("backup")
        shutil.rmtree(folder)
        Path(folder).write_text("not a folder any more")
        tool("backup", expect=1)
        check("a failed backup is visible", "PROBLEM  Backups" in tool("status", expect=1), True)
        Path(folder).unlink()
        Path(folder).mkdir()


def main() -> int:
    if ENV_FILE.exists():
        raise SystemExit("infra/compose/.env exists: this check only runs on a clean machine")
    first = tool("start", "--no-browser")
    check("no login yet is said", "You have no login yet" in first, True)
    check("practice mode is said", "Practice mode (simulated money)" in first, True)

    values = env_values()
    owner_url = f"trading_owner:{values['POSTGRES_PASSWORD']}@127.0.0.1:5432/trading"
    os.environ.update(values)
    os.environ["DATABASE_URL"] = f"postgresql+psycopg://{owner_url}"
    password = secrets.token_urlsafe(24)
    secret = bootstrap(password)
    client = sign_in(password, secret)
    portfolio(client, "unavailable")

    tool("start", "--no-build", "--no-browser")
    portfolio(client, "simulated")
    check("dashboard", http_status(3000, "/login"), 200)
    check("API documentation", http_status(8000, "/api/docs"), 200)
    status, _ = client.request(
        "POST",
        "/api/v1/webauthn/register/options",
        {"payload": {"label": "ci"}, "code": "000000"},
    )
    check("security keys are configured (a wrong code is refused, not 503)", status != 503, True)

    practice_account()
    unattended()

    tool("stop")
    tool("status", expect=1)
    tool("start", "--no-build", "--no-browser")
    portfolio(client, "simulated")
    tool("status")
    backups(client, password, secret)
    tool("stop")
    return 0


if __name__ == "__main__":
    sys.exit(main())
