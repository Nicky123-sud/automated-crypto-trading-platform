"""TD-22 (#201): idempotent issue publishing, against a fake ``gh`` (no network, no GitHub)."""

from __future__ import annotations

import importlib.util
import json
import re
import sys
from collections.abc import Sequence
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest

_SCRIPT = Path(__file__).resolve().parents[2] / ".github" / "scripts" / "publish_issues.py"
_PAGE = re.compile(r"page=(\d+)$")


def _load() -> ModuleType:
    spec = importlib.util.spec_from_file_location("publish_issues", _SCRIPT)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules["publish_issues"] = module  # dataclasses resolve their module by name
    spec.loader.exec_module(module)
    return module


pub = _load()


class FakeGh:
    """Answers ``gh api .../issues?...&page=N`` from a list and records ``gh issue create``."""

    def __init__(self, titles: Sequence[str] = (), *, pulls: Sequence[str] = (), per_page: int = 2):
        self.items: list[dict[str, Any]] = []
        for title in titles:
            self._add(title)
        for title in pulls:
            self._add(title, pull=True)
        self.per_page = per_page
        self.created: list[list[str]] = []
        self.pages_read: list[int] = []

    def _add(self, title: str, *, pull: bool = False) -> int:
        number = len(self.items) + 1
        item: dict[str, Any] = {"number": number, "title": title}
        if pull:
            item["pull_request"] = {"url": "x"}
        self.items.append(item)
        return number

    def __call__(self, args: Sequence[str]) -> str:
        if args[0] == "api":
            found = _PAGE.search(args[1])
            assert found is not None and "state=all" in args[1] and "per_page=100" in args[1]
            page = int(found.group(1))
            self.pages_read.append(page)
            start = (page - 1) * self.per_page
            return json.dumps(self.items[start : start + self.per_page])
        assert list(args[:2]) == ["issue", "create"], args
        self.created.append(list(args))
        title = args[args.index("--title") + 1]
        return f"https://github.com/o/r/issues/{self._add(title)}\n"


def _spec(
    folder: Path, name: str, title: str, labels: str = "`priority:high`, `type:security`"
) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    text = (
        f"# {title}\n\n| Field | Value |\n|---|---|\n| ID | x |\n| Labels | {labels} |\n\nBody.\n"
    )
    (folder / name).write_text(text, encoding="utf-8")


@pytest.fixture
def root(tmp_path: Path) -> Path:
    folder = tmp_path / "docs" / "roadmap" / "issues" / "phase-04"
    _spec(folder, "S4-07-halt.md", "[S4-07] Persistent halt")
    _spec(folder, "S4-08-kill-switch.md", "[S4-08] L3 kill switch: hold behind exchange stops")
    _spec(folder, "TD-18-something.md", "[TD-18] A follow-up")
    _spec(folder, "TD-21-recheck.md", "[TD-21] Re-check the halt before any entry order")
    (folder / "README.md").write_text("# not a spec\n", encoding="utf-8")  # neither S* nor TD-*
    return tmp_path


def _run(gh: FakeGh, root: Path, *flags: str) -> int:
    code: int = pub.main(["4", *flags], run=gh, root=root)
    return code


def test_an_existing_issue_is_skipped_and_a_missing_one_created(
    root: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    gh = FakeGh(["[S4-07] Persistent halt", "[S4-08] L3 kill switch: hold behind exchange stops"])
    assert _run(gh, root, "--apply") == 0
    created = [c[c.index("--title") + 1] for c in gh.created]
    assert created == ["[TD-18] A follow-up", "[TD-21] Re-check the halt before any entry order"]
    out = capsys.readouterr().out
    assert "skip (exists as #1): S4-07" in out and "skip (exists as #2): S4-08" in out


def test_a_changed_title_with_the_same_id_is_skipped_and_reported(
    root: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The S4-08 / #66 case: the spec's title was refined after publication."""
    gh = FakeGh(["[S4-07] Persistent halt", "[S4-08] L3 kill switch (old title)"])
    assert _run(gh, root, "--apply") == 0
    assert all("[S4-08]" not in c[c.index("--title") + 1] for c in gh.created)
    out = capsys.readouterr().out
    assert "title differs: S4-08" in out and "#2 '[S4-08] L3 kill switch (old title)'" in out


def test_a_closed_issue_counts_as_published(root: Path) -> None:
    """The REST listing is state=all; a closed issue is in it like an open one."""
    gh = FakeGh(["[TD-18] A follow-up (closed)", "[TD-21] x", "[S4-07] y", "[S4-08] z"])
    assert _run(gh, root, "--apply") == 0
    assert gh.created == []


def test_two_runs_in_a_row_create_nothing_the_second_time(root: Path) -> None:
    gh = FakeGh()
    assert _run(gh, root, "--apply") == 0
    assert len(gh.created) == 4
    assert _run(gh, root, "--apply") == 0
    assert len(gh.created) == 4


def test_the_dry_run_is_the_default_and_creates_nothing(
    root: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    gh = FakeGh(["[S4-07] Persistent halt"])
    assert _run(gh, root) == 0
    assert gh.created == []
    out = capsys.readouterr().out
    assert "would create: [TD-18] A follow-up" in out
    assert "dry run: 3 to create; nothing created" in out
    assert "status:not-authorised" not in out


def test_not_authorised_is_added_only_with_the_flag(root: Path) -> None:
    plain, flagged = FakeGh(), FakeGh()
    assert _run(plain, root, "--apply") == 0
    assert _run(flagged, root, "--apply", "--not-authorised") == 0
    assert all(c[c.index("--label") + 1] == "priority:high,type:security" for c in plain.created)
    assert all(
        c[c.index("--label") + 1] == "priority:high,type:security,status:not-authorised"
        for c in flagged.created
    )
    assert all(
        c[c.index("--milestone") + 1] == "Phase 4: Risk and execution" for c in plain.created
    )


def test_paging_reads_until_an_empty_page_and_skips_pull_requests(root: Path) -> None:
    gh = FakeGh(
        ["[S4-07] a", "noise", "more noise", "[S4-08] b"],
        pulls=["[TD-18] a pull request, not an issue"],
        per_page=2,
    )
    issues = pub.fetch_issues(gh)
    assert gh.pages_read == [1, 2, 3, 4]  # 5 items, 2 per page: pages 1-3 full or partial, 4 empty
    assert [i.number for i in issues] == [1, 2, 3, 4]
    assert _run(gh, root, "--apply") == 0
    assert "[TD-18] A follow-up" in [c[c.index("--title") + 1] for c in gh.created]


def test_an_id_is_matched_whole(root: Path) -> None:
    """[S4-07a] does not publish S4-07, and [S4-0] does not either."""
    gh = FakeGh(["[S4-07a] Persistent halt without cancel", "[S4-0] nothing"])
    assert _run(gh, root, "--apply") == 0
    assert "[S4-07] Persistent halt" in [c[c.index("--title") + 1] for c in gh.created]


@pytest.mark.parametrize(
    ("name", "title", "labels", "message"),
    [
        ("S4-99-bad.md", "No ID here", "`type:bug`", "first heading"),
        ("TD-99-bad.md", "[TD-99] fine", "", "Labels row is empty"),
        ("TD-98-bad.md", "[TD-98] fine", "`Not A Label`", "malformed"),
        ("TD-97-dup.md", "[TD-18] the same ID twice", "`type:bug`", "share the ID TD-18"),
    ],
)
def test_a_bad_spec_stops_the_run_before_anything_is_created(  # noqa: PLR0913, PLR0917 - one per case column
    root: Path,
    capsys: pytest.CaptureFixture[str],
    name: str,
    title: str,
    labels: str,
    message: str,
) -> None:
    _spec(root / "docs" / "roadmap" / "issues" / "phase-04", name, title, labels)
    gh = FakeGh()
    assert _run(gh, root, "--apply") == 1
    assert gh.created == [] and gh.pages_read == []
    assert message in capsys.readouterr().err


def test_a_spec_without_a_labels_row_stops_the_run(
    root: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    (root / "docs" / "roadmap" / "issues" / "phase-04" / "TD-96-x.md").write_text(
        "# [TD-96] x\n\nNo table.\n", encoding="utf-8"
    )
    assert _run(FakeGh(), root, "--apply") == 1
    assert "no '| Labels |' row" in capsys.readouterr().err


@pytest.mark.parametrize("answer", ["not json", '{"message": "Bad credentials"}', '[{"x": 1}]'])
def test_a_bad_answer_from_github_creates_nothing(root: Path, answer: str) -> None:
    created: list[Sequence[str]] = []

    def gh(args: Sequence[str]) -> str:
        if args[0] == "api":
            return answer
        created.append(args)
        raise AssertionError("nothing may be created after a bad answer")

    assert pub.main(["4", "--apply"], run=gh, root=root) == 1
    assert created == []


def test_too_many_pages_stop_the_run(root: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(pub, "MAX_PAGES", 2)
    gh = FakeGh(["a", "b", "c", "d", "e"], per_page=1)
    assert _run(gh, root, "--apply") == 1
    assert gh.created == []


def test_a_phase_folder_that_does_not_exist_is_an_error(tmp_path: Path) -> None:
    assert pub.main(["5"], run=FakeGh(), root=tmp_path) == 1


def test_the_real_phase_folders_parse() -> None:
    """Every committed spec has an [ID] title and a Labels row, and no two share an ID."""
    base = _SCRIPT.parents[2] / "docs" / "roadmap" / "issues"
    for phase in pub.MILESTONES:
        folder = base / f"phase-{phase:02d}"
        if folder.is_dir():
            assert pub.read_specs(folder), folder


def test_a_status_note_above_the_title_is_allowed(root: Path) -> None:
    """TD-03, TD-04 and TD-05 start with a status blockquote; the first heading is the title."""
    (root / "docs" / "roadmap" / "issues" / "phase-04" / "TD-95-x.md").write_text(
        "> **Status: SPEC.** A note.\n\n# [TD-95] With a note\n\n| Labels | `type:bug` |\n",
        encoding="utf-8",
    )
    gh = FakeGh(["[S4-07] a", "[S4-08] b", "[TD-18] c", "[TD-21] d"])
    assert _run(gh, root, "--apply") == 0
    assert [c[c.index("--title") + 1] for c in gh.created] == ["[TD-95] With a note"]
