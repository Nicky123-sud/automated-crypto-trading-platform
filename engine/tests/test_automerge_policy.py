"""A73 (#307): only a pull request that needs no owner decision may use GitHub auto-merge."""

import importlib.util
import json
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest

_ROOT = Path(__file__).resolve().parents[2]
_SCRIPT = _ROOT / ".github" / "scripts" / "automerge_policy.py"
_WITH_E2E = "  governance-checks:\n    if: always()\n    needs: [quality, web, e2e]\n"
_NO_E2E = "  governance-checks:\n    if: always()\n    needs: [quality, web]\n"


def _load() -> ModuleType:
    spec = importlib.util.spec_from_file_location("automerge_policy", _SCRIPT)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


policy = _load()


def _file(path: str, status: str = "modified", **extra: str) -> dict[str, Any]:
    return {"filename": path, "status": status, **extra}


def _pull(count: int = 1, **changes: Any) -> dict[str, Any]:
    pull: dict[str, Any] = {
        "number": 1,
        "draft": False,
        "auto_merge": None,
        "changed_files": count,
        "labels": [],
        "user": {"login": "owner"},
        "head": {"repo": {"full_name": "owner/repo"}},
        "base": {"ref": "main", "repo": {"full_name": "owner/repo", "owner": {"login": "owner"}}},
    }
    return pull | changes


DOC = _file("docs/progress-register.md")


def _reasons(
    files: list[dict[str, Any]],
    pull: dict[str, Any] | None = None,
    reviews: list[dict[str, Any]] | None = None,
    workflow: str = _WITH_E2E,
) -> list[str]:
    result: list[str] = policy.owner_reasons(
        pull or _pull(len(files)), files, reviews or [], workflow
    )
    return result


@pytest.mark.parametrize(
    ("path", "status"),
    [
        ("docs/progress-register.md", "modified"),
        ("docs/roadmap/issues/phase-04/S4-21-balance-equity-feed.md", "added"),
        ("web/src/features/orders/Orders.tsx", "modified"),
        ("web/e2e/overview.spec.ts", "added"),
        ("risk/tests/test_more_boundaries.py", "added"),
    ],
)
def test_routine_changes_are_eligible(path: str, status: str) -> None:
    assert _reasons([_file(path, status)]) == []


@pytest.mark.parametrize(
    "path",
    [
        "CLAUDE.md",
        "docs/decision-register.md",
        "docs/EXECUTION_PROTOCOL.md",
        "docs/governance/MERGE_POLICY.md",
        "docs/governance/main-ruleset.json",
        "docs/adr/ADR-016-exposure-caps.md",
        "docs/security/THREAT_MODEL.md",
        "docs/tooling-inventory.md",
        "docs/sprint-1/closeout/CO-8a-m19-probe-proposal.md",
        "docs/roadmap/issues/phase-04/S4-24-testnet-execution-mode.md",
        "docs/roadmap/issues/phase-08/S8-03-live-approval-mechanism.md",
        "docs/reports/phase-04-status.md",
        "docs/roadmap/COMPLETE_DEVELOPMENT_ROADMAP.md",
        ".github/workflows/ci.yml",
        ".github/scripts/automerge_policy.py",
        "config/risk.toml",
        "config/capital.example.toml",
        "config/permission_gate.toml",
        "risk/src/riskengine/limits.py",
        "libs/tradecore/src/tradecore/sizing.py",
        "engine/execution/client.py",
        "engine/config/config.dry-run.json",
        "engine/guard/validate_config.py",
        "engine/ledger/sweep.py",
        "engine/strategy/base.py",
        "engine/marketfeed/binance_public.py",
        "api/src/tradeapi/auth/routes.py",
        "api/src/tradeapi/halt/routes.py",
        "db/migrations/versions/0024_new.py",
        "infra/compose/compose.yaml",
        "spikes/m19/probe.py",
        "pyproject.toml",
        "uv.lock",
        "pnpm-lock.yaml",
        "web/package.json",
        "web/src/proxy.ts",
        "web/src/features/auth/LoginForm.tsx",
        "web/src/features/shell/session.ts",
        "web/src/features/overview/HaltButton.tsx",
        "web/src/app/login/page.tsx",
        "some/new/place.txt",
    ],
)
def test_owner_decisions_and_unknown_paths_wait_even_beside_an_eligible_file(path: str) -> None:
    assert _reasons([DOC, _file(path, "added")]) == [f"{path} (added) needs the owner"]


@pytest.mark.parametrize(
    ("path", "status"),
    [
        ("risk/tests/test_limits.py", "modified"),
        ("risk/tests/test_limits.py", "removed"),
        ("risk/tests/conftest.py", "added"),
        ("engine/tests/test_testnet_more.py", "added"),
    ],
)
def test_existing_tests_conftest_and_testnet_tests_wait(path: str, status: str) -> None:
    assert _reasons([_file(path, status)])


@pytest.mark.parametrize("name", ["overview", "dashboard", "smoke", "auth", "logout"])
@pytest.mark.parametrize("status", ["modified", "removed", "changed"])
def test_an_existing_browser_test_waits(name: str, status: str) -> None:
    page = _file("web/src/features/orders/Orders.tsx")
    spec = f"web/e2e/{name}.spec.ts"
    assert _reasons([page, _file(spec, status)]) == [f"{spec} ({status}) needs the owner"]


@pytest.mark.parametrize(
    "path",
    [
        "web/e2e/users.ts",
        "web/e2e/totp.ts",
        "web/e2e/session.ts",
        "web/e2e/sign-in.setup.ts",
        "web/e2e/more.setup.ts",
        "web/e2e/kill-switch.spec.ts",
        "web/e2e/testnet.spec.ts",
    ],
)
def test_browser_test_helpers_and_sensitive_new_tests_wait(path: str) -> None:
    assert _reasons([_file(path, "added")])


@pytest.mark.parametrize("target", ["web/e2e/overview-old.txt", "web/e2e/renamed.spec.ts"])
def test_a_renamed_browser_test_waits(target: str) -> None:
    moved = _file(target, "renamed", previous_filename="web/e2e/overview.spec.ts")
    assert "web/e2e/overview.spec.ts (renamed away) needs the owner" in _reasons([moved])


def test_a_rename_out_of_a_protected_path_waits() -> None:
    moved = _file("docs/research/old.md", "renamed", previous_filename="docs/decision-register.md")
    assert _reasons([moved]) == ["docs/decision-register.md (renamed away) needs the owner"]


@pytest.mark.parametrize(
    "changes",
    [
        {"draft": True},
        {"changed_files": 2},
        {"labels": [{"name": "needs:owner-decision"}]},
        {"user": {"login": "someone"}},
        {"head": {"repo": {"full_name": "someone/repo"}}},
        {"head": {"repo": None}},
        {"base": {"ref": "feat/1-below", "repo": _pull()["base"]["repo"]}},
    ],
)
def test_the_state_of_the_pull_request_can_hold_it(changes: dict[str, Any]) -> None:
    assert len(_reasons([DOC], _pull(**changes))) == 1


def test_only_the_latest_review_of_each_person_counts() -> None:
    asked = {"user": {"login": "r"}, "state": "CHANGES_REQUESTED"}
    note = {"user": {"login": "r"}, "state": "COMMENTED"}
    approved = {"user": {"login": "r"}, "state": "APPROVED"}
    assert _reasons([DOC], reviews=[approved, asked, note]) == ["r requested changes"]
    assert _reasons([DOC], reviews=[asked, approved]) == []


def test_dashboard_changes_wait_until_browser_tests_are_required() -> None:
    page = _file("web/src/features/orders/Orders.tsx")
    assert len(_reasons([page], workflow=_NO_E2E)) == 1
    assert len(_reasons([page], workflow="")) == 1
    assert _reasons([DOC], workflow=_NO_E2E) == []


def test_the_real_workflow_is_understood() -> None:
    text = (_ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
    found = policy.GOVERNANCE_NEEDS.search(text)
    assert found is not None
    assert "quality" in found.group(1)


@pytest.mark.parametrize(
    ("path", "auto_merge", "stop", "code"),
    [
        ("docs/progress-register.md", {"merge_method": "squash"}, [], 0),
        ("CLAUDE.md", {"merge_method": "squash"}, [], 1),
        ("CLAUDE.md", None, [], 0),  # the owner's own merge is never blocked
        ("docs/progress-register.md", {"merge_method": "squash"}, [{"number": 9}], 1),
        ("docs/progress-register.md", None, [{"number": 9}], 0),
        ("docs/progress-register.md", {}, [{"number": 9, "pull_request": {}}], 0),
    ],
)
def test_the_check_fails_only_when_auto_merge_is_on_and_not_allowed(
    tmp_path: Path, path: str, auto_merge: object, stop: list[dict[str, Any]], code: int
) -> None:
    saved = {
        "pull.json": _pull(auto_merge=auto_merge),
        "files.json": [[_file(path)]],
        "reviews.json": [[]],
        "stop.json": [stop],
    }
    for name, content in saved.items():
        (tmp_path / name).write_text(json.dumps(content), encoding="utf-8")
    (tmp_path / "ci.yml").write_text(_WITH_E2E, encoding="utf-8")
    assert policy.main(["", str(tmp_path), str(tmp_path / "ci.yml")]) == code
