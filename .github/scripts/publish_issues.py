"""Publish the issue specifications of one phase to GitHub, idempotently (TD-22, #201).

Usage::

    python3 .github/scripts/publish_issues.py <phase> [--apply] [--not-authorised]

- Reads every spec of ``docs/roadmap/issues/phase-NN``: ``S*.md`` and ``TD-*.md``. The first
  ``# [ID] ...`` heading is the title; the ``| Labels |`` row gives the labels; the file is the
  body.
- A spec counts as published when any issue, open or closed, has a title that starts with the same
  ``[ID]``, even if the rest of the title changed since (the S4-08 / #66 case). Issues are read
  with REST paging until a page is empty; pull requests are skipped.
- Dry run by default: it prints what it would do. ``--apply`` creates the missing issues, so a
  second run creates nothing. A changed title is reported, never edited.
- ``status:not-authorised`` is added only with ``--not-authorised`` (Phases 3 to 9 are authorised,
  A37). Publishing never authorises work (A25).

Standard library only; ``gh`` is called with argument lists, never through a shell.
"""

from __future__ import annotations

import argparse
import json
import re

# Bandit B404/B603/B607: subprocess runs ``gh`` (from PATH, like the shell script it replaces) with
# an argument list and no shell; the arguments are the repository's own spec titles, paths and
# labels, and the fixed REST path. No outside input reaches it.
import subprocess  # nosec B404
import sys
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Final

__all__ = [
    "MILESTONES",
    "Issue",
    "Plan",
    "PublishError",
    "Spec",
    "apply",
    "fetch_issues",
    "issue_id",
    "main",
    "plan",
    "read_specs",
]

Runner = Callable[[Sequence[str]], str]

MILESTONES: Final = {
    2: "Phase 2: Backend and owner dashboard",
    3: "Phase 3: Trading research and backtesting",
    4: "Phase 4: Risk and execution",
    5: "Phase 5: Machine learning",
    6: "Phase 6: Paper trading and operational monitoring",
    7: "Phase 7: System validation",
    8: "Phase 8: Small-live readiness (separate owner decision)",
    9: "Phase 9: Controlled operation (separate owner decision)",
}
NOT_AUTHORISED: Final = "status:not-authorised"
MAX_PAGES: Final = 100  # 10 000 issues: far above this repository; a loop guard, not a limit
_ID: Final = re.compile(r"^\[([A-Z][A-Za-z0-9]*(?:-[A-Za-z0-9]+)+)\]")
_LABEL: Final = re.compile(r"^[a-z][a-z0-9:-]*$")


class PublishError(RuntimeError):
    """Something is wrong with a spec or with GitHub's answer; nothing is created."""


@dataclass(frozen=True)
class Spec:
    id: str
    title: str
    labels: tuple[str, ...]
    path: Path


@dataclass(frozen=True)
class Issue:
    number: int
    title: str


@dataclass(frozen=True)
class Plan:
    create: tuple[Spec, ...]
    skip: tuple[tuple[Spec, Issue], ...]  # (spec, the issue that already carries its ID)

    def mismatches(self) -> tuple[tuple[Spec, Issue], ...]:
        """Published specs whose issue title differs from the spec's title (reported only)."""
        return tuple((spec, issue) for spec, issue in self.skip if issue.title != spec.title)


def issue_id(title: str) -> str | None:
    """The ``[ID]`` a title starts with (``[S4-08] ...`` -> ``S4-08``), or None."""
    found = _ID.match(title.strip())
    return None if found is None else found.group(1)


def _parse_spec(path: Path) -> Spec:
    lines = path.read_text(encoding="utf-8").splitlines()
    # The first level-1 heading is the title (a status note may sit above it, as in TD-03).
    heading = next((line for line in lines if line.startswith("# ")), "")
    title = heading.removeprefix("# ").strip()
    ident = issue_id(title)
    if ident is None:
        raise PublishError(f"{path}: the first heading must be '# [ID] title'")
    row = next((line for line in lines if line.startswith("| Labels |")), None)
    if row is None:
        raise PublishError(f"{path}: no '| Labels |' row")
    cell = row.removeprefix("| Labels |").rstrip().removesuffix("|").replace("`", "")
    labels = tuple(label.strip() for label in cell.split(",") if label.strip())
    if not labels or not all(_LABEL.match(label) for label in labels):
        raise PublishError(f"{path}: the Labels row is empty or malformed")
    return Spec(ident, title, labels, path)


def read_specs(folder: Path) -> list[Spec]:
    """Every ``S*.md`` and ``TD-*.md`` spec of one phase folder, sorted by file name."""
    if not folder.is_dir():
        raise PublishError(f"no specs in {folder}")
    paths = sorted({*folder.glob("S*.md"), *folder.glob("TD-*.md")})
    specs = [_parse_spec(path) for path in paths]
    seen: dict[str, Path] = {}
    for spec in specs:
        if spec.id in seen:
            raise PublishError(f"{spec.path} and {seen[spec.id]} share the ID {spec.id}")
        seen[spec.id] = spec.path
    return specs


def fetch_issues(run: Runner) -> list[Issue]:
    """Every issue, open or closed (pull requests skipped), page by page until a page is empty."""
    issues: list[Issue] = []
    for page in range(1, MAX_PAGES + 1):
        raw = run(["api", f"repos/{{owner}}/{{repo}}/issues?state=all&per_page=100&page={page}"])
        try:
            items = json.loads(raw)
        except json.JSONDecodeError as exc:
            raise PublishError(f"page {page}: GitHub's answer is not JSON") from exc
        if not isinstance(items, list):
            raise PublishError(f"page {page}: GitHub's answer is not a list")
        if not items:
            return issues
        for item in items:
            if not isinstance(item, dict) or "number" not in item or "title" not in item:
                raise PublishError(f"page {page}: an item without number or title")
            if "pull_request" in item:
                continue
            issues.append(Issue(int(item["number"]), str(item["title"])))
    raise PublishError(f"more than {MAX_PAGES} pages of issues: stopped")


def plan(specs: Sequence[Spec], issues: Sequence[Issue]) -> Plan:
    by_id: dict[str, Issue] = {}
    for issue in sorted(issues, key=lambda i: i.number):
        ident = issue_id(issue.title)
        if ident is not None:
            by_id.setdefault(ident, issue)  # the oldest issue with the ID
    create = tuple(spec for spec in specs if spec.id not in by_id)
    skip = tuple((spec, by_id[spec.id]) for spec in specs if spec.id in by_id)
    return Plan(create, skip)


def apply(  # noqa: PLR0913 - the plan, the runner and the creation options
    work: Plan,
    run: Runner,
    milestone: str,
    *,
    not_authorised: bool,
    root: Path,
    out: Callable[[str], None],
) -> list[str]:
    """Create each missing issue; return what ``gh`` printed (the issue URLs)."""
    created: list[str] = []
    for spec in work.create:
        labels = [*spec.labels, NOT_AUTHORISED] if not_authorised else list(spec.labels)
        body = spec.path if spec.path.is_absolute() else root / spec.path
        url = run(
            [
                "issue",
                "create",
                "--title",
                spec.title,
                "--body-file",
                str(body),
                "--label",
                ",".join(labels),
                "--milestone",
                milestone,
            ]
        ).strip()
        out(f"created: {spec.id} {url}")
        created.append(url)
    return created


def _gh(args: Sequence[str]) -> str:
    # gh, an argument list, no shell (see the import's comment).
    done = subprocess.run(  # nosec B603 B607
        ["gh", *args],
        check=True,
        capture_output=True,
        text=True,
    )
    return done.stdout


def main(argv: Sequence[str] | None = None, run: Runner = _gh, root: Path | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0] if __doc__ else None)
    parser.add_argument("phase", type=int, choices=sorted(MILESTONES))
    parser.add_argument("--apply", action="store_true", help="create the missing issues")
    parser.add_argument(
        "--not-authorised", action="store_true", help=f"also add the {NOT_AUTHORISED} label"
    )
    args = parser.parse_args(argv)
    base = root if root is not None else Path(__file__).resolve().parents[2]
    folder = base / "docs" / "roadmap" / "issues" / f"phase-{args.phase:02d}"
    milestone = MILESTONES[args.phase]
    try:
        specs = read_specs(folder)
        work = plan(specs, fetch_issues(run))
    except (PublishError, subprocess.CalledProcessError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    for spec, issue in work.skip:
        print(f"skip (exists as #{issue.number}): {spec.id}")
    for spec, issue in work.mismatches():
        print(f"title differs: {spec.id} spec '{spec.title}' issue #{issue.number} '{issue.title}'")
    extra = f",{NOT_AUTHORISED}" if args.not_authorised else ""
    if not args.apply:
        for spec in work.create:
            labels = ",".join(spec.labels) + extra
            print(f"would create: {spec.title}  [labels: {labels}] [milestone: {milestone}]")
        print(f"dry run: {len(work.create)} to create; nothing created (use --apply)")
        return 0
    try:
        apply(work, run, milestone, not_authorised=args.not_authorised, root=base, out=print)
    except subprocess.CalledProcessError as exc:
        print(f"error: gh failed: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
