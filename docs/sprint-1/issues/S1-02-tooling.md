# [S1-02] Python and web tooling with pinned dependencies and secret scanning

Labels: `priority:critical`, `type:feature`, `area:devops`. Milestone: Phase 1: Foundation and financial core. Status: **draft, not created**.

## 1. Objective
Set up reproducible tooling so every later task builds on locked dependencies, strict types and a local secret block.

## 2. Background
NFR-10 and CLAUDE.md require pinned dependencies. GitHub secret-scanning push protection is unavailable on Free, so gitleaks in pre-commit is the first line.

## 3. Requirements
- uv workspace with Python 3.12 and `uv.lock`
- pnpm workspace skeleton with `pnpm-lock.yaml` (no app yet)
- ruff and mypy strict configured
- pre-commit with ruff, mypy and gitleaks
- Versions recorded in docs/tooling-inventory.md

## 4. Files or modules likely affected
- pyproject.toml
- uv.lock
- package.json
- pnpm-lock.yaml
- .pre-commit-config.yaml
- docs/tooling-inventory.md

## 5. Dependencies
S1-01

## 6. Security considerations
No production credentials, no live venue, no AWS apply. Testnet keys and public data only. Secrets never enter the repo, logs or CI output.

## 7. Implementation instructions
- Install only tools listed in docs/tooling-inventory.md
- Use a planted fake key such as an AWS example key pattern, never a real one
- Follow CLAUDE.md: branch, draft PR with the template, progress-register entry.

## 8. Testing requirements
Run pre-commit on all files; attempt a commit with a planted fake key.

## 9. Acceptance criteria
- `uv sync --locked` and `pnpm install --frozen-lockfile` succeed from a clean clone
- ruff and mypy strict pass
- The fake-key commit is blocked by gitleaks

## 10. Required evidence of completion
Command output of the blocked commit and the clean install. Recorded in docs/progress-register.md. Generated code alone is not evidence.

## 11. Out of scope
CI (S1-03). Application code.

## 12. Related requirements and ADRs
NFR-10, NEW-5, NEW-6

## 13. Priority and complexity
Priority: critical. Complexity: M.
