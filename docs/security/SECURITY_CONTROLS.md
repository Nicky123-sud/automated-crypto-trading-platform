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
| Password and TOTP, throttling without lockout (TD-03), rate limit, sessions, CSRF | FR-01, NFR-03 | **Built** (S2-03, TD-03); external review pending (A7, O7). Details in 5.1 |
| RBAC deny-by-default | FR-02 | **Built** (S2-04); external review pending (A7, O7). Details in 5.2 |
| WebAuthn step-up for Owner | FR-01 (Provisional), A39 | **Built** (S2-05): per-action step-up, several keys per user, revocation, recovery; simulated-authenticator tests. Physical-key verification before S6-02. Details in 5.3 |
| Hash-chained audit | FR-31 | **Built** (S2-06): `audit_chain` trigger on every insert, verifier `python -m tradeapi.audit.verify`; tamper, backfill and concurrency tests in `db/tests/test_audit_chain.py`. Limit: a superuser rewriting the whole chain and the head is not detected until head anchoring (S7-04) |
| 24-hour delay on risk increases | FR-32 | Planned S3-09 |
| IP-locked keys | NFR-04 | Planned S6-02 |
| Least-privilege IAM, Admin denied the exchange secret | NFR-03 | Terraform skeleton built; planned S6-02 |

### 5.1 Authentication controls (S2-03)

| Control | How | Evidence |
|---|---|---|
| Password hashing | Argon2id, RFC 9106 low-memory profile (64 MiB, 3 passes, 4 lanes), above the OWASP minimum; `tradeapi.auth.passwords.ARGON2_PROFILE` | `api/tests/auth/test_passwords.py` |
| Enumeration safety | An unknown email verifies a dummy hash; unknown email, disabled user and wrong password give byte-identical 401 responses; the throttle reads only HMACs, never whether the email exists, so an unknown email is throttled exactly like a registered one (same status, body and Argon2 work) | `test_unknown_disabled_and_wrong_password_are_byte_identical`, `test_an_unknown_email_is_throttled_the_same_way`, `test_unknown_and_registered_emails_get_identical_answers_and_work` |
| TOTP | RFC 6238, SHA-1, 6 digits, 30 s, +/-1 step; a code is accepted only for a step later than `totp_secrets.last_used_step` (claimed atomically), so it is never replayed | `test_totp.py` (RFC known answers), `test_a_replayed_code_is_refused` |
| TOTP secrets at rest | AES-256-GCM under `TOTP_KEK`, a fresh 96-bit nonce, the user id as associated data; a wrong key or a ciphertext moved to another user fails closed (401) | `test_crypto.py`, `test_a_secret_moved_to_another_user_fails`, `test_an_unreadable_totp_secret_fails_closed` |
| Throttling, no lockout (TD-03, owner decision 8 Dec 2026, 09:37 UTC; **replaces the S2-03 email-wide lockout**) | Nothing locks an account. From the append-only `login_attempts` (HMACs only): **pair** (email, address): after 5 failures in 15 min, `60 s x 2^(n-5)` capped at 1 h, from the last failure, for that pair only; a pair success clears it. **Address** across emails: after 20 failures in 15 min, the same progression, capped at 1 h. **Email** across addresses, only for clients **without** a valid device cookie: after 10 failures in 15 min, `2 s x 2^(n-10)` capped at 60 s. A failed TOTP code is a pair failure. A throttled attempt is refused before Argon2 with 429 `throttled` and `Retry-After`, is not recorded, and writes `auth.login.throttled` (scope, delay) plus a log line with the email and address HMACs only | `test_throttle_rules.py` (rules and properties), `api/tests/auth/test_no_lockout.py` (1,000 failures from many addresses do not stop the victim with a device cookie and delay them at most 60 s without one; one attacker address throttled; the pair delay grows and caps; unknown and registered emails identical; Redis down fails closed) |
| Device cookie (TD-03) | `__Host-device` (HttpOnly, Secure, SameSite=Strict, Path=/, no Domain, 30 days), set only after password **and** TOTP; an opaque 32-byte value stored only as its HMAC (`login_devices`, migration 0007, forced RLS on the user, no SELECT for `api_app`; checked by `auth_device_valid`). It authorises nothing: it only makes the holder's pair (email, device) instead of (email, address), so other people's failures, even from the same address, never delay the holder, while the holder's own failures still do. Revoked with the user's sessions (owner reset; S2-13a disabling) | `test_the_device_cookie_is_host_only_http_only_and_stored_as_an_hmac`, `test_another_users_device_cookie_does_not_exempt_anyone`, `db/tests/test_login_devices.py`, `test_reset_recovers_a_locked_out_owner` |
| Rate limit | Per client: 20 requests per minute per HMAC of the client address on every `/api/v1/auth` route (Redis fixed window). The client is the socket peer, unless the peer is in `TRUSTED_PROXIES` (TD-03; empty by default, compose: the web container's `/32` only): then it is the right-most `X-Forwarded-For` entry that is not a trusted proxy; a missing or malformed header falls back to the peer, and a header from any other peer is ignored. The web server overwrites `X-Forwarded-For` with its TCP peer and drops `Forwarded` and `X-Real-IP` (`web/forwarded-for.mjs`), because Next.js forwards the browser's values unchanged. There is no hard per-email limit (removed by TD-03 on 8 Dec 2026: it let anyone lock a known person out). Redis down gives 503 (fail closed). `GET /auth/session` is a signed-in read outside the limiter (TD-10) | `test_rate_limit_per_ip_on_every_auth_route`, `test_redis_down_fails_closed_and_other_routes_are_unaffected`, `api/tests/test_client_ip.py`, `api/tests/auth/test_client_rate_limits.py`, `web/src/server/forwarded-for.test.ts`, CI `web` step "Forwarded headers through the built server" |
| Sessions | 32-byte random token in a `__Host-` cookie (Secure, HttpOnly, SameSite=Strict, Path=/, no Domain); only its SHA-256 is stored; absolute lifetimes: pending 5 min, viewer 7 days, admin 12 h; rotated on login, account switch and context switch; never in a response body | `test_full_login_with_one_account`, `test_several_accounts_need_a_choice_and_the_switch_rotates` |
| Session lookup | RLS policy `session_by_hash`: a cookie finds exactly its own row; no SECURITY DEFINER read path (#115) | `db/tests/test_isolation.py` (hash tests) |
| CSRF | Double-submit `__Host-csrf` cookie and `X-CSRF-Token` header on every POST, compared in constant time before any database work | `test_csrf_is_checked_before_any_database_work` |
| Admin context | Needs a fresh TOTP and `platform_role` owner or admin; a refused role does not use up the code | `test_admin_context_needs_a_fresh_code_and_rotates` |
| Least privilege | Migration 0003 narrows `api_app`; auth audit only through `record_auth_event` (`auth.*` actions, platform rows) | `test_narrowed_grant_is_denied_to_api_app`, `test_record_auth_event_*` |
| No secrets in logs | Passwords, codes, tokens, cookies, emails and IPs are never logged or audited; the TOTP URI goes to the bootstrap terminal only | `test_every_auth_event_is_audited_without_secrets`; the CI `stack` step greps the API log |

Known limits (v1): a distributed attacker can make a victim **without** a device cookie wait up to 60 s per attempt (never longer, and never a lockout); a victim with a device cookie is not delayed. An attacker on the victim's own address (shared NAT) without the victim's device cookie only throttles their own pair. Distributed password guessing on one email is slowed to one attempt per 60 s across all addresses, and TOTP is still required. A lost authenticator or password is recovered with `bootstrap_owner --reset` ([RUNBOOK](../operations/RUNBOOK.md) section 6.2). Argon2 parameters are not upgraded on login (no UPDATE on `users`). `api_app` could set `revoked_at` back to NULL on a session it can already see by hash; the API never does.

### 5.2 Role-based access control (S2-04)

Every route declares exactly one of seven declarations with `requires(Declaration.X)` (`tradeapi.rbac`). App creation and start-up fail if a route has none, two different ones, or cannot carry one (deny by default). The session's current context counts, never the user's highest role: `account_*` routes need the viewer context, an active account on the session and a membership in it; `platform_*` routes need the admin context, so the admin context never reads account data. The account comes only from `sessions.active_account_id`. Membership and platform role are re-read on every request and again inside `account_tx` / `platform_tx`, which set `app.user_id` with `app.account_id` or `app.scope = 'platform'` (never both), so row-level security applies.

Permission matrix for the session's own account, generated from `tradeapi.rbac.matrix.MATRIX` (a test keeps this table and the code identical). For another account, every `account_*` case is 403 and no account data is returned. 401: no session of the kind the route reads; 403: signed in but not permitted.

<!-- rbac-matrix:start -->
| Declaration | anonymous | pending | account_viewer | account_owner | platform_admin | platform_owner |
|---|---|---|---|---|---|---|
| `public` | allow | allow | allow | allow | allow | allow |
| `pending` | 401 | allow | 401 | 401 | 401 | 401 |
| `session` | 401 | 401 | allow | allow | allow | allow |
| `account_viewer` | 401 | 401 | allow | allow | 403 | 403 |
| `account_owner` | 401 | 401 | 403 | allow | 403 | 403 |
| `platform_admin` | 401 | 401 | 403 | 403 | allow | allow |
| `platform_owner` | 401 | 401 | 403 | 403 | 403 | allow |
<!-- rbac-matrix:end -->

| Control | How | Evidence |
|---|---|---|
| Deny by default | `check_declarations` at app creation and in the lifespan | `api/tests/rbac/test_startup_check.py` |
| Matrix | Every route x six principals x own/other account over HTTP against the real database, plus the pure decision against the hand-written matrix | `api/tests/rbac/test_matrix.py`, `api/tests/rbac/test_roles.py` |
| No direct reads of `users` | Migration 0004 revokes `SELECT ON users FROM api_app`; `auth_user_by_email` (login only) and `auth_user_by_id` (signed-in user only, never `password_hash`) are SECURITY DEFINER with a fixed `search_path`, executable by `api_app` only | `db/tests/test_users_lookup.py` |

### 5.3 Hardware-key step-up (S2-05, A39)

There is no Owner session: every protected action carries its own WebAuthn assertion and a typed confirmation phrase (`tradeapi.owner`).

| Control | How | Evidence |
|---|---|---|
| Challenge binding | A challenge row binds user, session (token hash), account (NULL for per-user actions), purpose, action and `sha256` of the canonical payload, computed by the server at challenge time and again from the real request body | `test_another_actions_challenge_cannot_authorise_this_one`, `test_another_payload_cannot_use_this_challenge`, `test_a_challenge_from_another_session_is_refused`, `test_a_challenge_for_another_user_is_refused`, `test_a_challenge_for_another_account_is_refused` |
| Single use and expiry | 32 random bytes, at most 120 s (CHECK), consumed by one atomic UPDATE that also checks every binding; at most 10 open per user | `test_a_valid_step_up_authorises_the_action_once`, `test_an_expired_challenge_is_refused`, `db/tests/test_webauthn.py::test_two_concurrent_consumers_exactly_one_wins` |
| Verification | py_webauthn 3.0.1: origin (from settings only), RP ID hash, UP and **UV required**, signature; ES256 and EdDSA only; the sign count is checked after the signature, so only a genuine assertion is recorded as a regression (audited, key kept for review) | `test_assertion_checks_are_enforced` (8 cases), `test_a_lower_sign_count_is_refused_and_audited_but_the_key_stays` |
| Typed confirmation | Compared exactly before the challenge is touched; a wrong phrase changes nothing | `test_a_wrong_confirmation_changes_nothing` |
| Registration | First key: a fresh, replay-protected TOTP code. Each further key: a fresh TOTP code **and** a step-up with an existing key, bound to the new label; at most 10 active keys; label unique among active keys | `api/tests/owner/test_registration.py` |
| Revocation and recovery | Step-up bound to the key ID; the last active key cannot be revoked through the API (409); `bootstrap_owner webauthn-reset` revokes all keys with the owner connection (RUNBOOK 6.3) | `api/tests/owner/test_revoke_and_recovery.py` |
| Storage | Credential ID, COSE public key, sign count, label, AAGUID, transports, backup flags, timestamps. Never a private key, raw `clientDataJSON` or attestation object. RLS on `app.user_id`; `api_app` cannot change a public key, an ID or an owner, and cannot delete | `test_only_the_public_key_and_metadata_are_stored`, `db/tests/test_webauthn.py` |
| Logs and audit | `auth.stepup.ok` / `auth.stepup.failed` (reason code), registration, revocation, recovery and sign-count events, with the action, payload hash and a 12-character hash prefix of the credential ID; never the full ID, a challenge or an assertion | `test_registration_is_audited_without_the_credential_id`, `test_no_assertion_or_challenge_reaches_the_log` |
| Fail closed | Unconfigured relying party: 503; audit or database error: 500 and the whole step-up rolls back; production refuses an `http` origin, `localhost` RP ID or a foreign origin at start | `test_an_audit_failure_fails_the_step_up_closed`, `test_invalid_relying_party_settings_stop_the_api` |

Limits and residual risks: attestation `none` gives no proof of the authenticator model (the AAGUID is kept for review); the tests use a software authenticator with genuine signatures, so the physical-key check before production stays required (A39 item 6, S6-02); a user who loses every key needs the owner's database access to recover; the real Owner actions arrive with Phases 3, 4, 6 and 8 and each must call `step_up`.

### Residual risks (accepted, with limiting controls)

**R-1: a compromised API process can fetch the password hash for an email it already knows (TD-09, #142).** Migration 0004 grants `api_app` EXECUTE on `auth_user_by_email(text)`, which returns the user's Argon2id hash so that the API can verify a password at login; `api_app` also sets `app.user_id` itself. An attacker with full control of the API process can therefore call the function for any email they already know and take the hash offline.

- Why it cannot be removed now: the password is verified in the application (S2-03), so the application must read the hash. Removing the risk means moving verification into the database or into a separate auth service; that option is recorded, **not planned**.
- Limiting controls: no bulk read of `users` (0004 revoked `SELECT`; one email per call, no listing); Argon2id with the RFC 9106 low-memory profile makes offline guessing slow; login rate limits and throttling (S2-03, TD-03) limit online use; a stolen hash alone does not sign in, because TOTP is the second factor; owner and account-owner actions also need a per-action hardware-key step-up (S2-05, once merged).
- Review: the external security review (A7, O7) is asked to examine this risk explicitly before any real capital.

## 6. Repository settings (verified 3 Dec 2026 via the API)
- Ruleset "Protect main" (28615675): active, no bypass; deletion, non-fast-forward, linear history, pull request and required status checks.
- Merge: squash only; delete branch on merge on.
- Secret scanning, push protection, Dependabot alerts and security updates, private vulnerability reporting, and CodeQL default setup: all enabled.
- Not verifiable through the API: Actions fork-approval policy, allowed-actions list, collaborators, and the owner's hardware-key 2FA. The owner confirms these.
