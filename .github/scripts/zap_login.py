"""TD-15 item 2: sign in as the CI job's throwaway user A for the signed-in ZAP scan.

Reads the user that ``e2e_seed.py`` made (``E2E_USERS_FILE``) and writes the session cookie and the
account id to ``ZAP_SESSION_FILE``, which is mounted for the scanner's hook and is never inside the
uploaded report folder. It prints HTTP statuses only.
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

import pyotp
from stack_auth_smoke import AUTH, Client


def main() -> int:
    users = json.loads(Path(os.environ["E2E_USERS_FILE"]).read_text(encoding="utf-8"))
    user = next(u for u in users if u["label"] == "A")
    client = Client()
    status, body = client.request("GET", f"{AUTH}/csrf")
    client.csrf = str(body.get("csrf", ""))
    steps = [("csrf", status)]
    status, _ = client.request(
        "POST", f"{AUTH}/login", {"email": user["email"], "password": user["password"]}
    )
    steps.append(("login", status))
    status, _ = client.request(
        "POST", f"{AUTH}/totp", {"code": pyotp.TOTP(user["totp_secret"]).now()}
    )
    steps.append(("totp", status))
    status, _ = client.request("POST", f"{AUTH}/account", {"account_id": user["account_id"]})
    steps.append(("account", status))
    cookie = client.cookies.get("__Host-session", "")
    print("zap_login: " + ", ".join(f"{name} {code}" for name, code in steps))
    if any(code != 200 for _, code in steps) or not cookie:
        print("::error::the signed-in ZAP scan has no session")
        return 1
    target = Path(os.environ["ZAP_SESSION_FILE"])
    target.write_text(json.dumps({"cookie": cookie, "account_id": user["account_id"]}))
    # The scanner runs as another user in its container; the file dies with the runner.
    target.chmod(0o644)
    return 0


if __name__ == "__main__":
    sys.exit(main())
