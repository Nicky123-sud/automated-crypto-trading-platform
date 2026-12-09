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
| Trivy | Container images | CI `images` | Planned S2-11. TD-14 (9 Dec 2026): the web runtime image no longer ships npm, npx or corepack (the `stack` job fails if they return), which removes the 35 findings in npm's bundled packages. The 12 remaining findings (Debian 13.8 `openssl`, `libssl3t64`, `openssl-provider-legacy`, `libzstd1`; 7 in the api image, 5 in the web image) have Debian fixes, but no newer official base image yet: OWNER DECISION REQUIRED (see PR). Nothing is suppressed |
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
| Invite-only onboarding and user administration | NEW-8, FR-01, FR-02, ADR-012 | **Built, API only** (S2-13a; screens S2-13b): invitations, acceptance, viewer grants, disable and enable with step-up; every write through a `SECURITY DEFINER` function (migration 0008). Details in 5.4 |
| Personal-data erasure by crypto-shredding | A48, Kenya DPA 2019 (via O22), FR-31 | **Built** (TD-07): per-user data keys wrapped by `PII_KEK`, email and account names sealed, blind index for login, erasure endpoint with step-up and idempotency, `erasure_ledger` re-applied after a restore, audit-details guard. Details in 5.5 |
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
| IPv6 grouping (TD-12) | Before the client address is hashed for the per-address limit and the (email, address) pair, an IPv6 address is reduced to its /64 (`client_ip.bucket`); IPv4, including IPv4-mapped IPv6, stays exact. A client stepping through its /64 stays one client. Over-grouping can share a delay between neighbours on one IPv6 network: a nuisance, never a bypass or a lockout | `test_bucket_*` and `test_every_address_of_a_64_shares_one_bucket` (property), `test_two_addresses_in_one_ipv6_64_share_the_pair_counter`, `test_another_ipv6_64_has_its_own_counter`, `test_ipv4_mapped_ipv6_is_the_same_client_as_its_ipv4` |
| Pending TOTP session (TD-12) | After 5 wrong codes from the session's own pair (email with device cookie, else email with address) since a `pending_totp` session began, that session is revoked and the password is needed again (itself throttled). Counted from `login_attempts` (no new column; the start is `expires_at` minus the fixed 5-minute lifetime). A right code on the fifth try still succeeds; a revoked session then answers exactly as an expired one (401 `unauthorized`, same body and headers). Only the pair counts, never the email alone, so failures from anywhere else cannot end another person's pending session (A49) | `test_five_wrong_codes_end_the_pending_session`, `test_a_right_code_on_the_fifth_try_still_succeeds`, `test_a_revoked_pending_session_answers_exactly_as_an_expired_one`, `test_other_peoples_failures_never_end_a_*` (with and without a device cookie, 1,000 and 100 failures) |
| Audit-row cap (TD-12) | `auth.login.throttled` and `auth.invitation.refused` are written at most once per (scope, subject) per 15 minutes (`audit_cap`, Redis); the next row's `suppressed` (present only when some were) gives how many were counted but not written. The throttle, the refusals and every response are unchanged. Subjects: throttling by its scope (pair, address or email HMAC); invitation refusals by the client address under **one** scope for every reason, so whether a row is written never depends on the reason (A50). Redis keys carry a tag keyed with a random per-process key that is never stored, never an email, address or their HMACs (TD-07). If Redis fails the row is written: an audit row is never lost to the cap | `test_a_thousand_throttled_requests_write_one_audit_row`, `test_a_thousand_refused_invitations_from_one_address_write_one_audit_row`, `test_the_cap_is_per_subject`, `test_audit_details_and_redis_keys_carry_no_raw_or_blind_index_value`, `test_redis_failure_writes_the_row` |
| Rate limit | Per client: 20 requests per minute per HMAC of the client address on every `/api/v1/auth` route (Redis fixed window). The client is the socket peer, unless the peer is in `TRUSTED_PROXIES` (TD-03; empty by default, compose: the web container's `/32` only): then it is the right-most `X-Forwarded-For` entry that is not a trusted proxy; a missing or malformed header falls back to the peer, and a header from any other peer is ignored. The web server overwrites `X-Forwarded-For` with its TCP peer and drops `Forwarded` and `X-Real-IP` (`web/forwarded-for.mjs`), because Next.js forwards the browser's values unchanged. There is no hard per-email limit (removed by TD-03 on 8 Dec 2026: it let anyone lock a known person out). Redis down gives 503 (fail closed). `GET /auth/session` is a signed-in read outside the limiter (TD-10) | `test_rate_limit_per_ip_on_every_auth_route`, `test_redis_down_fails_closed_and_other_routes_are_unaffected`, `api/tests/test_client_ip.py`, `api/tests/auth/test_client_rate_limits.py`, `web/src/server/forwarded-for.test.ts`, CI `web` step "Forwarded headers through the built server" |
| Sessions | 32-byte random token in a `__Host-` cookie (Secure, HttpOnly, SameSite=Strict, Path=/, no Domain); only its SHA-256 is stored; absolute lifetimes: pending 5 min, viewer 7 days, admin 12 h; rotated on login, account switch and context switch; never in a response body | `test_full_login_with_one_account`, `test_several_accounts_need_a_choice_and_the_switch_rotates` |
| Session lookup | RLS policy `session_by_hash`: a cookie finds exactly its own row; no SECURITY DEFINER read path (#115) | `db/tests/test_isolation.py` (hash tests) |
| CSRF | Double-submit `__Host-csrf` cookie and `X-CSRF-Token` header on every POST, compared in constant time before any database work | `test_csrf_is_checked_before_any_database_work` |
| Admin context | Needs a fresh TOTP and `platform_role` owner or admin; a refused role does not use up the code | `test_admin_context_needs_a_fresh_code_and_rotates` |
| Least privilege | Migration 0003 narrows `api_app`; auth audit only through `record_auth_event` (`auth.*` actions, platform rows) | `test_narrowed_grant_is_denied_to_api_app`, `test_record_auth_event_*` |
| No secrets in logs | Passwords, codes, tokens, cookies, emails and IPs are never logged or audited; the TOTP URI goes to the bootstrap terminal only | `test_every_auth_event_is_audited_without_secrets`; the CI `stack` step greps the API log |

Known limits (v1): a distributed attacker can make a victim **without** a device cookie wait up to 60 s per attempt (never longer, and never a lockout); a victim with a device cookie is not delayed. An attacker on the victim's own address (shared NAT) without the victim's device cookie only throttles their own pair. Distributed password guessing on one email is slowed to one attempt per 60 s across all addresses, and TOTP is still required. A lost authenticator or password is recovered with `bootstrap_owner --reset` ([RUNBOOK](../operations/RUNBOOK.md) section 6.2). Argon2 parameters are not upgraded on login (no UPDATE on `users`). `api_app` could set `revoked_at` back to NULL on a session it can already see by hash; the API never does. TD-12 limits: the audit cap's tag key is per process, so a restart opens a new window early (at most one extra row per subject, never a lost one) and, with several API processes, the cap applies per process; a suppressed count waits up to 7 days for the subject's next row; the reasons of suppressed invitation refusals are not kept, only their number.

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

### 5.4 Invitations and user administration (S2-13a, ADR-012)

| Control | Implementation | Evidence |
|---|---|---|
| Invite-only | No sign-up route. `POST /api/v1/platform/invitations` needs the platform owner (admin context) and a step-up (`platform.invite`, bound to the email and the account name); invitations are for new account owners only | `test_the_invitation_needs_the_platform_owners_step_up`, `test_a_step_up_for_one_email_cannot_invite_another`, RBAC matrix |
| Token | 256-bit from `secrets`, answered once (`Cache-Control: no-store`), stored only as an HMAC under `AUTH_HMAC_KEY` (purpose `invitation`); the email only as its HMAC; 72-hour expiry set by the database; single use: the acceptance locks the row (`FOR UPDATE`) and marks it used in the same transaction that creates the user | `db/tests/test_invitations.py::test_two_concurrent_acceptances_of_one_token_give_exactly_one_user`, `test_an_invitation_expires_after_72_hours_and_is_for_an_account_owner` |
| Acceptance | Token, the invited email (its HMAC must match) and a password (12 to 1,024 characters, Argon2id). Creates the user, a new **halted** account, the `account_owner` membership and a sealed TOTP secret. Unknown, used, expired, tampered token, another email or an email in use: one 400 `invalid_invitation` with **byte-identical body and headers**, after the **same work** (one Argon2 hash and one TOTP sealing before the database answers; owner decision, 8 Dec 2026, 09:37 UTC); nothing created; audited with the true reason. The `/auth` per-client rate limit applies (503 if Redis is down). The user then signs in with password and TOTP (proving the enrolment) and registers a first hardware key (5.3) | `test_an_invited_user_signs_in_and_sees_only_their_own_new_halted_account`, `test_a_reused_token_is_refused_and_audited`, `test_an_expired_token_is_refused_and_audited`, `test_a_tampered_token_or_another_email_is_refused_with_the_same_answer`, `test_every_acceptance_refusal_is_byte_identical_and_does_the_same_work` |
| Disabling | `PATCH /api/v1/platform/users/{id}` (step-up): disabling revokes every live session and device cookie (TD-03) in the same transaction; the next request is 401 and sign-in fails. The platform owner cannot disable themself or another platform owner (409). `PATCH /api/v1/platform/accounts/{id}` (step-up): disabling sets the account's halt (an L1 pause becomes L2; L3 stays); enabling never clears a halt | `test_a_disabled_users_next_request_is_refused_with_401`, `test_disabling_an_account_halts_it_and_enabling_does_not_clear_the_halt`, `db/tests/test_invitations.py::test_disabling_an_account_sets_its_halt_and_never_lowers_it` |
| Viewers | `POST /api/v1/accounts/{id}/viewers` (account owner, step-up bound to the session's account): grant or revoke read-only access for an existing, enabled user. **Always 202 `request_recorded`**, the same body whether or not the email belongs to a registered user, the actor, or an account owner (owner decision, 8 Dec 2026); the audit row keeps the true outcome (`ok`, `unchanged`, `not_found`, `self`). **At most 10 attempts per account owner per hour** (Redis, counted before the step-up; 429 then; 503 if Redis is down), so the route cannot test many emails. The account comes from the session; the path must agree (403). The database function re-checks the actor, the account owner role and `app.account_id` (42501 otherwise) | `test_an_account_owner_grants_and_revokes_a_viewer`, `test_a_viewer_grant_is_only_for_the_sessions_own_account`, `test_the_viewer_answer_does_not_reveal_whether_an_email_is_registered`, `test_viewer_changes_are_limited_to_ten_per_account_owner_per_hour`, `db/tests/test_invitations.py::test_a_viewer_cannot_be_granted_on_another_account` |
| Database | `api_app` gets `EXECUTE` on seven functions and no new table privilege; it loses `SELECT` on `invitations`, which gains forced RLS (platform rows). Each function is `SECURITY DEFINER` with `search_path = pg_catalog, public` and re-reads the platform owner from `users` | `test_functions_are_security_definer_with_a_fixed_search_path`, `test_only_api_app_may_execute`, `test_api_app_has_no_direct_access_to_these_tables`, `test_invitation_rows_are_platform_rows_under_forced_rls` |
| Audit | `admin.invitation.created`, `admin.user.disabled`/`enabled`, `admin.account.disabled`/`enabled` (platform or that account's row), `account.viewer.granted`/`revoked` (that account's row) through `record_admin_event`; `auth.invitation.accepted`/`refused` through `record_auth_event`. Ids and reason codes only: never a token, email or password (tested on logs and every audit row) | `test_record_admin_event_writes_platform_and_account_rows`, `test_record_admin_event_refuses` |

Limits: the viewer answer no longer discloses whether an email is registered. **Residual (accepted):** once a grant succeeds, the viewer appears among the account's members (the members list, S2-13b) and the account appears in the viewer's own session, so an account owner who grants an email and then sees a new member learns that the email was registered; the 10-per-hour limit and the step-up keep this to a few emails, and the platform is invite-only. `GET /api/v1/platform/users` shows the platform owner every user's email (status only, no balances). Email delivery of the link is S6; until then the owner sends it. Invited users stay on testnet and paper until O22 is settled (decision 6).

### 5.5 Personal-data erasure by crypto-shredding (TD-07, A48)

| Condition | Implementation | Evidence |
|---|---|---|
| 1. Per-user keys | One random DEK per user, stored only wrapped (AES-256-GCM under `PII_KEK`, AAD: label, user id, KEK version) in `user_data_keys` (RLS on, no policy, no grant). `users.email` is replaced by `email_hash` (the email HMAC, UNIQUE, the login blind index) and a sealed email; `accounts.display_name` is sealed under the account owner's DEK (AAD includes the account and owner ids). The plain-text email column is gone (migration 0009) | `db/tests/test_isolation.py::test_users_hold_only_a_blind_index_and_a_sealed_email`, `db/tests/test_crypto_shredding.py`, `api/tests/auth/test_bootstrap_db.py::test_create_then_log_in_through_the_api` |
| 2. Destroy the key | Erasure sets the wrapped DEK to NULL (`destroyed_at`); the sealed account name stays and no key opens it | `api/tests/admin/test_erasure.py::test_erasure_leaves_nothing_that_leads_back_to_the_person` |
| 3. No plain text in logs, audit, errors | Log redaction also covers keys naming an email, a name, an IP, a phone or an address (`*_hash` kept); the throttle log carries per-process tags, never the blind index; validation errors never echo input; a fixed 503 on an integrity failure | `test_api_logging.py`, `test_a_validation_error_never_echoes_personal_data`, `test_a_tampered_data_key_fails_closed` |
| 4. Audit chain intact, no personal data in it | `audit_details_guard` refuses any `details` key named like email, name, ip, phone or address; erasure never deletes or edits an audit row; the chain verifies after an erasure | `db/tests/test_crypto_shredding.py::test_audit_details_with_a_personal_data_key_are_refused`, the erasure test (`verify` is `Intact`) |
| 5. Non-identifying audit | `admin.user.erased` details hold only a random `erasure_ref` and the result; `erasure_ledger` maps the reference to the user id (no personal data) | the erasure test |
| 6. Backups, caches, exports, derived data | Derived data removed on erasure: `users.email_hash`, `login_attempts` by that hash, used invitations' `email_hash` and pending names; open invitations to the email deleted. Redis holds no personal data (keys hold HMACs of client addresses and user ids; the viewer counter for the user is deleted). Exports: none exist; the rule is that an export carries user ids only, never an email or name. Backups: wrapped DEKs survive until a backup expires; `reapply_erasures()` (owner connection) erases every ledger entry again after a restore, before the service starts. Pending account names on invitations are cleared once used or expired (`purge_invitation_names`, every 10 minutes) | the erasure test (scan of every table, Redis and the captured logs), `test_erase_then_reapply_after_a_restore`, `test_pending_invitation_names_are_purged_once_used_or_expired` |
| 7. Authorisation, verification, idempotency, failure handling | Platform owner only (admin context), hardware-key step-up `user.erase` bound to the user id, an `Idempotency-Key` header (UUID); one transaction, audit row last; a repeat returns the first `erasure_ref`; a key reused for another user, the actor themself and the last platform owner are refused | `test_erasure_is_idempotent`, `test_a_key_used_for_one_user_is_refused_for_another`, `test_erasure_refusals_change_nothing`, `test_an_account_owner_cannot_erase_anyone`, RBAC matrix |
| 8. Records never silently deleted | Erasure never deletes orders, fills, the capital ledger, risk events or audit rows; they keep the user id only. `config/retention.example.toml` lists each record type; every period is `pending-legal-review` (O22); nothing is deleted by retention | the erasure test (ledger row kept), `config/retention.example.toml` |
| 9. Key lifecycle | [SECRETS_MANAGEMENT](SECRETS_MANAGEMENT.md) section 5 | n/a |

Residual risks (accepted): (a) backups keep wrapped keys until they expire (NFR-07 plans 90 days; the period is to be confirmed after the O22 legal review); a restore must re-apply the ledger before the service starts; (b) PostgreSQL keeps old row versions until VACUUM reclaims them, and WAL archives keep them until they expire, so the wrapped key is gone for the database but may persist on disk for that time; (c) a later failed login that uses an erased person's email records its HMAC like any unknown email (new attempt data, needed for throttling); `login_attempts` retention is listed as pending legal review; (d) a lost `PII_KEK` makes all personal data unreadable (an offline backup is the owner's control); (e) the `PII_KEK` re-wrap command for rotation is documented but not built yet.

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
