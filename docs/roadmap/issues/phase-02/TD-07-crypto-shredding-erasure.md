# [TD-07] Personal-data erasure by crypto-shredding

| Field | Value |
|---|---|
| ID | TD-07 |
| Phase | 2: Backend and owner dashboard (technical debt from the review of PR #138, S2-06) |
| State | **READY** (8 Dec 2026: the owner approved crypto-shredding with nine acceptance conditions, A48, and named TD-07 for implementation). Works after S2-13a in the Phase 2 track |
| GitHub | #140 |
| Labels | `priority:high`, `type:security`, `area:backend`, `area:database` |
| Depends on | S2-06 (DONE); S2-13a (#110, PR #171): invitations create users, so they must create the user's data key; stack on it while unmerged. TD-07 reworks S2-13a's email lookups (acceptance, viewer grant, users list) onto the blind index and the per-user DEK. Design decided by the owner (A48, 8 Dec 2026). O22 (legal opinion, retention periods, ODPC registration) stays open and does not block this ticket |
| Blocks | S2-14 (#111): exchange keys and any later personal data use the per-user data key |
| Requirements | FR-01, FR-02, FR-31, NEW-8, NFR-03; Kenya Data Protection Act 2019 (via O22) |

## Ticket control (full standard, EXECUTION_PROTOCOL.md section 6)

Refined by Claude Web on 8 Dec 2026 after the owner chose crypto-shredding on the decision card (06:47 UTC) and wrote the acceptance conditions (06:47:59 UTC), both recorded as A48. **Every PR waits for the owner's "merge N" (A47).** Testnet-only and paper-trading restrictions are unchanged.

### Owner's acceptance conditions (A48, binding)
1. Personal data is encrypted at rest using per-user encryption keys.
2. Erasure destroys the user's wrapped data encryption key and prevents recovery.
3. No plaintext personal information appears in application logs, audit events or error reports.
4. The append-only, tamper-evident audit chain is preserved without retaining unnecessary personal information.
5. The erasure operation is audited using a non-identifying reference.
6. The erasure design covers backups, caches, exports and derived personal data.
7. Erasure requests have authorization, verification, idempotency and failure handling.
8. Financial records and legally required records are never silently deleted. Retention exceptions are documented and approved after legal review.
9. Key lifecycle, rotation, destruction, recovery limitations and operational procedures are documented.

Also from the owner: do not invent statutory retention periods; retention schedules are configurable and pending qualified legal review; comprehensive automated tests prove that erased personal data cannot be recovered and that audit integrity remains intact.

| Item | Value |
|---|---|
| Branch | `feat/140-crypto-shredding` |
| Owner approvals | Before starting: none (A48). Before merging: **critical** (auth, crypto, key handling, a migration that alters data): the owner's "merge N" |
| New dependencies | None: `cryptography` (AES-GCM) is already approved |
| New secret | `PII_KEK` (standard base64 of 32 bytes), separate from `TOTP_KEK` and `AUTH_HMAC_KEY`; same handling as `TOTP_KEK` (settings validation, never echoed, never logged, never committed). A cloud KMS for production is a later, separately approved step (S6) |
| Migration | Yes, the next free revision. Adds `user_data_keys`, encrypts existing `users.email` and `accounts.display_name` in place, adds the email blind index, and changes `auth_user_by_email`. Alters data: the downgrade decrypts back with `PII_KEK` and is tested |
| Facts from the code | `users.email` is plain text and UNIQUE (0002); `auth_user_by_email` and `auth_user_by_id` read it (0004); TOTP secrets are AES-GCM under `TOTP_KEK` with the user id as AAD (`api/src/tradeapi/auth/crypto.py`); login attempts hold only HMACs of email and IP; `audit_log.actor_user_id` references `users` and audit rows are hash-chained and immutable (0005) |

### Decisions (A48 and refinement)
1. **One data key per user.** A random 256-bit data key (DEK) per user, stored only wrapped: AES-GCM under `PII_KEK`, AAD = user id and key version, in `user_data_keys (user_id PK, wrapped_dek, nonce, kek_version, created_at, destroyed_at)`. RLS: only the auth functions and the erasure function reach it (SECURITY DEFINER, narrow grants).
2. **Personal fields are encrypted under the DEK** with AES-GCM, AAD = user id and column name. *Corrected 8 Dec 2026 (Claude Web review of PR #171): `users` has no `display_name` column; the only personal column on `users` is `email`.* In scope:
   - `users.email`: encrypted under the user's DEK (blind index below for lookups).
   - `accounts.display_name`: free text a person chooses, so it may hold their name. Encrypted under the account owner's DEK and decrypted server-side for members; after the owner's erasure it reads "Erased account".
   - `invitations.account_display_name` (added by S2-13a, 0007): cleared when the invitation is accepted (the name moves to the account) or expires, and never kept longer than 72 hours.
   - `invitations.email_hash` of used invitations: removed on the invitee's erasure (derived data, condition 6).
   - The TOTP provisioning URI (it contains the email) is returned once at acceptance and never stored or logged (test).
   - S2-14 exchange keys and every later personal field use the same per-user DEK. TOTP secrets and WebAuthn credentials are deleted on erasure, so they keep their current protection.
3. **Login lookup by blind index:** `users.email_hash = HMAC-SHA-256(AUTH_HMAC_KEY, "email:" + normalised email)`, UNIQUE where not NULL; `auth_user_by_email` takes the hash. The plain-text email column is removed.
4. **Erasure** (conditions 2, 5, 7) (`POST /api/v1/admin/users/{id}/erase`, platform owner only, `step_up("user.erase")` bound to the user id, an idempotency key, one transaction, audit row last): verify the target exists and is not the last platform owner; disable the user; revoke sessions; delete TOTP secrets, WebAuthn credentials, open invitations and the user's login attempts (by email hash); set `email_hash` to NULL; destroy the DEK (overwrite and delete the wrapped key, set `destroyed_at`); set `users.erased_at`. The user id stays, so audit rows and their chain are untouched. Erasure is idempotent (a repeat returns the first result) and irreversible. The audit row and the erasure ledger carry a random `erasure_ref` (UUID), never the email or name; the request and its outcome are recorded against that reference.
5. **No plaintext personal data in logs, audit events or error reports (condition 3):** the log redaction (TD-02 rule) covers email, name, IP and key material, and error responses never echo submitted personal data (tests). **Audit details hold no personal data (condition 4):** a database CHECK or trigger refuses `audit_log.details` keys named like email, name, ip, phone or address, and a test proves it; existing writers are checked.
6. **Backups, caches, exports and derived data (condition 6):**
   - Caches: Redis holds no personal data today; the PR proves it (key scan test) and any session or user cache entry for the user is deleted on erasure.
   - Exports and reports: none contain personal data today; the rule "exports carry user ids only, never email or name" is written in SECURITY_CONTROLS and tested where an export exists.
   - Derived data: email and IP HMACs (`users.email_hash`, `login_attempts`) are removed for the user; nothing else is derived from personal data (the PR lists every column it checked).
   - Backups: see the next item.
   **Erased users stay erased after a restore:** an `erasure_ledger (user_id, erased_at)` with no personal data is kept, and the restore runbook re-applies every erasure in it before the service starts. Backups keep a wrapped DEK until they expire; the backup retention period is set with O22 and written in the runbook.
8. **Retention (condition 8):** financial and trading records (orders, fills, capital ledger, risk events, audit log) are never deleted by erasure; they keep the user id only. A configurable retention schedule (`config/retention.example.toml`, every period `pending-legal-review`, no default period) lists each record type and its legal-basis field, to be filled and approved after the O22 legal review. No statutory period is invented. Nothing is deleted by retention in this ticket.
9. **Key lifecycle (condition 9):** a key-management section in SECRETS_MANAGEMENT covers DEK creation, KEK rotation (new `kek_version`, re-wrap every live DEK, old KEK destroyed after re-wrap), DEK destruction, backup of `PII_KEK`, and recovery limits: a destroyed DEK cannot be recovered by anyone, and a lost `PII_KEK` makes every user's personal data unreadable.
10. **Reading an erased user** gives "erased" (never a decryption error leaked to the client) in every API and screen.

### Failure modes
| Failure | Behaviour |
|---|---|
| `PII_KEK` missing or malformed | The API refuses to start (settings validation), as with `TOTP_KEK` |
| DEK unwrap fails (wrong KEK, tampered row) | The request fails closed with a logged integrity error, no data returned |
| Erasure interrupted | Single transaction: either everything above happens or nothing does |
| Erasing the last platform owner | Refused |
| Migration finds a row it cannot encrypt | The upgrade aborts and changes nothing |

### Test commands
```sh
uv run ruff check . && uv run mypy && uv run pytest -q api/tests --cov=tradeapi --cov-fail-under=90
DATABASE_URL=... REQUIRE_DB=1 uv run pytest -q db/tests api/tests
uv run alembic upgrade head && uv run alembic downgrade -1 && uv run alembic upgrade head   # with PII_KEK set
```

### Acceptance criteria
- After erasure, no stored value (database tables including `login_attempts`, Redis, logs captured in the test) can be decrypted or linked back to the person's email or name, even with `PII_KEK` and `AUTH_HMAC_KEY` available, and the audit chain still verifies end to end (tests).
- The erasure is audited under a random `erasure_ref` only; a repeated request is idempotent; an unauthorised, unverified or last-owner request is refused (tests).
- Financial and trading records for the erased user remain, with the user id only (test).
- Retention schedule file present with every period `pending-legal-review`; key-lifecycle and restore procedures documented.
- Login, invitations and the owner bootstrap work with the blind index; a duplicate email is still refused.
- `audit_log.details` with a personal-data key is refused (test).
- The migration round trip (up, down, up) preserves every user's email and every account's display name exactly.
- A cross-account test: an account owner cannot erase or read another user's data; only the platform owner can erase.

### Evidence artefacts
CI run link; migration round-trip output; the erasure test output; the updated restore runbook section.

### Rollback
Before any erasure has run: revert and downgrade (decrypts back). After an erasure: the erased data is gone by design; reverting restores code only.

## Objective
Let a user's personal data be erased on request while the hash-chained audit log stays intact, by encrypting personal data under a per-user key and destroying that key.

## Business justification
Other users (A27) will hold accounts. Kenya's Data Protection Act 2019 gives them erasure rights, and the audit log (FR-31) can be neither edited nor deleted. Crypto-shredding satisfies both; the owner chose it on 8 Dec 2026 (A48).

## Technical requirements
See Ticket control decisions 1 to 7.

## Implementation scope
**In:** data-key table, encryption of the email and account display names, blind index, erasure endpoint, audit-details guard, erasure ledger, runbook and docs.
**Out:** retention periods and the legal basis (O22, S8-01); a production KMS (S6); the erasure screen (after S2-05b and S2-13b).

## Files or components
`api/src/tradeapi/auth/crypto.py` (DEK helpers), `api/src/tradeapi/settings.py`, `api/src/tradeapi/admin/erase.py`, `api/src/tradeapi/bootstrap_owner.py`, `db/migrations/versions/00NN_crypto_shredding.py`, `db/tests/`, `api/tests/`, `docs/security/SECRETS_MANAGEMENT.md`, `docs/security/SECURITY_CONTROLS.md`, the backup and restore runbook.

## Dependencies
S2-06 (DONE), S2-13a; A48.

## Security considerations
`PII_KEK` never leaves the server environment and is never in Git or CI secrets (CI generates a throwaway key per run). No personal data in logs (TD-02 rule) or audit details. Erasure needs the platform owner's hardware-key step-up.

## Testing requirements
As in the acceptance criteria, plus: tampered wrapped key fails closed; erasure is idempotent; last owner cannot be erased.

## Acceptance criteria
See Ticket control.

## Definition of done
Global definition of done.

## Documentation updates
SECRETS_MANAGEMENT (new `PII_KEK`), SECURITY_CONTROLS (erasure control and residual risk: backups until expiry), DEVELOPMENT_SETUP (new variable), the restore runbook, progress register.

## Pull request expectations
Branch `feat/140-crypto-shredding`; draft; owner's "merge N".

## Risks and rollback
Losing `PII_KEK` makes every user's personal data unreadable: the key needs the same offline backup as `TOTP_KEK` (owner). Rollback: see Ticket control.
