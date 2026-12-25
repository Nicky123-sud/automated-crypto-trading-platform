"""A73: may GitHub auto-merge this pull request? Stdlib only, no network.

`automerge_policy.sh` saves the live pull request, its files, its reviews and any open kill-switch
issue as JSON; this script decides. The list is an allowlist: a path that is not named here waits
for the owner's "merge N". The exit code is 1 only when auto-merge is switched on for a pull request
that may not use it (or the kill switch is on), so a normal owner merge is never blocked.
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path, PurePosixPath
from typing import Any

# Documents that record progress or describe tickets. Governance, decisions, ADRs, architecture,
# security, product, phase plans, gate reports and the merge rules are deliberately not here.
ELIGIBLE_FILES = {
    "docs/README.md",
    "docs/progress-register.md",
    "docs/development/DEVELOPMENT_SETUP.md",
    "docs/operations/README.md",
    "docs/operations/LOCAL_DEMO_RUNBOOK.md",
    "docs/operations/LOCAL_STACK_RUNBOOK.md",
    "docs/roadmap/BACKLOG.md",
    "docs/roadmap/TRACEABILITY_MATRIX.md",
    "web/src/api/schema.ts",
    "web/src/app/globals.css",
    "web/src/app/layout.tsx",
    "web/src/app/page.tsx",
}
ELIGIBLE_DIRS = (
    "docs/evidence/",
    "docs/research/",
    "docs/roadmap/issues/",
    "web/src/app/backtests/",
    "web/src/app/not-trading/",
    "web/src/app/orders/",
    "web/src/features/backtests/",
    "web/src/features/gate/",
    "web/src/features/orders/",
    "web/src/features/overview/",
    "web/src/features/shell/",
)
# A new Python test file only adds coverage. Changing or deleting an existing one can weaken a
# control, so that waits for the owner.
TEST_DIRS = (
    "api/tests/",
    "backtest/tests/",
    "db/tests/",
    "engine/tests/",
    "libs/tradecore/tests/",
    "risk/tests/",
)
# The same rule for the browser tests, and only for test files: the helpers, users and sign-in
# setup beside them decide what the existing tests really check.
BROWSER_TEST_DIR = "web/e2e/"
# Inside the eligible web folders, a name like this still means an owner decision.
SENSITIVE_WEB = re.compile(
    r"auth|session|login|logout|totp|step-?up|key|credential|secret|admin|role|permission"
    r"|halt|kill|risk|capital|ledger|sweep|strateg|testnet|live-?mode",
    re.IGNORECASE,
)
TESTNET = re.compile(r"testnet|m19", re.IGNORECASE)
# Tickets about going live: a change to one is a change to what the owner will be asked to approve.
OWNER_TICKETS = ("docs/roadmap/issues/phase-08/", "docs/roadmap/issues/phase-09/")
HOLD_LABELS = {
    "governance",
    "needs:owner-decision",
    "status:blocked",
    "status:not-authorised",
    "type:governance",
    "type:security",
}
GOVERNANCE_NEEDS = re.compile(r"^  governance-checks:\n(?:.*\n)*?    needs: \[([^\]]*)\]", re.M)


def path_is_eligible(path: str, status: str) -> bool:
    """True when a change to ``path`` needs no owner decision. Unknown paths are not eligible."""
    if TESTNET.search(path) or path.startswith(OWNER_TICKETS):
        return False
    if path.startswith(TEST_DIRS):
        name = PurePosixPath(path).name
        new_test = name.startswith("test_") and name.endswith(".py")
        return status == "added" and new_test
    if path.startswith(BROWSER_TEST_DIR):
        new_spec = status == "added" and path.endswith(".spec.ts")
        return new_spec and not SENSITIVE_WEB.search(path)
    if path not in ELIGIBLE_FILES and not path.startswith(ELIGIBLE_DIRS):
        return False
    return not (path.startswith("web/") and SENSITIVE_WEB.search(path))


def browser_tests_required(workflow: str) -> bool:
    """True when the required check waits for the Playwright job, named ``e2e``."""
    found = GOVERNANCE_NEEDS.search(workflow)
    return found is not None and "e2e" in [job.strip() for job in found.group(1).split(",")]


def owner_reasons(
    pull: dict[str, Any],
    files: list[dict[str, Any]],
    reviews: list[dict[str, Any]],
    workflow: str,
) -> list[str]:
    """Why this pull request must wait for the owner. Empty means it may auto-merge."""
    reasons: list[str] = []
    base, head = pull["base"], pull["head"]
    if pull["draft"]:
        reasons.append("it is a draft")
    if base["ref"] != "main":
        reasons.append(f"it targets {base['ref']}, not main (merge the PR below it first)")
    if (head["repo"] or {}).get("full_name") != base["repo"]["full_name"]:
        reasons.append("it comes from a fork")
    if pull["user"]["login"] != base["repo"]["owner"]["login"]:
        reasons.append(f"its author is {pull['user']['login']}")
    held = sorted({label["name"] for label in pull["labels"]} & HOLD_LABELS)
    reasons.extend(f"it has the label {name}" for name in held)

    latest: dict[str, str] = {}
    for review in reviews:
        if review["state"] in {"APPROVED", "CHANGES_REQUESTED", "DISMISSED"}:
            latest[(review["user"] or {}).get("login", "unknown")] = review["state"]
    reasons.extend(
        f"{who} requested changes" for who, state in latest.items() if state == "CHANGES_REQUESTED"
    )

    if not files or len(files) != pull["changed_files"]:
        reasons.append("its file list is empty or incomplete")
    paths: set[str] = set()
    for changed in files:
        paths.add(changed["filename"])
        if not path_is_eligible(changed["filename"], changed["status"]):
            reasons.append(f"{changed['filename']} ({changed['status']}) needs the owner")
        previous = changed.get("previous_filename")
        if previous and not path_is_eligible(previous, "removed"):
            reasons.append(f"{previous} (renamed away) needs the owner")
    if any(path.startswith("web/") for path in paths) and not browser_tests_required(workflow):
        reasons.append("it changes the dashboard and CI does not require browser tests (e2e) yet")
    return reasons


def _load(folder: Path, name: str) -> Any:
    return json.loads((folder / name).read_text(encoding="utf-8"))


def _pages(folder: Path, name: str) -> list[dict[str, Any]]:
    """Flatten `gh api --paginate --slurp` output (a list of pages)."""
    return [item for page in _load(folder, name) for item in page]


def main(argv: list[str]) -> int:
    folder, workflow = Path(argv[1]), Path(argv[2]).read_text(encoding="utf-8")
    pull = _load(folder, "pull.json")
    reasons = owner_reasons(
        pull, _pages(folder, "files.json"), _pages(folder, "reviews.json"), workflow
    )
    # The issues endpoint also returns pull requests; only an issue is a kill switch.
    if any("pull_request" not in issue for issue in _pages(folder, "stop.json")):
        reasons.append("the kill switch is on (an open issue is labelled automation-stop)")
    enabled = pull["auto_merge"] is not None
    print(f"Auto-merge is {'ON' if enabled else 'off'} for #{pull['number']}.")
    if not reasons:
        print("Eligible for auto-merge (A73), once the review rule in MERGE_POLICY.md is met.")
        return 0
    print('Not eligible for auto-merge (A73): waits for the owner\'s "merge N". Because:')
    for reason in reasons:
        print(f"- {reason}")
    if enabled:
        print("::error::Auto-merge is on for a pull request that may not use it. Turn it off.")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
