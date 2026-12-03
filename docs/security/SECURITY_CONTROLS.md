# Security controls and testing

Four independent layers (blueprint A4); none relies only on the AI that wrote the code.

## 1. Automated scanners (fail the build)

| Tool | What it checks | Where | State |
|---|---|---|---|
| gitleaks v8.30.0 (SHA-pinned hook) | Secrets in files and commits | pre-commit; CI `security` | **Active** |
| GitHub secret scanning and push protection | Provider secrets, blocks pushes | GitHub | **Enabled 3 Dec 2026** |
| `governance_check.py` | Forbidden file names, secret patterns, `dry_run` false outside tests and docs, required docs, broken relative Markdown links | CI `governance-checks`; pre-commit | **Active** |
| Ruff (incl. `S` rules), mypy strict | Lint, types, insecure patterns | CI `quality`; pre-commit | **Active** |
| No-float check | Floats in financial code | CI `quality`; pre-commit | **Active** |
| Bandit | Python security lint | CI `security` | **Active** |
| Semgrep CE (`p/python`, `p/secrets`) | SAST, isolated tool environment | CI `security` | **Active**; registry rules not version-pinned (known limitation) |
| CodeQL default setup | SAST (Python, Actions) | GitHub | **Enabled 3 Dec 2026**; first run 47030380371 raised 2 alerts, tracked in #29 |
| pip-audit | Known vulnerabilities in locked deps | CI `security` | **Active** |
| Dependabot alerts and security updates | Dependency advisories | GitHub | **Enabled 3 Dec 2026** |
| Checkov 3.4.14 | Terraform misconfiguration | CI `terraform` | **Active** (38 passed, 0 failed) |
| Trivy | Container images | CI `images` | Planned S2-11 |
| pnpm audit | Web dependencies | CI `web` | Planned S2-11 |
| OWASP ZAP baseline | Dashboard DAST | CI `dast` | Planned S2-11 |

The S1-03 canary PR #15 proved that the pipeline fails on vulnerable code: Ruff and Bandit caught it. gitleaks did **not** flag a generic fake key; Ruff S105 and the governance check did.

## 2. Human review
- External independent reviewer for risk, execution, key and auth code before real capital (O7, S7-06). **Open.**
- The owner approves and merges every PR (A23), with a detailed review for engine, risk, capital, exchange, security, credential, deployment and financial-calculation changes.

## 3. Adversarial tests
A separate suite with stated attacker goals (S4-14), extended in S5-07, S8-03 and S9-01.

## 4. External penetration test
Before Gate G3 (O8, S7-07). **Open.**

## 5. Application controls (summary)

| Control | Requirement | State |
|---|---|---|
| Risk ceilings in code | A3–A5 | **Built** |
| Persistent halt, app cannot clear | NEW-7 | **Built** (schema); API planned S4-07 |
| Live mode refused | A2, A8 | **Built** (guard) |
| Key permission checker | FR-04 | **Built** |
| Append-only ledger and audit grants | FR-31 | **Built** |
| Password and TOTP, lockout, rate limit | FR-01 | Planned S2-03 |
| RBAC deny-by-default | FR-02 | Planned S2-04 |
| WebAuthn step-up for Owner | FR-01 (Provisional) | Planned S2-05 |
| Hash-chained audit | FR-31 | Planned S2-06 |
| 24-hour delay on risk increases | FR-32 | Planned S3-09 |
| IP-locked keys | NFR-04 | Planned S6-02 |
| Least-privilege IAM, Admin denied the exchange secret | NFR-03 | Terraform skeleton built; planned S6-02 |

## 6. Repository settings (verified 3 Dec 2026 via the API)
- Ruleset "Protect main" (28615675): active, no bypass; deletion, non-fast-forward, linear history, pull request and required status checks.
- Merge: squash only; delete branch on merge on.
- Secret scanning, push protection, Dependabot alerts and security updates, private vulnerability reporting, and CodeQL default setup: all enabled.
- Not verifiable through the API: Actions fork-approval policy, allowed-actions list, collaborators, and the owner's hardware-key 2FA. The owner confirms these.
