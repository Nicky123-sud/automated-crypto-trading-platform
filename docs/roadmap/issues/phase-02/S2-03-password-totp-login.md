# [S2-03] Password and TOTP login, lockout, rate limits, sessions

| Field | Value |
|---|---|
| ID | S2-03 |
| Phase | 2: Backend and owner dashboard |
| State | **IN REVIEW** (5 Dec 2026, draft PR #120 from `feat/37-login`). Was READY from 4 Dec 2026 (refined after S2-02 merged, PR #116, `84010b4`). Resolves #115 |
| GitHub | #37 (published 3 Dec 2026, A25; Phase 2 approved, A26) |
| Labels | `priority:critical`, `type:security`, `area:backend` |
| Depends on | S2-02 (merged). New libraries argon2-cffi, pyotp and cryptography: proposed in docs/tooling-inventory.md by the PR that makes this ticket READY; **the owner's merge of that PR approves them** (same rule as A26 for S2-01) |
| Requirements | FR-01, NFR-03, NEW-8 |
| Related | #115 (session lookup, resolved below), A28 (user-scoped sessions), the S2-02 review finding on broad `api_app` grants |

## Ticket control (full standard, EXECUTION_PROTOCOL.md section 6)

| Item | Value |
|---|---|
| Branch | `feat/37-login` |
| Owner approvals | Before starting: none beyond the merge of the PR that marks this ticket READY (that merge also approves the three libraries). Before merging: a **detailed review** (security: authentication and sessions) and the owner's merge. The owner runs the local bootstrap and login once (see Definition of done) |
| Files (hypotheses, checked against `main` at `84010b4`) | New `db/migrations/versions/0003_auth_hardening.py`; extend `db/tests/test_isolation.py` and `db/tests/test_migrations.py`. New `api/src/tradeapi/auth/` (`routes.py`, `passwords.py`, `totp.py`, `crypto.py`, `sessions.py`, `csrf.py`, `ratelimit.py`, `lockout.py`, `audit.py`); new `api/src/tradeapi/db.py` if no engine helper exists; `api/src/tradeapi/app.py` (mount the router); `api/src/tradeapi/settings.py` (new secrets); new `api/src/tradeapi/bootstrap_owner.py`; `api/tests/auth/`. `infra/compose/.env.example`, `infra/compose/compose.yaml`, `.github/workflows/ci.yml` (stack job only, see Contracts). `api/pyproject.toml`, `uv.lock` |
| Facts from the code that shape this ticket | The API has no database session helper or auth code yet (S2-01 built settings, logging, errors and health only). `sessions` is under forced RLS scoped by `app.user_id` (A28), so a cookie alone cannot find its row (#115). `audit_log` rows with `account_id IS NULL` need `app.scope = 'platform'`, which S2-04 authorises, so S2-03 must not set that scope. `api_app` today has table-wide UPDATE on `users` (including `platform_role`), UPDATE on `login_attempts` and on all of `webauthn_credentials`. `totp_secrets` stores `ciphertext`, `nonce`, `key_version` |

### Decisions taken in this refinement (technical, inside ADR-012; no owner decision needed)
1. **#115, session lookup: option 1, a hash-scoped policy.** The API sets `app.session_hash` (SHA-256 hex of the cookie token) with `SET LOCAL`. A new policy allows SELECT of exactly the row whose `id_hash` equals that setting. No SECURITY DEFINER read path. A missing or wrong hash shows nothing.
2. **Auth audit events through one narrow function.** Login events happen before an account is chosen, so they are platform rows. Rather than let the API set `app.scope = 'platform'` before S2-04 exists, migration 0003 adds `record_auth_event(actor_user_id uuid, action text, details jsonb)`, SECURITY DEFINER, owned by the table owner, `SET search_path = pg_catalog, public`, that inserts **only** into `audit_log` with `account_id NULL`, `actor = 'api'`, and refuses any `action` not starting with `auth.`. `REVOKE ALL ... FROM PUBLIC`; `GRANT EXECUTE` to `api_app` only. Account switches are also written through it (with the account id in `details`).
3. **Least-privilege grants (the S2-02 review's MEDIUM finding).** Narrow `api_app` to what S2-03 uses. Later tickets (S2-05, S2-13) add the column grants they need, each in its own migration.
4. **TOTP secrets are encrypted with AES-256-GCM** (`cryptography`), key from `TOTP_KEK` (32 random bytes, base64), `key_version = 1`, a fresh 96-bit nonce per secret, and the user id as associated data, so a ciphertext copied to another user fails to decrypt.
5. **Emails and IPs in `login_attempts` are HMAC-SHA-256** with `AUTH_HMAC_KEY`, not plain hashes (a plain hash of an email is reversible by guessing).

### Contracts

Migration `0003_auth_hardening` (revises `0002`; 0001 and 0002 are **not modified**):

| Change | Detail |
|---|---|
| Session lookup policy | `CREATE POLICY session_by_hash ON sessions FOR SELECT USING (id_hash = NULLIF(current_setting('app.session_hash', true), ''))`. Permissive, so it adds to `own_sessions` |
| Session revoke policy | `CREATE POLICY revoke_by_hash ON sessions FOR UPDATE USING (id_hash = <same setting>) WITH CHECK (id_hash = <same setting>)` |
| `sessions.role_context` | `CHECK (role_context IN ('pending_totp', 'viewer', 'admin'))` (`owner` is added by S2-05) |
| `totp_secrets.last_used_step` | `BIGINT NULL`: the last accepted TOTP time step, so a code cannot be replayed |
| Grants on `users` | `REVOKE INSERT, UPDATE`; keep SELECT (S2-13 adds what invitations need) |
| Grants on `login_attempts` | `REVOKE UPDATE`; keep SELECT, INSERT (append-only) |
| Grants on `totp_secrets` | `REVOKE INSERT, UPDATE`; `GRANT UPDATE (last_used_step)` |
| Grants on `sessions` | `REVOKE UPDATE`; `GRANT UPDATE (revoked_at)`; keep SELECT, INSERT |
| Grants on `webauthn_credentials` | `REVOKE INSERT, UPDATE` (S2-05 grants INSERT and `UPDATE (sign_count)`) |
| Grants on `account_memberships`, `invitations` | `REVOKE INSERT, UPDATE` (S2-13 grants them back as needed); keep SELECT on memberships |
| Grants on `audit_log` | `REVOKE INSERT` from `api_app` (writes go through `record_auth_event`); keep SELECT |
| `record_auth_event` | As in decision 2 |
| Downgrade | Restores the 0002 grants, drops the policies, the CHECK, the column and the function exactly |

Endpoints (all under `/api/v1/auth`, JSON, the S2-01 error model, no token ever in a response body):

| Endpoint | Input | Result |
|---|---|---|
| `GET /csrf` | none | Sets `__Host-csrf` (random, not HttpOnly) and returns `{"csrf": "<same value>"}` |
| `POST /login` | email, password | Always 200 `{"next": "totp"}` with a `__Host-pending` cookie when the password is right; 401 `invalid_credentials` otherwise, **identical** for an unknown email, a disabled user and a wrong password; 429 `locked` or `rate_limited` |
| `POST /totp` | code (6 digits) | Needs `__Host-pending`. On success: revokes the pending row, creates a `viewer` session, sets `__Host-session`, returns `{"accounts": [...], "active_account_id": ...}`. One membership is selected automatically; with several, `active_account_id` is null until `POST /account` |
| `POST /account` | account_id | Needs a session. Re-checks membership under `app.user_id`; rotates the session (new row, old revoked) with the new `active_account_id` |
| `POST /context` | context `viewer\|admin`, code | Needs a session and a fresh TOTP. `admin` requires `platform_role IN ('owner','admin')`. Rotates the session with the new context and lifetime |
| `POST /logout` | none | Revokes the session and clears the cookies. Idempotent |

All `POST` routes need the CSRF header `X-CSRF-Token` equal to the `__Host-csrf` cookie (constant-time compare), including `/login`. Cookies: `__Host-` prefix, `Secure`, `HttpOnly` (except csrf), `SameSite=Strict`, `Path=/`, no `Domain`.

| Rule | Value |
|---|---|
| Session token | 32 bytes from `secrets.token_urlsafe`; stored only as SHA-256 hex in `sessions.id_hash` |
| Lifetimes (absolute) | `pending_totp` 5 min; `viewer` 7 days; `admin` 12 hours |
| Password hashing | argon2-cffi `PasswordHasher` with the RFC 9106 low-memory profile (Argon2id, 64 MiB, 3 passes, 4 lanes), above the OWASP minimum; the parameters are a named constant with that reference. Rehash on login is out of scope (no UPDATE on `users`) |
| Enumeration safety | An unknown email still runs one Argon2 verify against a fixed dummy hash; the same 401 body and status for every failure |
| TOTP | pyotp, SHA-1, 6 digits, 30 s, window ±1 step; the accepted step must be greater than `last_used_step` |
| Lockout | Per `email_hash` (so unknown emails lock too, and responses cannot reveal registration): 5 failures within 15 min block further attempts for 15 min, doubling for each further lockout in 24 h, capped at 4 h. A TOTP failure counts as a failure |
| Rate limit | Per `ip_hash` on every `/auth` route: 20 requests per minute, Redis fixed window. If Redis is unavailable, auth routes return 503 (fail closed). The client IP is the socket peer; `X-Forwarded-For` is not trusted in v1 |
| Audit (via `record_auth_event`) | `auth.login.failure`, `auth.login.locked`, `auth.login.password_ok`, `auth.totp.failure`, `auth.login.success`, `auth.account.switch`, `auth.context.switch`, `auth.logout`, `auth.bootstrap`. `details` never holds a password, code, token, raw email or raw IP |

New settings (all `SecretStr`, required, never logged; the error names only the variable): `TOTP_KEK` (base64 of exactly 32 bytes), `AUTH_HMAC_KEY` (at least 32 bytes). `.env.example` documents both with generation commands and no values. The CI `stack` job adds random values for both to its throwaway `.env`, next to `API_DB_PASSWORD`. No check is added, removed or weakened.

Bootstrap CLI `python -m tradeapi.bootstrap_owner` (run once by the owner with the owner database connection, like `db.roles`):
- Reads the email from `--email` and the password with `getpass` (never from an argument or environment variable); refuses passwords under 12 characters.
- Creates the user with `platform_role = 'owner'`, an `account_owner` membership on the `owner` account, and an encrypted TOTP secret. Prints the `otpauth://` URI to the terminal only, once; never logs it.
- `--reset` replaces the password and TOTP secret and revokes every session of that user (the lockout recovery path).
- Refuses to create a second platform owner. Exit codes: 2 bad settings or input, 3 not migrated, 4 owner already exists.

### Failure modes

| Failure | Required behaviour |
|---|---|
| Cookie hash unknown, expired or revoked | 401; no row visible (RLS); nothing about the reason in the body |
| `app.session_hash` missing | No session row visible (tested at the database level) |
| Redis down | Auth routes 503; other routes unaffected |
| `TOTP_KEK` wrong or rotated without migration | TOTP verification fails closed (401, logged as a decryption error without the key or ciphertext) |
| Ciphertext moved to another user's row | Decryption fails (associated data), tested |
| TOTP code replayed in the same or an earlier step | Refused |
| Lockout of the owner by an attacker | The owner recovers with `bootstrap_owner --reset` (RUNBOOK) |
| CSRF header missing or wrong | 403 before any database work |
| Membership removed between login and `POST /account` | 403; session unchanged |

### Implementation increments
1. Migration 0003 with database tests: the hash policy (right hash sees one row; wrong or missing hash sees none; a hash never shows another user's sessions; `revoked_at` is the only updatable column), the narrowed grants (each REVOKE asserted as a permission error), `record_auth_event` (refuses non-`auth.` actions; cannot write an account row; `api_app` cannot INSERT into `audit_log` directly), round trip. The meta-test still passes.
2. Libraries and crypto: `passwords.py`, `totp.py`, `crypto.py` (AES-GCM, HMAC), settings; unit and property tests.
3. Session store, lockout and rate limit, with database integration tests.
4. Routes, cookies and CSRF; end-to-end tests through the app.
5. Bootstrap CLI with tests; compose and CI stack wiring; a stack step that bootstraps a test owner (`owner@example.invalid`, random password, TOTP computed in the step) and logs in through the real API.
6. Docs: SECURITY_CONTROLS.md (auth controls), DEVELOPMENT_SETUP.md and RUNBOOK.md (bootstrap and reset), DATABASE_ARCHITECTURE.md (0003), tooling inventory versions, progress register, BACKLOG (IN REVIEW), TRACEABILITY (FR-01).

### Migration and backward compatibility
Additive except for grant narrowing; no API code uses the revoked grants yet, so nothing breaks. Fully reversible to 0002.

### Test commands
```sh
uv sync --frozen
uv run ruff check . && uv run ruff format --check .
uv run mypy
uv run pytest -q
uv run pytest api/tests --cov=tradeapi --cov-fail-under=90
DATABASE_URL=postgresql+psycopg://<owner>:<pw>@127.0.0.1:5432/<db> REQUIRE_DB=1 uv run pytest -q db/tests api/tests/auth
python .github/scripts/governance_check.py && pre-commit run --all-files
```

### Evidence artefacts
CI run link (all 9 checks); the names of the new isolation and grant tests; the stack step output showing login, TOTP, `/account` and logout statuses (no token or code printed); a captured-log test proving no secret appears; and the owner's local bootstrap and login (statuses only).

### Library pins (proposed, approved by the merge of the READY PR)
| Library | Version | Licence | Why |
|---|---|---|---|
| argon2-cffi | 25.1.0 | MIT | Argon2id password hashing |
| pyotp | 2.12.1 | MIT | TOTP (RFC 6238) |
| cryptography | 50.0.2 | Apache-2.0 or BSD-3-Clause | AES-GCM for TOTP secrets |

Versions chosen at least two weeks old (pyotp and cryptography published newer releases this week). Claude Code may take a newer patch only if pip-audit flags the pinned one, and records it in the tooling inventory.

## Objective
Implement login with email, password (Argon2id) and TOTP, account lockout, rate limiting and server-side sessions held in secure cookies.

## Business justification
The dashboard will later control halts and approve live configuration; a weak login is a direct path to the capital.

## Technical requirements
- Endpoints:
  - `POST /api/v1/auth/login` (email, password): returns a pending-2FA token;
  - `POST /api/v1/auth/totp` (code): creates a session in the Viewer context;
  - `POST /api/v1/auth/logout`;
  - `POST /api/v1/auth/context`: switches to Admin (re-enter TOTP). The Owner context is S2-05.
- Argon2id with OWASP-recommended parameters, recorded in code.
- Lockout after 5 failures in 15 minutes per user (by email hash), with exponential backoff. Per-IP rate limit on the auth endpoints (see Contracts).
- Constant-time comparisons; identical responses for an unknown user and a wrong password.
- Cookies: `__Host-` prefix, Secure, HttpOnly, SameSite=Strict. CSRF double-submit token on state-changing requests.
- Session lifetimes: Viewer 7 days, Admin 12 hours (blueprint).
- Owner bootstrap: a CLI `python -m tradeapi.bootstrap_owner` run once locally. It prints a TOTP provisioning URI to the terminal only and never logs it.
- Every login success, failure, lockout and context switch is written to the audit log.


## Multi-user requirements (ADR-012, A27)
- Users join only by invitation (S2-13); there is no public sign-up endpoint. The platform owner is created with the bootstrap CLI.
- After TOTP, the session's `active_account_id` is the user's only account, or the one they choose from their memberships (`POST /api/v1/auth/account`). Switching account re-checks membership and is audited.
- Lockout, rate limits and audit apply per user. One user's lockout never affects another user.
- Responses never reveal whether an email belongs to a registered user.

## Implementation scope
**In:** endpoints, hashing, TOTP, lockout, rate limits, sessions, CSRF, bootstrap CLI.
**Out:** WebAuthn and the Owner context (S2-05); RBAC on other routes and setting `app.account_id` per request (S2-04); invitations, TOTP enrolment for invited users and user administration (S2-13); password change and Argon2 rehash. Password reset by email is not in v1: the platform owner resets with `bootstrap_owner --reset`.

## Files or components
`api/src/tradeapi/auth/{routes,passwords,totp,sessions,csrf,ratelimit}.py`, `api/src/tradeapi/bootstrap_owner.py`, `api/tests/auth/`.

## Dependencies
S2-02.

## Security considerations
Brute force, credential stuffing, session fixation (rotate the session on login and on context switch), CSRF, timing attacks and user enumeration. Secrets never appear in logs.

## Testing requirements
- Unit tests: hashing, TOTP drift window (±1 step), lockout counter, CSRF validation, enumeration-safe responses.
- Integration tests against the database: full login flow, session expiry, logout revocation, rate limit hit, and audit entries written.

## Acceptance criteria
- #115 is closed by migration 0003: a cookie resolves to its own session only, and a wrong or missing hash shows nothing (tested).
- Every narrowed grant fails with a permission error (tested), and `api_app` cannot write `audit_log` except through `record_auth_event`.
- Unknown email, disabled user and wrong password give byte-identical responses.
- A replayed TOTP code is refused.
- `tradeapi` coverage stays at or above 90%, and migrations 0001 and 0002 are unchanged.
- A wrong TOTP is refused.
- The 6th wrong password in 15 minutes locks the account.
- An expired session is refused.
- Every auth event appears in `audit_log`.
- No secret appears in captured logs.

## Definition of done
Global definition of done, with the CI `database` and `stack` evidence above. **Owner action before merge:** run `bootstrap_owner` and log in once on the local stack (about 10 minutes; Claude Code gives the exact commands in the PR), and report only the HTTP statuses. If the owner cannot do it before merging, the PR says so and the issue stays open until they do.

## Documentation updates
`docs/security/SECURITY_CONTROLS.md` (auth controls), `docs/development/DEVELOPMENT_SETUP.md` and `docs/operations/RUNBOOK.md` (bootstrap and reset), `docs/architecture/DATABASE_ARCHITECTURE.md` (0003), `docs/tooling-inventory.md`, TRACEABILITY (FR-01), progress register.

## Pull request expectations
Branch `feat/37-login`. The PR lists every policy, grant change and audit action. Security-critical: the PR states that external review (O7) is still pending.

## Risks and rollback
A lockout could block the owner; recovery is `bootstrap_owner --reset` with database access. A grant narrowed too far shows up as a permission error in tests, never as wider access. Rollback: `alembic downgrade 0002`, then revert the PR; no production data exists.

## Implementation evidence (Claude Code, 5 Dec 2026)

**Owner decisions in this session:**
1. The uncommitted `api/pyproject.toml` and `uv.lock` changes found on `main` (exactly the three approved pins and their dependencies) were carried onto `feat/37-login`.
2. **A33 (CI scope; recorded as A29 before the rebase onto `main`):** the `quality` job gets TimescaleDB and Redis service containers, and its existing "API tests with coverage gate" step gets `DATABASE_URL`, `REDIS_URL` and `REQUIRE_DB=1`. The ticket allowed CI edits to the `stack` job only, but the database-backed auth tests could not otherwise run in CI or count toward the 90% gate. No step is removed or weakened.

**Acceptance criteria** (local runs against TimescaleDB 2.32.2-pg16 and Redis 8.12.0, the CI images; CI evidence follows in the PR):

| Criterion | Test(s) | Local |
|---|---|---|
| #115: a cookie resolves to its own session only; a wrong or missing hash shows nothing | `db/tests/test_isolation.py::test_a_session_hash_shows_exactly_its_own_row`, `test_a_wrong_or_missing_hash_shows_nothing`, `test_a_hash_with_a_user_setting_never_shows_another_users_sessions`, `test_a_hash_revokes_only_its_own_session` | VERIFIED |
| Every narrowed grant fails with a permission error; `api_app` writes `audit_log` only through `record_auth_event` | `test_narrowed_grant_is_denied_to_api_app` (18 statements), `test_revoked_at_is_the_only_updatable_session_column` (6), `test_record_auth_event_*`, `test_other_roles_cannot_record_auth_events` | VERIFIED |
| Unknown email, disabled user and wrong password give byte-identical responses | `api/tests/auth/test_flow.py::test_unknown_disabled_and_wrong_password_are_byte_identical` (status, raw headers and body) | VERIFIED |
| A replayed TOTP code is refused | `test_a_replayed_code_is_refused`; `test_totp.py::test_a_used_step_or_an_earlier_one_is_refused` | VERIFIED |
| `tradeapi` coverage at or above 90%; 0001 and 0002 unchanged | 98.94% with services; `test_baseline_migration_is_unchanged`, `test_accounts_migration_is_unchanged` | VERIFIED |
| A wrong TOTP is refused | `test_a_wrong_code_is_refused` | VERIFIED |
| The 6th wrong password in 15 minutes locks the account | `test_the_sixth_wrong_password_in_fifteen_minutes_is_locked`, `test_lockout_rules.py` | VERIFIED |
| An expired session is refused | `test_an_expired_session_is_refused`, `test_an_expired_pending_login_is_refused` | VERIFIED |
| Every auth event appears in `audit_log` | `test_every_auth_event_is_audited_without_secrets` (7 actions in order), lockout tests (`auth.login.locked`), `test_bootstrap_db.py` (`auth.bootstrap`) | VERIFIED |
| No secret appears in captured logs | `test_every_auth_event_is_audited_without_secrets` (password, email, TOTP secret, codes, session, pending and CSRF tokens); CI `stack` step greps the API log | VERIFIED: locally, in CI (`stack` "Owner bootstrap and login through the API (S2-03)", run 47809743337 on `main` at `054d769`) and in the owner's local log scan |

**Failure modes:** each row of the table above has a test: unknown, expired or revoked cookie (401); missing `app.session_hash` (database test); Redis down (503, other routes unaffected); wrong `TOTP_KEK` (401, `totp_decryption_failed` logged without key or ciphertext); a ciphertext moved to another user (401); replay; lockout recovery (`test_reset_recovers_a_locked_out_owner`); CSRF missing or wrong (403 before any database work, proved with an unreachable database); membership removed before `POST /account` (403, session unchanged).

**Stack rehearsal (local, VERIFIED):** `.github/scripts/stack_auth_smoke.py` against the API under uvicorn as `api_login`: bootstrap 0, csrf 200, login 200, totp 200, account 200, logout 200, the old cookie afterwards 401. No secret, password or email in the API log.

**CI (PR #120):** first run (47522246092): `quality` (with the database-backed API step, A33), `database`, `stack` (with the bootstrap-and-login step), `terraform` and CodeQL passed; `security` failed on two blocking Semgrep findings (`avoid-sqlalchemy-text`: `text()` built by concatenating two constants in `auth/sessions.py`), so `governance-checks` failed too. Not exploitable (constant text, bound parameters), but fixed rather than suppressed: the two queries are now single literals. The rerun's result is recorded in the PR. Rerun 47522772498 on `9fdd1eb`: all 9 checks green. CI run [47690833540](https://github.com/Nicky123-sud/automated-crypto-trading-platform/actions/runs/47690833540) on `403922f` (after the rebase onto `d41dd48`, S3-01): all 9 checks green.

**Owner local verification (7 Dec 2026, 10:48 UTC, VERIFIED; definition of done).** The owner ran the bootstrap and the login on the local compose stack (branch rebased onto `d41dd48`), typing the password and adding the TOTP URI themselves; Claude Code saw only statuses. Results:

| Check | Result | Evidence (statuses only) |
|---|---|---|
| Owner bootstrap | PASS | `bootstrap_owner` exit 0; one `auth.bootstrap` row |
| Login sets the session cookie | PASS | csrf 200, login 200, totp 200; `__Host-session` with `Path=/`, `SameSite=Strict`, `Max-Age=604800` (7 days, viewer), `Secure`, `HttpOnly` |
| Signed-in call | PASS | `POST /auth/account` 200. S2-03 has no `/me` endpoint (not in its contract); this is the nearest session-protected call |
| Reusing a TOTP code is rejected | PASS | the code just used at `/totp`, sent again to `/auth/context`: 401; control: the next code 200 |
| Logout revokes the session | PASS | logout 200; the old cookie afterwards on `/auth/account` (valid body): 401 |
| `auth.*` audit events written | PASS | this run: `auth.login.password_ok`, `auth.login.success`, `auth.account.switch`, `auth.totp.failure` (the replay), `auth.context.switch`, `auth.logout`, one each |
| No secret in the API log | PASS | 6,709 lines: none of `TOTP_KEK`, `AUTH_HMAC_KEY`, `POSTGRES_PASSWORD`, `API_DB_PASSWORD`, the owner email, an `otpauth` URI or a password field |

Two earlier attempts failed for reasons outside S2-03, both diagnosed from the API log and the database: (1) the verification script's 10 s client timeout fired while the login took 15.5 s on this low-memory host (a cold Docker VM; Argon2 itself measured about 250 ms in the container; later logins 0.9 to 2.2 s); (2) an email mistyped into a hidden prompt (the failure row had no user, so the unknown-email path ran). Afterwards the local database volume was deleted, `TOTP_KEK` and `AUTH_HMAC_KEY` in the local `.env` were regenerated, and the owner re-bootstraps with a fresh TOTP secret before any further local use (the earlier local secret and part of one local key had been exposed in a chat session; local only, no real data).

**Close-out (7 Dec 2026).** Merged as `f6b8ec2` (PR #120). #37 and #115 closed, with evidence comments. Every acceptance criterion above has a named test, and all 13 exist in the merged code. CI was green on `main` at `054d769` (run 47809743337: `quality` with the API coverage gate, `database`, `stack` with the bootstrap-and-login step).

**Review follow-ups (not in S2-03's scope):**
- [TD-03](TD-03-trusted-proxy-client-ip.md) (#127, MEDIUM): trusted-proxy client IP and a per-email rate limit for `/api/v1/auth`. Must be DONE before any deployment behind a proxy (S6-02).
- S2-06 (#40, LOW, comment on the issue): `record_auth_event` accepts any `actor_user_id`; the hash chain and a check must cover it.
- S2-04 (#38, LOW, comment on the issue): `api_app` can `SELECT` every row of `users`, including password hashes; consider narrow SECURITY DEFINER lookups or RLS.
