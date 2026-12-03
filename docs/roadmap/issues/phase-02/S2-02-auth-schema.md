# [S2-02] Accounts, auth schema, row-level security and `api_app` role

| Field | Value |
|---|---|
| ID | S2-02 |
| Phase | 2: Backend and owner dashboard |
| State | SPEC: Phase 2 is approved (A26). Claude Web refines this ticket to the full standard (docs/EXECUTION_PROTOCOL.md, section 6) before it can be READY |
| GitHub | #36 (published 3 Dec 2026, A25; Phase 2 approved, A26) |
| Labels | `priority:critical`, `type:feature`, `type:security`, `area:backend` |
| Depends on | S2-01 |
| Requirements | FR-01, FR-02, NFR-03, NEW-8 (multi-user, ADR-012) |

## Objective
Add migration 0002 with the tables that accounts and authentication need, scope every per-account table to an `account_id` protected by PostgreSQL row-level security (ADR-012), and create a least-privilege `api_app` database role that cannot bypass it.

## Business justification
Several users will trade their own exchange accounts on one platform (A27). One user must never see or affect another's data. Enforcing that in the database, not only in application code, means one missed filter cannot leak an account. Auth state must be versioned through migrations (CLAUDE.md) and protected by grants.

## Technical requirements
- New tables:
  - `accounts` (id, display_name, status `active|disabled`, created_at): the tenancy unit;
  - `users` (id, email unique, password_hash, platform_role `owner|admin|none`, created_at, disabled_at);
  - `account_memberships` (account_id, user_id, role `account_owner|viewer`, granted_by, created_at), unique on (account_id, user_id);
  - `invitations` (id, email hash, token hash, invited_by, account_role, expires_at, used_at): used by S2-13;
  - `totp_secrets` (user_id, ciphertext, created_at): encrypted at the application layer with a key from the environment, never stored in plaintext;
  - `webauthn_credentials` (credential_id, public_key, sign_count, user_id);
  - `sessions` (id hash, user_id, active_account_id, role_context, expires_at, revoked_at);
  - `login_attempts` (email hash, ip hash, at, success).
- Existing per-account tables gain `account_id NOT NULL REFERENCES accounts`: `capital_ledger`, `risk_events`, `halt_state`, and `audit_log` (nullable there, for platform-level events). The migration creates the owner's account first and backfills existing rows to it. Shared market-data tables (`candles`, `orderbook_snapshots`, `public_trades`) are not scoped.
- `halt_state` becomes one row per account plus one platform-wide row (`account_id` NULL). The existing `halt_state_guard` trigger behaviour (only an Owner path clears a halt) is kept for every row.
- Row-level security: `ENABLE` and `FORCE ROW LEVEL SECURITY` on every per-account table. The policy is `account_id = current_setting('app.account_id')::uuid`. If the setting is missing, no rows are visible (fail closed).
- Role `api_app`: `NOBYPASSRLS`, not the table owner. It has:
  - SELECT, INSERT and UPDATE on the auth tables;
  - INSERT and SELECT on `audit_log`;
  - SELECT on `halt_state`.
  It has no DELETE on `users` or `accounts`, and no rights on `capital_ledger`.
- Downgrade drops cleanly. Migration 0001 is not modified.

## Implementation scope
**In:** migration, backfill, RLS policies, grants, migration and isolation tests.
**Out:** login logic (S2-03).

## Files or components
`db/migrations/versions/0002_accounts_auth.py`, `db/tests/test_migrations.py`, `db/tests/test_isolation.py`.

## Dependencies
S2-01 (service settings name the encryption key).

## Security considerations
No plaintext TOTP secrets; session and invitation tokens stored as hashes; IP and email hashed in `login_attempts`, which limits personal data. Other users' personal data now exists: no real email or name appears in tests, fixtures or logs (public repository). RLS is the second barrier between accounts; a policy mistake is a data leak, so every per-account table has an isolation test.

## Testing requirements
CI `database` job:
- upgrade, downgrade, upgrade, with backfill checked;
- grant tests: denied DELETE on `users`, denied UPDATE on `audit_log`, denied any access to `capital_ledger` for `api_app`;
- isolation tests: for every per-account table, `api_app` with `app.account_id = A` sees none of B's rows and cannot insert or update a row for B; with the setting missing it sees nothing;
- a test that fails if a table with an `account_id` column has RLS disabled.

## Acceptance criteria
- Round-trip migration succeeds.
- Every denied grant is tested and fails with a permission error.
- Every per-account table has RLS forced and a passing cross-account test.
- Migration 0001 is unchanged.

## Definition of done
Global definition of done, with `database` job evidence.

## Documentation updates
`docs/architecture/DATABASE_ARCHITECTURE.md` (tables, roles, RLS), progress register.

## Pull request expectations
Branch `feat/36-accounts-auth-schema`; migration-only PR; detailed review (security).

## Risks and rollback
Schema mistakes are costly later. Rollback with the tested downgrade before any data exists.
