"""CI stack check (S2-03): bootstrap a throwaway owner, then log in through the running API.

Run from the repository root against the compose stack, with the stack's own secrets::

    DATABASE_URL=<owner connection> TOTP_KEK=... AUTH_HMAC_KEY=... \\
        uv run --locked python .github/scripts/stack_auth_smoke.py

It prints only HTTP statuses. The password is random and never printed, the provisioning URI is
captured in memory (never written to the CI log), and no cookie, token or code is printed.

Cookies are handled by hand: the API sets ``__Host-`` cookies with ``Secure``, which a standard
cookie jar will not send over the stack's plain ``http://127.0.0.1``.
"""

from __future__ import annotations

import contextlib
import http.client
import io
import json
import os
import secrets
import sys
import time
from http.cookies import SimpleCookie
from typing import Any
from urllib.parse import parse_qs, urlparse

import pyotp

from tradeapi.bootstrap_owner import main as bootstrap_main

HOST = "127.0.0.1"
PORT = int(os.environ.get("STACK_API_PORT", "8000"))  # overridable for a local run
EMAIL = "owner@example.invalid"
AUTH = "/api/v1/auth"


class Client:
    def __init__(self) -> None:
        self.cookies: dict[str, str] = {}
        self.csrf = ""

    def request(
        self, method: str, path: str, body: dict[str, Any] | None = None
    ) -> tuple[int, dict[str, Any]]:
        conn = http.client.HTTPConnection(HOST, PORT, timeout=10)
        headers = {"Content-Type": "application/json"}
        if self.cookies:
            headers["Cookie"] = "; ".join(f"{k}={v}" for k, v in self.cookies.items())
        if self.csrf:
            headers["X-CSRF-Token"] = self.csrf
        payload = json.dumps(body or {}) if method == "POST" else None
        conn.request(method, path, body=payload, headers=headers)
        response = conn.getresponse()
        data = response.read()
        for header in response.headers.get_all("Set-Cookie") or []:
            jar: SimpleCookie = SimpleCookie()
            jar.load(header)
            for name, morsel in jar.items():
                if morsel["max-age"] == "0" or not morsel.value:
                    self.cookies.pop(name, None)
                else:
                    self.cookies[name] = morsel.value
        conn.close()
        parsed = json.loads(data) if data else {}
        return response.status, parsed if isinstance(parsed, dict) else {}


def bootstrap(password: str) -> str:
    """Create the owner and return the TOTP secret (from the URI, kept in memory)."""
    out = io.StringIO()

    def secret() -> str:
        (uri,) = [line for line in out.getvalue().splitlines() if line.startswith("otpauth://")]
        return parse_qs(urlparse(uri).query)["secret"][0]

    with contextlib.redirect_stdout(out):
        code = bootstrap_main(
            ["--email", EMAIL],
            prompt=lambda _prompt: password,
            ask=lambda _prompt: pyotp.TOTP(secret()).now(),  # TD-79: proves the app holds the key
        )
    if code != 0:
        raise SystemExit(f"bootstrap_owner exited {code}")
    return secret()


def next_code(secret: str) -> str:
    """The code after the current one: the backend accepts it early, and the bootstrap has used up
    the current one."""
    return pyotp.TOTP(secret).at(int(time.time()), counter_offset=1)


def main() -> int:
    password = secrets.token_urlsafe(24)
    secret = bootstrap(password)
    print("bootstrap_owner: 0")

    client = Client()
    results: list[tuple[str, int, int]] = []

    status, body = client.request("GET", f"{AUTH}/csrf")
    client.csrf = str(body.get("csrf", ""))
    results.append(("csrf", status, 200))
    status, _ = client.request("POST", f"{AUTH}/login", {"email": EMAIL, "password": password})
    results.append(("login", status, 200))
    status, body = client.request("POST", f"{AUTH}/totp", {"code": next_code(secret)})
    results.append(("totp", status, 200))
    account = body.get("active_account_id")
    status, _ = client.request("POST", f"{AUTH}/account", {"account_id": account})
    results.append(("account", status, 200))
    old_session = client.cookies.get("__Host-session", "")
    status, _ = client.request("POST", f"{AUTH}/logout")
    results.append(("logout", status, 200))
    client.cookies["__Host-session"] = old_session
    status, _ = client.request("POST", f"{AUTH}/account", {"account_id": account})
    results.append(("account after logout", status, 401))

    failed = False
    for name, got, expected in results:
        print(f"{name}: {got} (expected {expected})")
        failed |= got != expected
    if failed:
        print("::error::the stack login flow did not give the expected statuses")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
