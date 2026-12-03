# [S2-02] Auth schema migration and `api_app` role

| Field | Value |
|---|---|
| ID | S2-02 |
| Phase | 2: Backend and owner dashboard |
| State | NOT AUTHORISED, SPEC: its phase needs the owner's written approval, and Claude Web refines it to the full ticket standard before it can be READY (docs/EXECUTION_PROTOCOL.md, sections 2 and 6) |
| GitHub | #36 (published 3 Dec 2026 on the owner's instruction, A25; label `status:not-authorised`) |
| Labels | `priority:critical`, `type:feature`, `type:security`, `area:backend` |
| Depends on | S2-01 |
| Requirements | FR-01, FR-02, NFR-03 |

## Objective
Add migration 0002 with the tables authentication needs and a least-privilege `api_app` database role.

## Business justification
Auth state must be versioned through migrations (CLAUDE.md) and protected by database grants, not only application code.

## Technical requirements
- Tables:
  - `users` (id, email unique, password_hash, created_at, disabled_at);
  - `user_roles` (user_id, role in `viewer|admin|owner`);
  - `totp_secrets` (user_id, ciphertext, created_at): encrypted at the application layer with a key from the environment, never stored in plaintext;
  - `webauthn_credentials` (credential_id, public_key, sign_count, user_id);
  - `sessions` (id hash, user_id, role_context, expires_at, revoked_at);
  - `login_attempts` (email hash, ip hash, at, success).
- Role `api_app`: SELECT, INSERT and UPDATE on the auth tables; INSERT and SELECT on `audit_log`; SELECT on `halt_state`. No DELETE on `users`, and no rights on `capital_ledger`.
- Downgrade drops cleanly. Migration 0001 is not modified.

## Implementation scope
**In:** migration, grants, migration tests.
**Out:** login logic (S2-03).

## Files or components
`db/migrations/versions/0002_auth.py`, `db/tests/test_migrations.py`.

## Dependencies
S2-01 (service settings name the encryption key).

## Security considerations
No plaintext TOTP secrets; session IDs stored as hashes; IP and email hashed in `login_attempts`, which limits personal data.

## Testing requirements
CI `database` job: upgrade, downgrade, upgrade; grant tests (denied DELETE on `users`, denied UPDATE on `audit_log`, denied any access to `capital_ledger` for `api_app`).

## Acceptance criteria
- Round-trip migration succeeds.
- Every denied grant is tested and fails with a permission error.
- Migration 0001 is unchanged.

## Definition of done
Global definition of done, with `database` job evidence.

## Documentation updates
`docs/architecture/DATABASE_ARCHITECTURE.md` (tables, roles), progress register.

## Pull request expectations
Branch `feat/<issue>-auth-schema`; migration-only PR.

## Risks and rollback
Schema mistakes are costly later. Rollback with the tested downgrade before any data exists.
