# Tooling inventory (Phase 0, Assignment E)

Status: **Provisional** until the owner approves this file. Nothing listed here has been installed in the repository yet. Exact versions are **not** recorded on purpose: each tool is pinned when it is first installed (S1-02), from its lock file or a pinned CI action SHA, and the version is then written into this table. No version number below is a claim about what is installed.

Rule (CLAUDE.md): no package, skill, MCP server or extension outside this list is installed without an entry here and the owner's approval. Sources must be the official project or registry.

## Runtime and build

| Tool | Purpose | Source | Status | Notes |
|---|---|---|---|---|
| Python 3.12 | All backend services | python.org / official Docker image | Approved (A16) | |
| uv | Python dependency locking (`uv.lock`) | astral.sh | Provisional | NFR-10, S1-02 |
| Node.js LTS + pnpm | Dashboard (`pnpm-lock.yaml`) | nodejs.org, pnpm.io | Provisional | Not used until Sprint 2 |
| Docker + Compose | Local stack | docker.com | Provisional | S1-04 |
| Freqtrade (one pinned release, dry-run only) | Execution engine | github.com/freqtrade | Provisional (ADR-001) | GPL-3.0; private use |
| PostgreSQL + TimescaleDB | Candles, ledger, audit | timescale official image | Provisional (P16) | Not RDS: TimescaleDB is not an RDS for PostgreSQL extension |
| Redis | Live prices, pub/sub | official image | Provisional | |
| Alembic | Migrations | PyPI | Provisional | S1-05 |
| Terraform | Infrastructure as code (validate only) | hashicorp | Provisional | S1-12; nothing applied |

## Quality

| Tool | Purpose | Status |
|---|---|---|
| ruff | Lint and format | Provisional |
| mypy (strict) | Type checking | Provisional |
| pytest, pytest-cov, hypothesis | Tests, coverage gates, property tests | Provisional |
| pre-commit | Local hooks (ruff, mypy, gitleaks) | Provisional |
| Playwright | Dashboard end-to-end tests | Provisional, Sprint 2 |

## Security (NEW-5 independent verification)

| Tool | Purpose | Status | Note on GitHub Free |
|---|---|---|---|
| gitleaks | Secret scanning in pre-commit and CI | Provisional | Replaces push protection, which a private Free repo lacks |
| Semgrep CE | Static analysis (SAST) | Provisional (P15) | Replaces CodeQL (unavailable on private Free repos) |
| Bandit | Python security lint | Provisional | |
| pip-audit, pnpm audit | Dependency vulnerabilities | Provisional | |
| Trivy | Container image scan | Provisional | |
| Checkov | Terraform/IaC scan | Provisional | |
| OWASP ZAP | Dashboard DAST | Provisional, Sprint 2+ | |
| Dependabot alerts and version updates | Dependency alerts | Owner to enable in repo settings | Alerts are available on Free; could not confirm state from this session |

## GitHub

| Item | Status |
|---|---|
| GitHub Actions | Available on Free (private repos have a monthly minutes quota) |
| Branch protection / rulesets on private repo | **Not available on Free** (API returned "Upgrade to GitHub Pro"). Decision A12: process controls |
| CODEOWNERS | Advisory only on Free |

## Excluded or deferred

- CodeQL: unavailable for a private personal repo on Free.
- Any third-party Claude Code skills, MCP servers or VS Code extensions beyond the official Python, Ruff and Docker extensions: none approved.
- NautilusTrader, Hummingbot: deferred (ADR-001, ADR-005, ADR-006).
