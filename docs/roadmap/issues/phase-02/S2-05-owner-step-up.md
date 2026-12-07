# [S2-05] Owner step-up with a hardware key (WebAuthn)

| Field | Value |
|---|---|
| ID | S2-05 |
| Phase | 2: Backend and owner dashboard |
| State | **DONE** (PR #145, `399f644`, 7 Dec 2026; merged on the owner's "merge 145"). Records A39 and A40. Physical hardware keys still to be registered and tested by the owner before production (A39 item 6, S6-02) |
| GitHub | #39 (published 3 Dec 2026, A25; Phase 2 approved, A26) |
| Labels | `priority:high`, `type:security`, `area:backend`, `area:frontend` |
| Depends on | S2-04 (DONE, PR #137); S2-06 (DONE, PR #138); `webauthn` (py_webauthn) approved by the owner on 7 Dec 2026 (see Ticket control) |
| Requirements | FR-01 (Provisional hardware-key step-up), NFR-03, NEW-8 |

## Ticket control (full standard, EXECUTION_PROTOCOL.md section 6)

Refined by Claude Web on 7 Dec 2026 against `main` at `813c498` (after S2-04, PR #137, and S2-06, PR #138). **Not READY**: Claude Web marks it READY.

### Owner decision (7 Dec 2026, 15:15 UTC, in the project thread; to be recorded as A39 in the decision register)
The owner's words, summarised item by item:
1. The `py_webauthn` package (PyPI name `webauthn`) is **approved** for WebAuthn/FIDO2.
2. Owning two physical security keys is **not a blocker** for implementation.
3. Support **several keys per user**, including a primary and a backup key.
4. Secure registration, authentication challenges, challenge expiry, signature verification, origin and RP ID validation, and credential **revocation**.
5. Automated tests use **simulated** WebAuthn credentials; no security check is weakened to make testing easier.
6. Physical-key verification is done separately, **before production deployment**.
7. No private security-key material is ever stored on the server.

| Item | Value |
|---|---|
| Branch | `feat/39-owner-step-up` |
| Owner approvals | Before starting: none further (Phase 2 approved, A26; `webauthn` approved by the owner, 7 Dec 2026). Before merging: **critical** (auth and crypto, a migration that adds RLS policies and grants, a new dependency; A34, #125): detailed review and the owner's "merge N". Risk-engine, order and key paths are untouched |
| Split (because `web/` does not exist yet) | **S2-05 (this ticket):** database, API, step-up dependency, recovery CLI, tests with simulated authenticators. **S2-05b (new SPEC, after S2-09):** the `web/` registration, key-management and assertion screens, plus the Playwright test with a Chromium virtual authenticator (S2-11). Real Owner actions stay in Phases 3, 4, 6 and 8 |
| Migration number | **`0006_webauthn_stepup`**, revising `0005_audit_hash_chain`. If another ticket merges a migration first, take the next free number and say so in the PR. Earlier migrations are never modified |
| Dependency | `webauthn==3.0.1` (latest on PyPI, released 25 Sep 2026; BSD-3-Clause; maintainer Duo Labs), pinned `==` in `api/pyproject.toml`. Transitive: `cbor2`, `pyasn1`, `pyasn1-modules`, `pyOpenSSL`; `cryptography>=49` is met by the pinned `50.0.2`. All locked with hashes in `uv.lock`; `pip-audit`/OSV must be clean. Entry in `docs/tooling-inventory.md` (added by the refinement PR; the implementation PR fills in the resolved transitive versions). No other new dependency (the simulated authenticator uses `cryptography` and `cbor2`, already present) |
| Files (hypotheses, checked against `main` at `813c498`) | New `db/migrations/versions/0006_webauthn_stepup.py`; new `api/src/tradeapi/owner/{__init__,webauthn,challenges,stepup,routes}.py`; `api/src/tradeapi/settings.py` (RP settings); `api/src/tradeapi/app.py` (router); `api/src/tradeapi/bootstrap_owner.py` (recovery command); new `api/tests/owner/` with `soft_authenticator.py`; new `db/tests/test_webauthn.py`; `db/tests/test_migrations.py`; `db/tests/test_isolation.py` (the grant probes near line 656 change); `api/tests/rbac/test_matrix.py` (new routes declared). Docs: `docs/security/SECURITY_CONTROLS.md`, `docs/security/SECRETS_MANAGEMENT.md`, `docs/architecture/DATABASE_ARCHITECTURE.md`, `docs/operations/RUNBOOK.md`, `docs/tooling-inventory.md`, progress register, BACKLOG |
| Facts from the code that shape this ticket | `webauthn_credentials` (0002) has `credential_id BYTEA PK`, `user_id`, `public_key BYTEA`, `sign_count BIGINT`, `created_at`, **no RLS**; since 0003 `api_app` holds `SELECT` only (every user's rows). `sessions_role_context_check` (0003) allows `pending_totp`, `viewer`, `admin`, with a comment that S2-05 adds `owner`. `record_auth_event` (0003, hardened in 0005) accepts only `auth.*` actions, and every audit insert is hash-chained (0005). RBAC (`tradeapi.rbac`) requires every route to declare one `Declaration`; `check_declarations` fails startup otherwise. TOTP replay protection exists (`totp_secrets.last_used_step`, `auth/totp.py` `matching_step`). Settings have no WebAuthn fields |

### Decisions taken in this refinement (technical, inside FR-01 and ADR-012; no further owner decision needed)
1. **Per-action step-up, no Owner session.** The `owner` role context is **not** added; `sessions_role_context_check` stays as it is and the 0003 comment is superseded. Each protected action carries its own assertion. This is stricter than an Owner session and matches the Objective ("not covered by a long-lived Owner session").
2. **Challenge binding.** A challenge row binds `{user_id, session id_hash, account_id (NULL for platform actions), purpose, action, payload_hash}`. The server computes `payload_hash = sha256(canonical JSON of the action payload)` itself, at challenge time and again from the real request body at verify time; it never trusts a client-supplied hash. 32 random bytes from `secrets`; expiry **120 s**; single use, consumed by one atomic `UPDATE ... SET used_at = now() WHERE id = :id AND used_at IS NULL AND expires_at > now() RETURNING ...`. At most 10 unexpired challenges per user.
3. **Verification settings.** `user_verification = "required"` for registration and assertion. Algorithms ES256 (-7) and EdDSA (-8) only. Attestation `"none"`: no attestation trust chain (documented limit; the AAGUID is stored for later review). `expected_rp_id` and `expected_origin` come only from settings. Sign count: py_webauthn's rule (refuse when the new count is not greater, if either is non-zero); a refusal is audited as `auth.webauthn.sign_count_regression`, and the key is not auto-revoked (the owner decides).
4. **Settings.** `WEBAUTHN_RP_ID`, `WEBAUTHN_RP_NAME`, `WEBAUTHN_ORIGINS` (list). In `production`, startup refuses an `http://` origin, `localhost` as RP ID, or an origin whose host is not the RP ID or a subdomain of it. `local` and `test` allow `http://localhost:<port>`.
5. **Registration.** Any signed-in user (viewer or admin context) registers keys for themselves only. The **first** key needs a fresh TOTP code (new time step, replay-protected). **Each further** key needs a fresh TOTP code **and** a step-up assertion from an existing active key (action `webauthn.register`). A label (1 to 40 characters, unique among the user's active keys; for example "primary", "backup"); at most 10 active keys. One key is allowed (owner decision 2); the response carries `backup_registered: false` until there are two.
6. **Revocation.** `POST /api/v1/webauthn/credentials/{id}/revoke` needs a step-up (action `webauthn.revoke`, payload `{credential_id}`) and sets `revoked_at` and `revoked_reason`; rows are never deleted. The **last** active key cannot be revoked through the API (409); a lost or compromised last key goes through the recovery command.
7. **Recovery.** `python -m tradeapi.bootstrap_owner webauthn-reset --email <email>` runs with the database owner connection (never `api_login`), revokes all of that user's keys with reason `recovery`, writes an audit row, and prints nothing secret. Documented in SECRETS_MANAGEMENT and the RUNBOOK.
8. **What is stored.** Credential ID, COSE public key, sign count, label, AAGUID, transports, backup flags, timestamps. Never a private key (it never leaves the authenticator), never raw `clientDataJSON` or attestation objects. Logs never contain credential IDs in full (hash prefix only), challenges or assertions; TD-02's redaction does not need to change for this.
9. **Test endpoint.** `POST /api/v1/owner/ping` (declaration `SESSION`, step-up action `owner.ping`) is mounted only when `env` is `local` or `test`; a test proves it is absent in `production`.

### Contracts

| Change | Detail |
|---|---|
| `webauthn_credentials` | Add `label TEXT NOT NULL`, `aaguid UUID`, `transports TEXT[]`, `backup_eligible BOOLEAN NOT NULL`, `backup_state BOOLEAN NOT NULL`, `last_used_at TIMESTAMPTZ`, `revoked_at TIMESTAMPTZ`, `revoked_reason TEXT CHECK (revoked_reason IN ('user','recovery'))`; partial unique index on `(user_id, label) WHERE revoked_at IS NULL`. ENABLE and FORCE RLS; policy `own_credentials` on `user_id = NULLIF(current_setting('app.user_id', true), '')::uuid`. The upgrade aborts with a count if the table has rows (none can: no grant allowed inserts since 0003) |
| `webauthn_challenges` (new) | `id UUID PK`, `user_id FK users`, `session_id_hash TEXT NOT NULL`, `account_id FK accounts NULL`, `purpose TEXT CHECK IN ('register','assert')`, `action TEXT NOT NULL CHECK (char_length <= 64)`, `payload_hash BYTEA CHECK (octet_length = 32)`, `challenge BYTEA CHECK (octet_length = 32)`, `created_at`, `expires_at CHECK (expires_at <= created_at + interval '120 seconds')`, `used_at`. ENABLE and FORCE RLS; policy `own_challenges` on `app.user_id` |
| Grants to `api_app` | `webauthn_credentials`: `SELECT`, `INSERT` (all columns except `revoked_*`), `UPDATE (sign_count, last_used_at, backup_state, revoked_at, revoked_reason)`; no `DELETE`, no `UPDATE` of `public_key`, `credential_id` or `user_id`. `webauthn_challenges`: `SELECT`, `INSERT`, `UPDATE (used_at)`, no `DELETE` (expired rows are removed by the owner connection; S6 housekeeping). `trading_app`: nothing |
| Endpoints (all under `/api/v1`, CSRF on every POST) | `POST webauthn/register/options`, `POST webauthn/register/verify`, `GET webauthn/credentials` (no public keys returned), `POST webauthn/credentials/{id}/revoke`, `POST owner/challenge` (body `{action, payload}`; returns request options with the user's active keys, `challenge_id`, `payload_hash` hex, and the confirmation phrase), `POST owner/ping` (local and test only) |
| Step-up dependency | `step_up(action, phrase)`: runs **after** RBAC; reads `{challenge_id, credential, confirmation}` from the request; recomputes the payload hash from the request body; checks the typed phrase exactly; returns the verified credential id to the handler |
| Audit (through `record_auth_event`, inserted last in the transaction) | `auth.webauthn.registered`, `auth.webauthn.revoked`, `auth.webauthn.recovery_reset`, `auth.stepup.ok`, `auth.stepup.failed` (reason code), `auth.webauthn.sign_count_regression`. Details: action, payload hash hex, credential-id hash prefix, label; no email, no personal data (TD-07) |
| Downgrade | Drops `webauthn_challenges`, the policies, the new columns and grants; restores the 0003 grants on `webauthn_credentials` exactly. Drops registered-key metadata (critical) |

### Failure modes

| Failure | Required behaviour |
|---|---|
| Wrong origin, wrong RP ID, bad signature, UV flag missing, unsupported algorithm | Refused (403), audited `auth.stepup.failed`, the action is not taken |
| Challenge expired, already used, from another session, or for another user or account | Refused; two concurrent verifies of one challenge: exactly one wins (database test) |
| Assertion for action A or payload P presented for action B or payload P' | Refused (hash mismatch) |
| Typed confirmation missing or different | Refused before signature verification is relied on; nothing changes |
| Revoked credential | Refused |
| Sign count not increasing | Refused and audited; key stays registered for the owner to review |
| Revoking the last active key | 409; nothing changes |
| Database or audit insert error (including a lock timeout once TD-06 lands) | The request fails closed (500, standard body); no unaudited step-up passes |
| Production settings with http origin or `localhost` RP ID | API refuses to start |

### Implementation increments
1. Migration 0006 with database tests: RLS cross-user (user A cannot see or update user B's keys or challenges), grant probes (no DELETE, no UPDATE of `public_key`), single-use consumption under concurrency, upgrade abort on existing rows, downgrade round trip.
2. `soft_authenticator.py` test helper (software ES256 and Ed25519 keys; builds `none` attestation and assertions with chosen origin, RP ID hash, flags and counter), then registration options and verify, with the TOTP rule and the further-key step-up rule.
3. `owner/challenge`, the `step_up` dependency, `owner/ping`, revocation; every failure mode above as a test.
4. Recovery command; settings validation; audit events.
5. Docs: SECURITY_CONTROLS (step-up controls, attestation-none limit, residual risks), SECRETS_MANAGEMENT (key loss, backup key, recovery), DATABASE_ARCHITECTURE, RUNBOOK (recovery), tooling inventory, progress register, BACKLOG.

### Migration and backward compatibility
Additive: existing login, sessions and RBAC are unchanged. `webauthn_credentials` is empty everywhere (no write path existed). Old sessions keep working.

### Tests
Unit (options, payload canonicalisation, settings validation), API with the simulated authenticator (each failure mode, cross-user and cross-account binding, the confirmation phrase), database (RLS, grants, concurrency, migration round trip), RBAC matrix (new routes declared). Coverage of `tradeapi/owner/` at least 95% (statement and branch). No test turns off origin, RP ID, UV or signature checks; the simulated authenticator produces genuine signatures.

### Test commands
```sh
uv sync --frozen
uv run ruff check . && uv run ruff format --check .
uv run mypy
uv run pytest -q
DATABASE_URL=postgresql+psycopg://<owner>:<pw>@127.0.0.1:5432/<db> REQUIRE_DB=1 uv run pytest -q db/tests api/tests
uv run pytest -q api/tests/owner --cov=tradeapi.owner --cov-branch --cov-fail-under=95
python .github/scripts/governance_check.py && pre-commit run --all-files
```

### Acceptance criteria (in addition to those below)
- Every row of the failure-mode table has a passing test, run in CI.
- A user can register a primary and a backup key, list them and revoke one; the last key cannot be revoked through the API.
- An assertion from user A, or bound to account A, cannot authorise anything for user B or account B.
- No column, log line or audit row holds private key material, raw client data or a full credential ID (test plus review).
- `webauthn==3.0.1` is pinned, locked with hashes, and recorded in the tooling inventory; dependency and security scans are clean.

### Evidence artefacts
CI run link with the `quality` and `database` jobs green; the coverage line for `tradeapi/owner/`; the list of failure-mode test names; the migration round-trip test output.

### Physical-key verification (owner decision 6; not part of this ticket's done)
Before production deployment (S6-02) and before any real-money step (G3): the owner registers a primary and a backup physical FIDO2 key on the deployed origin, performs one step-up with each, revokes and re-registers one, and the result is recorded in the progress register. Added to the S6-02 prerequisites.

### Rollback
Revert the PR and run the downgrade. Registered-key metadata is lost; users re-register keys. Login and RBAC are unaffected.

## Objective
Owner actions require a FIDO2 hardware-key assertion for *each* action plus a typed confirmation. They are not covered by a long-lived Owner session.

## Business justification
Owner actions in later phases (approve config, clear a halt, approve live) move or risk money. A phished password and TOTP must not be enough.

## Technical requirements
- Registration ceremony for the owner's keys; register at least two (primary and backup).
- `POST /api/v1/owner/challenge` returns a challenge bound to `{action, payload_hash}`. The Owner endpoint verifies the assertion against that action and payload hash. Single use; expires after 2 minutes.
- Typed confirmation: the client sends the exact phrase shown (for example `CLEAR HALT`).
- The sign-count check rejects cloned authenticators.
- Every step-up is audited with the action and payload hash.


## Multi-user requirements (ADR-012, A27)
- Step-up applies to two kinds of action. Each user registers their own hardware keys.
  - Account-owner actions on their own account: clear their halt, change their risk settings, submit or replace their exchange key.
  - Platform-owner actions: the platform-wide halt and changes to platform maximums.
- A challenge is bound to `{user_id, account_id, action, payload_hash}`. An assertion from one user or account cannot approve an action for another.

## Implementation scope
**In:** registration of several keys per user, challenge and verify, revocation, a recovery command, a dependency `step_up(action, phrase)`, a test-only endpoint `POST /api/v1/owner/ping`.
**Out:** the real Owner actions (Phases 3, 4, 6, 8); the `web/` UI and Playwright test (S2-05b); physical-key verification (before S6-02).

## Files or components
`api/src/tradeapi/owner/` and migration `0006` (full list under Ticket control). The `web/` UI and the Playwright test move to S2-05b (after S2-09).

## Dependencies
S2-04; HTTPS or localhost.

## Security considerations
- Replay is prevented by single-use challenges.
- Action substitution is prevented by binding the challenge to the payload hash.
- Losing a key is handled by the backup key; recovery procedure in [SECRETS_MANAGEMENT.md](../../../security/SECRETS_MANAGEMENT.md).

## Testing requirements
- Tests with simulated authenticators (software ES256 and Ed25519 keys built in the test suite; see Ticket control): valid, wrong origin, wrong RP ID, wrong challenge, expired, replayed, wrong payload hash, wrong user or account, revoked credential, lower sign count.
- Playwright with a virtual authenticator (Chromium CDP) moves to S2-05b and S2-11, because `web/` does not exist yet.

## Acceptance criteria
- An assertion for action A cannot authorise action B.
- A replayed assertion is refused.
- Without the typed confirmation the request is refused.

## Definition of done
Global definition of done, with the simulated-authenticator test evidence. Registering and using physical keys is **not** part of this ticket's done (owner, 7 Dec 2026); it is a checklist item before production deployment (S6-02) and before any real-money step (G3).

## Documentation updates
`docs/security/SECRETS_MANAGEMENT.md` (key loss and recovery), `docs/security/SECURITY_CONTROLS.md`.

## Pull request expectations
Branch `feat/39-owner-step-up`; security-critical (auth, migration with RLS and grants, new dependency): draft PR, the owner merges; external review before real capital (A7, O7).

## Risks and rollback
Owner lockout if both keys are lost; recovery via the bootstrap CLI with database access, documented. Rollback: revert.
