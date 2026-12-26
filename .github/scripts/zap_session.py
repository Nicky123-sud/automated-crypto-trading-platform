"""TD-15 item 2: was the signed-in ZAP scan really signed in, and did anything leak? (stdlib only)

Runs after the scan, before its output is printed or its reports are uploaded. It refuses (exit 1):

- when the hook's record (``.github/zap/signed_in_hook.py``) is missing, when any page or API read
  was not answered 200, or when the session was not alive both before and after the scan;
- when the session cookie, or a password, TOTP secret or email of a throwaway user, is in a report
  or in the scanner's output. That file is deleted, so the artifact step cannot publish it.
"""

from __future__ import annotations

import json
import os
from pathlib import Path

SESSION_PATH = "/api/v1/auth/session"
RECORD = "signed-in.json"


def session_problems(record: object) -> list[str]:
    """Why the scan does not count as signed in. Empty means every read was."""
    visits = record.get("visits") if isinstance(record, dict) else None
    if not isinstance(visits, list) or not visits:
        return ["the hook recorded no visit"]
    problems: list[str] = []
    codes = []
    for visit in visits:
        path, status = str(visit.get("path")), str(visit.get("status"))
        codes.append((path, status))
        if status != "200":
            problems.append(f"{path} answered {status}")
    sessions = [path for path, _ in codes if path == SESSION_PATH]
    if codes[0][0] != SESSION_PATH or codes[-1][0] != SESSION_PATH or len(sessions) < 2:
        problems.append("the session was not checked both before and after the scan")
    if not any(path.startswith("/api/") and path != SESSION_PATH for path, _ in codes):
        problems.append("no signed-in API read was scanned")
    return problems


def leaks(paths: list[Path], secrets: list[str]) -> list[Path]:
    """The files that hold any of ``secrets``."""
    wanted = [s.encode() for s in secrets if s]
    return [p for p in paths if any(s in p.read_bytes() for s in wanted)]


def check(folder: Path, output: Path, session_file: Path, users_file: Path) -> int:
    users = json.loads(users_file.read_text(encoding="utf-8"))
    secrets = [str(json.loads(session_file.read_text(encoding="utf-8"))["cookie"])]
    for user in users:
        secrets += [user["email"], user["password"], user["totp_secret"]]
    found = leaks([*sorted(p for p in folder.rglob("*") if p.is_file()), output], secrets)
    for path in found:
        path.unlink()
        print(f"::error::{path.name} held a session or login secret and was deleted")
    if found:
        return 1
    print(output.read_text(encoding="utf-8", errors="replace"))
    record_path = folder / RECORD
    record = json.loads(record_path.read_text(encoding="utf-8")) if record_path.exists() else None
    problems = session_problems(record)
    for problem in problems:
        print(f"::error::signed-in ZAP scan: {problem}")
    if not problems and isinstance(record, dict):
        print(f"signed-in ZAP scan: {len(record['visits'])} reads, every one answered 200")
    return 1 if problems else 0


def main() -> int:
    return check(
        Path(os.environ["ZAP_REPORT_DIR"]),
        Path(os.environ["ZAP_OUTPUT"]),
        Path(os.environ["ZAP_SESSION_FILE"]),
        Path(os.environ["E2E_USERS_FILE"]),
    )


if __name__ == "__main__":
    raise SystemExit(main())
