"""End-to-end rotation of ``RISK_SERVICE_KEY`` in the local stack (TD-20, #216).

    uv run python risk/e2e/key_rotation.py

Runs the documented procedure (docs/security/SECRETS_MANAGEMENT.md section 6) against the real
risk service container and counts what callers see at each step:

1. The service runs with key A; callers sign with A.
2. The service is redeployed with **B current and A previous**. Callers still signing with A, and
   callers already on B, are both accepted (A counted as ``previous_key``).
3. Callers move to B, and the service is redeployed with B alone. A is now refused, as intended.

Pass: no signed request with the caller's then-valid key is refused during steps 1 and 2, and
every B request in step 3 is accepted.

Both keys are generated here, in memory, for this run only. They reach ``docker compose`` through
the process environment (never a command line, a file or a log), and are never printed. The
probe requests carry an empty JSON body, which the service answers (after authentication) with
an invalid-request refusal that touches no database row. Your ``infra/compose/.env`` is read by
compose for the other variables and is never changed. At the end the risk container is removed,
so the next ``docker compose up`` uses your own key again.
"""

from __future__ import annotations

import os
import secrets
import shutil
import subprocess  # fixed arguments, no shell  # nosec B404
import sys
import time
from pathlib import Path
from typing import Final

ROOT: Final = Path(__file__).resolve().parents[2]
COMPOSE: Final = ["-f", str(ROOT / "infra" / "compose" / "compose.yaml")]
REQUESTS: Final = 5

# Runs inside the risk container: sign an empty JSON body with CALLER_KEY and print the status.
PROBE: Final = """
import os, urllib.request, urllib.error
from riskengine.auth import signed_headers
key = os.environ["CALLER_KEY"].encode()
statuses = []
for _ in range(int(os.environ["REQUESTS"])):
    body = b"{}"
    url = "http://127.0.0.1:8100/v1/approvals"
    headers = {"Content-Type": "application/json"}
    headers |= signed_headers(key, "POST", "/v1/approvals", body)
    request = urllib.request.Request(url, data=body, headers=headers)
    try:
        with urllib.request.urlopen(request, timeout=5) as answer:
            statuses.append(answer.status)
    except urllib.error.HTTPError as error:
        statuses.append(error.code)
print(",".join(str(s) for s in statuses))
"""


def docker() -> str:
    found = shutil.which("docker.exe") or shutil.which("docker")  # Windows: the real binary
    if found is None:
        raise SystemExit("docker is not on PATH")
    return found


def compose(env: dict[str, str], *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(  # noqa: S603 - fixed arguments; keys only in the environment # nosec B603
        [docker(), "compose", *COMPOSE, *args],
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )


def deploy(base: dict[str, str], current: str, previous: str) -> None:
    env = base | {"RISK_SERVICE_KEY": current, "RISK_SERVICE_KEY_PREVIOUS": previous}
    done = compose(env, "up", "-d", "--force-recreate", "--wait", "risk")
    if done.returncode != 0:
        raise SystemExit(f"the risk service did not start (exit {done.returncode})")


def probe(base: dict[str, str], key: str) -> list[int]:
    env = base | {"CALLER_KEY": key, "REQUESTS": str(REQUESTS)}
    done = compose(
        env, "exec", "-T", "-e", "CALLER_KEY", "-e", "REQUESTS", "risk", "python", "-c", PROBE
    )
    if done.returncode != 0:
        raise SystemExit(f"the probe failed (exit {done.returncode})")
    return [int(s) for s in done.stdout.strip().split(",")]


def previous_key_lines(base: dict[str, str]) -> int:
    logs = compose(base, "logs", "--no-color", "risk").stdout
    return sum(1 for line in logs.splitlines() if "approval_previous_key" in line)


def main() -> int:
    base = dict(os.environ)
    key_a, key_b = secrets.token_urlsafe(32), secrets.token_urlsafe(32)
    refused_during_rotation = 0
    try:
        deploy(base, key_a, "")
        step1 = probe(base, key_a)
        deploy(base, key_b, key_a)
        step2_old, step2_new = probe(base, key_a), probe(base, key_b)
        previous_seen = previous_key_lines(base)
        deploy(base, key_b, "")
        step3_new, step3_old = probe(base, key_b), probe(base, key_a)
    finally:
        compose(base, "rm", "-s", "-f", "risk")
    for statuses in (step1, step2_old, step2_new):
        refused_during_rotation += sum(1 for s in statuses if s == 401)
    say(f"step 1, key A only: {step1}")
    say(f"step 2, B current, A previous: A callers {step2_old}, B callers {step2_new}")
    say(f"        previous_key log lines: {previous_seen}")
    say(f"step 3, B only: B callers {step3_new}, A callers {step3_old}")
    ok = (
        refused_during_rotation == 0
        and all(s == 200 for s in step3_new)
        and all(s == 401 for s in step3_old)
        and previous_seen == REQUESTS
    )
    say(f"refused signed requests during the rotation: {refused_during_rotation}")
    say("PASS" if ok else "FAIL")
    return 0 if ok else 1


def say(text: str) -> None:
    sys.stdout.write(text + "\n")


if __name__ == "__main__":
    started = time.monotonic()
    code = main()
    say(f"({int(time.monotonic() - started)} s)")
    sys.exit(code)
