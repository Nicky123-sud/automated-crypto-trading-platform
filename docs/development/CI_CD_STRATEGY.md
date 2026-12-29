# CI/CD strategy

## 1. Continuous integration (built, `.github/workflows/ci.yml`)
Triggered on pull requests and pushes to `main`.

| Job | Steps | Notes |
|---|---|---|
| `quality` | `uv sync --locked`; ruff lint and format; mypy strict; no-float check; pytest with coverage gates (tradecore 95%, capital ledger 95%); pnpm lock consistency | |
| `quality-services` | Backtest tests (95%) and risk service tests (80%) against TimescaleDB; feature tests (`ml`, 90%) | Split from `quality` so they run beside it (TD-58) |
| `quality-api` | API tests (90%) against TimescaleDB and Redis | As above |
| `security` | gitleaks (SHA-pinned hook); Bandit over `libs`, `api`, `.github/scripts`, `.github/zap`, `scripts`, `engine`, `risk/src`, `risk/e2e`, `backtest/src`, `ml/src`, `db`, `spikes` and `tests/chaos` (TD-73), other tests excluded (TD-27; one judged point in a frozen migration is in `.github/bandit-baseline.json`; any `# nosec` names its rule and gives a reason); pip-audit on locked deps; Semgrep CE (`p/python`, `p/secrets`, pinned, isolated) | Semgrep runs outside project deps because its own pins carry CVEs (S1-03) |
| `database` | TimescaleDB service container; migrations up, down, up; grant and halt-guard tests | Throwaway credentials, job-scoped |
| `stack` | Compose up with health checks; halt survives a database restart; guard refuses a live config through the real entrypoint; M18 entry-path trace in the pinned Freqtrade image | |
| `practice-e2e` | The practice loop with the real dry-run bot on a made-up market, with the dashboard's screens compared by Playwright (#335 Part A). Artifact `practice-screens` | No exchange and no key |
| `terraform` | `fmt -check`, `init -backend=false -lockfile=readonly`, `validate` in the pinned image; Checkov 3.4.14 | **Never** `plan` against real accounts or `apply` |
| `governance-checks` | Fails unless every job above succeeded; then `governance_check.py` | **The required status check** in ruleset 28615675 |

Other workflows:
- `automerge-policy` (A73) says whether a PR may use GitHub auto-merge, and fails when auto-merge is on for one that may not. Read permission only; the list is read from `main`.
- `evidence-candles` (on `main`) produces S1-08 evidence.
- `evidence-recorder` and `evidence-spikes` run from evidence branches for S1-09 and S1-11.
- CodeQL default setup is managed by GitHub (enabled 3 Dec 2026).

## 2. CI rules
- Actions and hooks are SHA-pinned; images are pinned by digest; `permissions: contents: read` unless a job needs more.
- Never `pull_request_target`. Never expose secrets to fork PRs. No exchange keys in Actions secrets.
- A new job that guards safety must be added to `governance-checks.needs`.
- Never weaken, skip or remove a required check. Report a red check; never hide it.
- `--locked` everywhere: CI fails if a lock file is stale.

## 3. Planned extensions
| Phase | Job | Issue |
|---|---|---|
| 2 | `web`, `e2e`, `images` (Trivy), `dast` (ZAP) | S2-11: **active** since 25 Dec 2026 (PR #181). `e2e` runs as parts side by side, each on its own stack: `chromium`, `matrix` (pictures and accessibility, TD-63), `firefox`, and three for the security-key tests (TD-59). The `web` job proves that together they hold every browser test once |
| 2 | OpenAPI and web-client staleness checks | S2-08, S2-09 |
| 4 | `adversarial`; risk-service coverage gate | S4-14, S4-02 |
| 6 | `deploy` (manual, GitHub environment with the owner as required reviewer, OIDC to SSM; guard runs before start) | S6-02 |
| 7 | Nightly audit-chain verification; IAM policy tests | S7-04, S7-03 |

## 4. Continuous delivery (Phase 6, not authorised yet)
- No deployment exists. Nothing is applied to AWS until the owner approves spend in writing (S6-01).
- Deploys are manual, owner-approved runs, never automatic on merge. Images are built in CI, scanned, then pulled by the instance via SSM.
- Rollback: redeploy the previous image digest; database changes roll back only through tested downgrades or a restore.
- Live trading is never deployed by CI. The live path exists only behind the owner-merged approval mechanism (S8-03).
