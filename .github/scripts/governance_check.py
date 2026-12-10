"""Phase 0 governance check: stdlib only, no third-party code.

Fails if a tracked file looks like a secret or env file, if file contents match
common credential patterns, if a non-documentation file enables live trading,
or if a required planning document is missing. This is a stop-gap until the
full scanner suite (gitleaks, Semgrep, Bandit, CodeQL ...) lands in S1-03.
"""

from __future__ import annotations

import posixpath
import re

# Bandit B404/B603/B607: subprocess runs a fixed argv (`git ls-files -z`), no user input.
import subprocess  # nosec B404
import sys
from pathlib import Path, PurePosixPath

REQUIRED = [
    "CLAUDE.md",
    "SECURITY.md",
    "docs/README.md",
    "docs/decision-register.md",
    "docs/progress-register.md",
    "docs/phase-0-readiness-report.md",
    "docs/source/2026-11-01-sdlc-project-document.docx",
    "docs/blueprint/engineering-blueprint.md",
    "docs/project/PROJECT_MASTER_SPECIFICATION.md",
    "docs/project/ACCEPTANCE_CRITERIA.md",
    "docs/roadmap/COMPLETE_DEVELOPMENT_ROADMAP.md",
    "docs/security/THREAT_MODEL.md",
    "docs/governance/CLAUDE_CODE_CONSTITUTION.md",
    "docs/governance/MERGE_POLICY.md",
    "docs/governance/MERGE_LOG.md",
    ".github/pull_request_template.md",
]
# Relative Markdown links must resolve to a tracked file or directory. The source conversion and the
# blueprint export are historical copies that must not be edited, so they are not link-checked.
LINK_CHECK_EXEMPT = ("docs/source/", "docs/blueprint/")
MD_LINK = re.compile(r"\[[^\]\n]*\]\(([^)\s]+)(?:\s+\"[^\"]*\")?\)")
FENCED_CODE = re.compile(r"```.*?```", re.DOTALL)
INLINE_CODE = re.compile(r"`[^`\n]*`")
FORBIDDEN_NAMES = re.compile(
    r"(^|/)(\.env(\..*)?|.*\.pem|.*\.key|.*\.p12|.*\.pfx|id_rsa.*|id_ed25519.*|credentials(\.json)?|.*secret.*\.(json|ya?ml|txt))$",
    re.IGNORECASE,
)
ALLOWED_NAMES = {".env.example"}
# S3-10 (A32): research output (results, trained models, tuned parameters) lives in the private
# research store (backtest.store), never in this public repository.
RESEARCH_OUTPUT = re.compile(r"(^|/)(results|models)/|\.params\.json$", re.IGNORECASE)
# Bandit B105: the strings below are detection regexes, not secrets. The table is named without
# "secret" so CodeQL does not treat the printed labels as sensitive data (issue #29).
LEAK_DETECTORS = {  # nosec B105
    "aws_access_key": r"(A3T[A-Z0-9]|AKIA|ASIA|AGPA|AIDA|AROA)[A-Z0-9]{16}",
    "private_key": r"-----BEGIN [A-Z ]*PRIVATE KEY",
    "github_token": r"gh[pousr]_[A-Za-z0-9]{30,}",
    "slack_token": r"xox[abpr]-[A-Za-z0-9-]{10,}",
    "telegram_bot_token": r"\b\d{8,10}:[A-Za-z0-9_-]{35}\b",
    "assigned_secret": (
        r"(?i)(api[_-]?key|api[_-]?secret|secret[_-]?key|password|passwd|token)"
        r"\s*[:=]\s*[\"']?[A-Za-z0-9/+_\-]{16,}"
    ),
}
LIVE_MODE = re.compile(r"""["']?dry_run["']?\s*[:=]\s*(false|False|0)\b""")


def tracked_files() -> list[str]:
    out = subprocess.check_output(["git", "ls-files", "-z"])  # nosec B603 B607
    return [p for p in out.decode().split("\0") if p]


def broken_links(path: str, text: str, files: set[str], dirs: set[str]) -> list[str]:
    """Return one problem per relative Markdown link in ``text`` that points at nothing tracked."""
    problems: list[str] = []
    prose = INLINE_CODE.sub("", FENCED_CODE.sub("", text))
    base = PurePosixPath(path).parent
    for target in MD_LINK.findall(prose):
        if target.startswith(("http://", "https://", "mailto:", "#")):
            continue
        rel = target.split("#", 1)[0]
        if not rel:
            continue
        resolved = posixpath.normpath(str(base / rel))
        if resolved not in files and resolved.rstrip("/") not in dirs:
            problems.append(f"broken link in {path}: {target}")
    return problems


def main() -> int:
    problems: list[str] = []
    files = tracked_files()
    file_set = set(files)
    dir_set = {str(parent) for f in files for parent in PurePosixPath(f).parents}
    for req in REQUIRED:
        if req not in files:
            problems.append(f"missing required file: {req}")
    for path in files:
        name = Path(path).name
        if FORBIDDEN_NAMES.search(path) and name not in ALLOWED_NAMES:
            problems.append(f"forbidden file name tracked: {path}")
        if RESEARCH_OUTPUT.search(path):
            problems.append(f"research output tracked (keep it in the research store, A32): {path}")
        if path.endswith((".docx", ".png", ".jpg", ".jpeg", ".gif", ".pdf")):
            continue
        try:
            text = Path(path).read_text(encoding="utf-8", errors="replace")
        except OSError as exc:
            problems.append(f"cannot read {path}: {exc}")
            continue
        for label, pattern in LEAK_DETECTORS.items():
            if re.search(pattern, text):
                problems.append(f"possible {label} in {path}")
        # Tests deliberately build live configs to prove they are refused; docs describe the rule.
        is_test = "/tests/" in f"/{path}"
        if not path.endswith(".md") and not is_test and LIVE_MODE.search(text):
            problems.append(f"live mode (dry_run false) in {path}")
        if path.endswith(".md") and not path.startswith(LINK_CHECK_EXEMPT):
            problems.extend(broken_links(path, text, file_set, dir_set))
    for p in problems:
        print(f"::error::{p}")
    print(f"checked {len(files)} tracked files; {len(problems)} problem(s)")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
