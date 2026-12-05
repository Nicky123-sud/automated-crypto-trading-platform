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
| Password and TOTP, lockout, rate limit, sessions, CSRF | FR-01, NFR-03 | **Built** (S2-03); external review pending (A7, O7). Details in 5.1 |
| RBAC deny-by-default | FR-02 | Planned S2-04 |
| WebAuthn step-up for Owner | FR-01 (Provisional) | Planned S2-05 |
| Hash-chained audit | FR-31 | Planned S2-06 |
| 24-hour delay on risk increases | FR-32 | Planned S3-09 |
| IP-locked keys | NFR-04 | Planned S6-02 |
| Least-privilege IAM, Admin denied the exchange secret | NFR-03 | Terraform skeleton built; planned S6-02 |

### 5.1 Authentication controls (S2-03)

| Control | How | Evidence |
|---|---|---|
| Password hashing | Argon2id, RFC 9106 low-memory profile (64 MiB, 3 passes, 4 lanes), above the OWASP minimum; `tradeapi.auth.passwords.ARGON2_PROFILE` | `api/tests/auth/test_passwords.py` |
| Enumeration safety | An unknown email verifies a dummy hash; unknown email, disabled user and wrong password give byte-identical 401 responses; lockout is keyed on the email HMAC, so unknown emails lock too | `test_unknown_disabled_and_wrong_password_are_byte_identical`, `test_an_unknown_email_locks_the_same_way` |
| TOTP | RFC 6238, SHA-1, 6 digits, 30 s, +/-1 step; a code is accepted only for a step later than `totp_secrets.last_used_step` (claimed atomically), so it is never replayed | `test_totp.py` (RFC known answers), `test_a_replayed_code_is_refused` |
| TOTP secrets at rest | AES-256-GCM under `TOTP_KEK`, a fresh 96-bit nonce, the user id as associated data; a wrong key or a ciphertext moved to another user fails closed (401) | `test_crypto.py`, `test_a_secret_moved_to_another_user_fails`, `test_an_unreadable_totp_secret_fails_closed` |
| Lockout | 5 failures in 15 min lock the email for 15 min, doubling for each further lockout in 24 h, capped at 4 h; TOTP failures count; computed from the append-only `login_attempts` | `test_lockout_rules.py`, `test_the_sixth_wrong_password_in_fifteen_minutes_is_locked` |
| Rate limit | 20 requests per minute per HMAC of the socket peer on every `/api/v1/auth` route (Redis fixed window); Redis down gives 503 (fail closed); `X-Forwarded-For` is not trusted in v1 | `test_rate_limit_per_ip_on_every_auth_route`, `test_redis_down_fails_closed_and_other_routes_are_unaffected` |
| Sessions | 32-byte random token in a `__Host-` cookie (Secure, HttpOnly, SameSite=Strict, Path=/, no Domain); only its SHA-256 is stored; absolute lifetimes: pending 5 min, viewer 7 days, admin 12 h; rotated on login, account switch and context switch; never in a response body | `test_full_login_with_one_account`, `test_several_accounts_need_a_choice_and_the_switch_rotates` |
| Session lookup | RLS policy `session_by_hash`: a cookie finds exactly its own row; no SECURITY DEFINER read path (#115) | `db/tests/test_isolation.py` (hash tests) |
| CSRF | Double-submit `__Host-csrf` cookie and `X-CSRF-Token` header on every POST, compared in constant time before any database work | `test_csrf_is_checked_before_any_database_work` |
| Admin context | Needs a fresh TOTP and `platform_role` owner or admin; a refused role does not use up the code | `test_admin_context_needs_a_fresh_code_and_rotates` |
| Least privilege | Migration 0003 narrows `api_app`; auth audit only through `record_auth_event` (`auth.*` actions, platform rows) | `test_narrowed_grant_is_denied_to_api_app`, `test_record_auth_event_*` |
| No secrets in logs | Passwords, codes, tokens, cookies, emails and IPs are never logged or audited; the TOTP URI goes to the bootstrap terminal only | `test_every_auth_event_is_audited_without_secrets`; the CI `stack` step greps the API log |

Known limits (v1): a distributed attacker can keep an email locked out, because lockout is per email; the owner recovers with `bootstrap_owner --reset` ([RUNBOOK](../operations/RUNBOOK.md) section 6.2). Argon2 parameters are not upgraded on login (no UPDATE on `users`). `api_app` could set `revoked_at` back to NULL on a session it can already see by hash; the API never does.

## 6. Repository settings (verified 3 Dec 2026 via the API)
- Ruleset "Protect main" (28615675): active, no bypass; deletion, non-fast-forward, linear history, pull request and required status checks.
- Merge: squash only; delete branch on merge on.
- Secret scanning, push protection, Dependabot alerts and security updates, private vulnerability reporting, and CodeQL default setup: all enabled.
- Not verifiable through the API: Actions fork-approval policy, allowed-actions list, collaborators, and the owner's hardware-key 2FA. The owner confirms these.
