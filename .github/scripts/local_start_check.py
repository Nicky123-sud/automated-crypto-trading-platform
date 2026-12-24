"""CI check of the owner's one-command start and stop (TD-40, #321), against the real stack.

Run from the repository root on a machine with Docker and **no** ``infra/compose/.env``::

    uv run --locked python .github/scripts/local_start_check.py

It drives ``scripts/afrikafx.py`` exactly as the owner does and proves, in the running system:

1. ``start`` from nothing: settings generated, every essential service and the bot healthy.
2. Before the owner exists the simulated balance belongs to nobody (``unavailable``, no number).
3. After ``start`` again, the owner's dashboard reads the practice bot's balance as ``simulated``;
   security-key registration is configured; the live-price socket accepts the dashboard's origin
   only.
4. ``stop`` then ``start`` keeps the data: the same session still works.
5. No secret from ``.env`` appears in anything the tool prints.

It prints statuses, source labels and the tool's own report: never a password, code or cookie.
"""

from __future__ import annotations

import base64
import http.client
import os
import secrets
import subprocess  # nosec B404
import sys
from pathlib import Path

import pyotp
from stack_auth_smoke import AUTH, EMAIL, Client, bootstrap

ROOT = Path(__file__).resolve().parents[2]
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


def socket_status(client: Client, origin: str) -> int:
    """HTTP status of a price-socket upgrade through the dashboard: 101 accepted, 403 refused."""
    connection = http.client.HTTPConnection("127.0.0.1", 3000, timeout=10)
    connection.request(
        "GET",
        "/api/v1/ws/prices",
        headers={
            "Connection": "Upgrade",
            "Upgrade": "websocket",
            "Sec-WebSocket-Version": "13",
            "Sec-WebSocket-Key": base64.b64encode(secrets.token_bytes(16)).decode(),
            "Origin": origin,
            "Cookie": "; ".join(f"{k}={v}" for k, v in client.cookies.items()),
        },
    )
    status = connection.getresponse().status
    connection.close()
    return status


def sign_in() -> Client:
    password = secrets.token_urlsafe(24)
    secret = bootstrap(password)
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
    client = sign_in()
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
    check("price socket, dashboard origin", socket_status(client, "http://localhost:3000"), 101)
    check("price socket, other origin", socket_status(client, "http://evil.example"), 403)

    tool("stop")
    tool("status", expect=1)
    tool("start", "--no-build", "--no-browser")
    portfolio(client, "simulated")
    tool("status")
    tool("stop")
    return 0


if __name__ == "__main__":
    sys.exit(main())
