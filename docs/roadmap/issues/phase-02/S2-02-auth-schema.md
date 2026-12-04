# [S2-02] Accounts, auth schema, row-level security and `api_app` role

| Field | Value |
|---|---|
| ID | S2-02 |
| Phase | 2: Backend and owner dashboard |
| State | **DONE** (4 Dec 2026): PR #116 merged by the owner's instruction ("merge 116") as `84010b4`, 9 of 9 CI checks green, after Claude Web's detailed review (no blocker or high finding; the MEDIUM grant finding and #115 are handled in S2-03). It was READY on 4 Dec 2026, refined after S2-01 merged (A26, A27) |
| GitHub | #36 (published 3 Dec 2026, A25; Phase 2 approved, A26) |
| Labels | `priority:critical`, `type:feature`, `type:security`, `area:backend` |
| Depends on | S2-01 (PR #112, merged). No new library: Alembic, SQLAlchemy and psycopg are already pinned |
| Requirements | FR-01, FR-02, NFR-03, NEW-8 (multi-user, ADR-012) |

## Ticket control (full standard, EXECUTION_PROTOCOL.md section 6)

| Item | Value |
|---|---|
| Branch | `feat/36-accounts-auth-schema` |
| Owner approvals | Before starting: none beyond A26, A27 and the merge of the PR that marks this ticket READY. Before merging: the owner merges after a **detailed review** (security: tenant isolation and grants) |
| Files (hypotheses, checked against `main` after PR #112) | `db/migrations/versions/0001_baseline.py` exists and is **not modified**. New `db/migrations/versions/0002_accounts_auth.py`. Extend `db/tests/test_migrations.py`; new `db/tests/test_isolation.py`. New `db/roles.py` (login-role provisioning CLI). `infra/compose/compose.yaml` and `infra/compose/.env.example` (API uses the new login role). `docs/architecture/DATABASE_ARCHITECTURE.md`. The CI `database` job already runs these tests with `REQUIRE_DB=1`: do not add or remove a required check |
| Facts from the code that shape this ticket | Migration 0001 creates `trading_app` (NOLOGIN) and the tables `audit_log`, `risk_events`, `capital_ledger` and `halt_state` (one row, `id = 1`, starts halted). The `halt_state_guard` trigger refuses a clear only when `current_user = 'trading_app'`. No application code writes the per-account tables yet, so the backfill only touches rows the migration itself created. The local API connects as `trading_owner` (S2-01 limitation), which this ticket ends. The API's `/ready` reads `alembic_version` |

### Contracts

Tables (all in `public`; UUID keys from `gen_random_uuid()`; timestamps `TIMESTAMPTZ`):

| Table | Columns | Notes |
|---|---|---|
| `accounts` | id, display_name, status `active\|disabled`, created_at | The tenancy unit. The migration creates one row named `owner` (no personal data) |
| `users` | id, email (unique, stored lower-case), password_hash, platform_role `owner\|admin\|none`, created_at, disabled_at | No user row is created by the migration (S2-03 bootstraps the owner) |
| `account_memberships` | account_id, user_id, role `account_owner\|viewer`, granted_by, created_at | Unique (account_id, user_id). At most one `account_owner` per account |
| `invitations` | id, email_hash, token_hash, invited_by, account_role, expires_at, used_at | Used by S2-13 |
| `totp_secrets` | user_id (PK), ciphertext, nonce, key_version, created_at | Application-layer encryption; never plaintext |
| `webauthn_credentials` | credential_id (PK), user_id, public_key, sign_count, created_at | |
| `sessions` | id_hash (PK), user_id, active_account_id (nullable), role_context, created_at, expires_at, revoked_at | |
| `login_attempts` | id, email_hash, ip_hash, at, success | No raw email or IP |

Changes to existing tables:

| Table | Change |
|---|---|
| `capital_ledger`, `risk_events` | Add `account_id UUID NOT NULL REFERENCES accounts`. Existing rows (none expected) are backfilled to the `owner` account |
| `audit_log` | Add `account_id UUID NULL REFERENCES accounts` (NULL means a platform event) and `actor_user_id UUID NULL` |
| `halt_state` | Reshape to one row per account plus one platform row: drop the `id = 1` key, add `account_id UUID NULL REFERENCES accounts` with a unique index treating NULL as the platform row. The existing halted row becomes the **platform** row; a halted row is created for the `owner` account. A new account's halt row is created halted (trigger on `accounts` insert) |

Row-level security:
- `ENABLE` and `FORCE ROW LEVEL SECURITY` on `capital_ledger`, `risk_events`, `audit_log`, `halt_state`, `account_memberships` and `sessions`.
- The account setting is read with `NULLIF(current_setting('app.account_id', true), '')::uuid`. If it is missing, no account rows are visible and no account rows can be written (fail closed, no error).
- Policy for account rows: `USING` and `WITH CHECK` both `account_id = <setting>`.
- Platform rows (`account_id IS NULL` in `audit_log` and `halt_state`) are readable and writable only when `current_setting('app.scope', true) = 'platform'`. Authorising that scope is the API's job (S2-04); the database only enforces it.
- The auth tables `users`, `invitations`, `totp_secrets`, `webauthn_credentials` and `login_attempts` are not account-scoped (a user can belong to several accounts). Grants protect them instead.

Roles:
- `api_app`: `NOLOGIN NOBYPASSRLS`, not the owner of any table. Grants:
  - SELECT, INSERT and UPDATE on the auth tables;
  - SELECT and INSERT on `audit_log`;
  - SELECT on `halt_state`, `accounts` and `alembic_version`;
  - SELECT on `candles`.
  It has no DELETE anywhere and no rights on `capital_ledger`.
- `trading_app` (exists): gets `NOBYPASSRLS` explicitly. Its grants are unchanged, so RLS now applies to it too. Later services set `app.account_id` per operation.
- Login role: `db/roles.py provision-api-login` is run once by the operator with the owner connection. It creates or updates `api_login` (`LOGIN NOBYPASSRLS INHERIT`, member of `api_app`) with its password taken from the `API_DB_PASSWORD` environment variable. The password is never printed or logged, and no password appears in a migration or in the repository.
- `halt_state_guard` becomes an allow-list: clearing a halt (`halted` true to false) is refused unless `current_user` is the table owner. That refuses `trading_app`, `api_app`, `api_login` and any future role. This strengthens the S1-05 guard and never loosens it.

### Failure modes

| Failure | Required behaviour |
|---|---|
| `app.account_id` not set in a transaction | No account rows visible; inserts into account tables fail the policy check (tested) |
| `app.account_id` set to account A | No row of account B is visible, insertable or updatable (tested per table) |
| Non-owner role tries to clear any halt row | Exception from the guard (tested for `trading_app`, `api_app` and `api_login`) |
| A new account is created | Its halt row exists and is halted (tested) |
| Downgrade from 0002 | Restores the 0001 shape exactly, including the single halted `id = 1` row; round trip upgrade, downgrade, upgrade passes |
| `API_DB_PASSWORD` missing when provisioning | The CLI exits non-zero, naming only the variable |
| A table with an `account_id` column lacks forced RLS | The meta-test fails (guards future migrations) |

### Implementation increments
1. Migration: new tables and constraints, with a round-trip test.
2. Add `account_id` to the existing tables, reshape `halt_state`, rewrite the guard as an allow-list, add the new-account halt trigger; tests.
3. RLS policies, `api_app` grants and `NOBYPASSRLS`; isolation and grant tests; the meta-test over `information_schema` and `pg_class.relforcerowsecurity`.
4. `db/roles.py provision-api-login`, with tests: idempotent, and the password never echoed. Compose: the API connects as `api_login`, and `.env.example` documents `API_DB_PASSWORD`.
5. Docs: DATABASE_ARCHITECTURE.md (tables, roles, RLS diagram), RUNBOOK.md (provisioning the login role), progress register, BACKLOG (`IN REVIEW`), the traceability rows FR-01, FR-02 and NEW-8.

### Test commands
```sh
uv sync --frozen
uv run ruff check . && uv run ruff format --check .
uv run mypy
uv run pytest -q
# database suites: CI `database` job, or locally with a disposable TimescaleDB:
DATABASE_URL=postgresql+psycopg://<owner>:<pw>@127.0.0.1:5432/<db> REQUIRE_DB=1 uv run pytest -q db/tests
python .github/scripts/governance_check.py && pre-commit run --all-files
```

### Evidence artefacts
The CI run link (`database` and `stack` jobs); the names of the isolation tests per table; the meta-test output; and stack evidence that `/ready` is 200 with the API connected as `api_login`.

### Migration and backward compatibility
Migration 0002 is additive except for the `halt_state` reshape, which keeps the fail-safe (everything starts halted) and is fully reversible. No production data exists. Migration 0001 is unchanged.

### Rollback
Run `alembic downgrade 0001` (tested), then revert the PR.

## Objective
Add migration 0002 with the tables that accounts and authentication need, scope every per-account table to an `account_id` protected by PostgreSQL row-level security (ADR-012), and create a least-privilege `api_app` database role, plus an `api_login` login role, that cannot bypass it.

## Business justification
Several users will trade their own exchange accounts on one platform (A27). One user must never see or affect another's data. Enforcing that in the database, not only in application code, means one missed filter cannot leak an account. Auth state must be versioned through migrations (CLAUDE.md) and protected by grants.

## Technical requirements
See Contracts above. In addition:
- No plaintext secrets in any column. Session and invitation tokens are stored as hashes. Email and IP are hashed in `login_attempts`.
- Every new table and column is created by migration 0002 only. Migration 0001 is not modified.
- No real email, name or identifier in migrations, tests or fixtures (public repository). Use `example.invalid` addresses.

## Implementation scope
**In:** migration, backfill, RLS policies, the halt reshape and guard, grants, the login-role CLI, compose wiring, migration and isolation tests, docs.
**Out:** login logic (S2-03), RBAC and setting `app.account_id` from the session (S2-04), invitations (S2-13), exchange keys (S2-14).

## Files or components
See "Files (hypotheses …)" in Ticket control.

## Dependencies
S2-01 (merged).

## Security considerations
- RLS is the second barrier between accounts, so a policy mistake is a data leak. Every per-account table has an isolation test, and a meta-test catches a forgotten table.
- The halt guard changes from a deny-list to an allow-list. Review it for the case where it would let a non-owner clear a halt.
- The login-role password comes only from the environment, at provisioning time.
- `FORCE ROW LEVEL SECURITY` also binds the table owner's non-superuser sessions. Migrations run as the owner and do not depend on policies.

## Testing requirements
CI `database` job:
- upgrade, downgrade, upgrade, with the backfill and the halt reshape checked;
- grant tests:
  - `api_app` is denied DELETE on `users` and `accounts`;
  - `api_app` is denied UPDATE on `audit_log`;
  - `api_app` is denied any access to `capital_ledger`;
  - `trading_app` and `api_app` are both denied clearing any halt;
- isolation tests: for every per-account table, a non-owner role with `app.account_id = A` sees none of B's rows and cannot insert or update a row for B; with the setting missing it sees nothing; platform rows need `app.scope = platform`;
- a meta-test that fails if a table with an `account_id` column has RLS disabled or not forced;
- the new-account halt trigger.

Unit tests: `db/roles.py` (idempotent; refuses without `API_DB_PASSWORD`; never prints the password).

CI `stack` job: the API is healthy and `/ready` is 200 while connected as `api_login`.

## Acceptance criteria
- The migration round trip succeeds, and migration 0001 is byte-for-byte unchanged.
- Every denied grant is tested and fails with a permission error.
- Every per-account table has forced RLS and a passing cross-account test, and the meta-test passes.
- No non-owner role can clear a halt (tested).
- The local stack's API no longer connects as `trading_owner`.

## Definition of done
Global definition of done ([DEFINITION_OF_DONE.md](../../../quality/DEFINITION_OF_DONE.md)), with `database` and `stack` job evidence.

## Documentation updates
`docs/architecture/DATABASE_ARCHITECTURE.md` (tables, roles, RLS), `docs/operations/RUNBOOK.md` (login-role provisioning), progress register, traceability.

## Pull request expectations
Branch `feat/36-accounts-auth-schema`. A migration-and-roles PR, with no API endpoints. Detailed review (security). The PR lists every policy and grant.

## Risks and rollback
Schema mistakes are costly later, and RLS mistakes leak data. Mitigated by the meta-test and per-table isolation tests. Rollback: the tested downgrade, before any real data exists.
