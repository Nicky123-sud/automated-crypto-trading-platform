# [S1-03] CI pipeline with tests, coverage gates and security scans

Labels: `priority:critical`, `type:security`, `area:devops`. Milestone: Phase 1: Foundation and financial core. Status: **draft, not created**.

## 1. Objective
Every pull request runs lint, types, tests, coverage gates and independent security scanners, and a deliberately vulnerable branch fails.

## 2. Background
The repository is public, so CodeQL is available free and the original S1-03 scanner list stands (P15). New checks are added to the "Protect main" ruleset as required checks once they are green.

## 3. Requirements
- GitHub Actions workflow on pull_request
- ruff, mypy, pytest with coverage gates (risk 80%, financial calculations 95%)
- CodeQL, Semgrep CE, Bandit, gitleaks, pip-audit, Trivy, Checkov
- No `pull_request_target`; fork PRs run with a read-only token and no secrets
- Actions pinned by commit SHA; least-privilege `permissions:`
- No scan suppressed without a written, reviewed reason in the repo

## 4. Files or modules likely affected
- .github/workflows/ci.yml
- .semgrep/ (if custom rules)

## 5. Dependencies
S1-02

## 6. Security considerations
No production credentials, no live venue, no AWS apply. Testnet keys and public data only. Secrets never enter the repo, logs or CI output.

## 7. Implementation instructions
- Use only official actions or run the tools directly
- Create a throwaway branch with a known-vulnerable snippet and a fake secret to prove failure; do not merge it
- Follow CLAUDE.md: branch, draft PR with the template, progress-register entry.

## 8. Testing requirements
One green run on a clean PR, one red run on the vulnerable branch.

## 9. Acceptance criteria
- All listed scanners run on every PR
- The vulnerable branch fails on at least Semgrep or Bandit, and on gitleaks
- Coverage gate fails when coverage drops below threshold

## 10. Required evidence of completion
Links to the green run and the failing run. Recorded in docs/progress-register.md. Generated code alone is not evidence.

## 11. Out of scope
Deployment jobs.

## 12. Related requirements and ADRs
NEW-5, NFR-03, NFR-10, P15

## 13. Priority and complexity
Priority: critical. Complexity: M.
