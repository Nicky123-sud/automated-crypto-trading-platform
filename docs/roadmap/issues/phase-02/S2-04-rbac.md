# [S2-04] RBAC with deny-by-default and permission-matrix tests

| Field | Value |
|---|---|
| ID | S2-04 |
| Phase | 2: Backend and owner dashboard |
| State | **READY** (7 Dec 2026, Claude Web, A38 batch after PR #132 merged as `15a9818`). Refined in PR #136 |
| GitHub | #38 (published 3 Dec 2026, A25; Phase 2 approved, A26) |
| Labels | `priority:critical`, `type:security`, `area:backend` |
| Depends on | S2-03 (merged, `f6b8ec2`) |
| Requirements | FR-02, NEW-8 |

## Ticket control (full standard, EXECUTION_PROTOCOL.md section 6)

Refined by Claude Web on 7 Dec 2026 against `main` at `64f48d5`. Marked READY by Claude Web on 7 Dec 2026 (A38 batch: S2-04, then S2-06).

| Item | Value |
|---|---|
| Branch | `feat/38-rbac` |
| Owner approvals | Before starting: none (Phase 2 approved, A26; no new library). Before merging: a **detailed review** (authorisation, grants) and the owner's "merge N": the PR changes grants in a migration and touches auth, so it is critical (A34, #125) |
| Files (hypotheses, checked against `main` at `64f48d5`) | New `api/src/tradeapi/rbac/{__init__,roles,deps,matrix}.py`; new `api/src/tradeapi/db.py` helpers `account_tx` and `platform_tx` if no equivalent exists; `api/src/tradeapi/app.py` (start-up check after routers are mounted); `api/src/tradeapi/health.py` and `api/src/tradeapi/auth/routes.py` (declare each route); `api/src/tradeapi/auth/sessions.py` (`user_by_email`, `user_by_id` call the new functions). New `db/migrations/versions/0004_users_lookup.py`; `db/tests/test_isolation.py` (line ~380 `test_api_app_allowed_reads_and_writes` reads `users` directly as `api_app` and must change), `db/tests/test_migrations.py`. New `api/tests/rbac/test_matrix.py`, `api/tests/rbac/test_startup_check.py`. `docs/security/SECURITY_CONTROLS.md`, `docs/architecture/DATABASE_ARCHITECTURE.md` |
| Facts from the code that shape this ticket | Routes today: `GET /api/v1/health`, `GET /api/v1/ready` (health.py); `GET /auth/csrf`, `POST /auth/login`, `/totp`, `/account`, `/context`, `/logout` (auth/routes.py). No route reads account data yet, so the matrix needs probe routes for the account and platform scopes. Schema: `users.platform_role IN ('owner','admin','none')`; `account_memberships.role IN ('account_owner','viewer')`; `sessions.role_context IN ('pending_totp','viewer','admin')` (`owner` arrives with S2-05). `find_session` sets `app.user_id` from the session row before `user_by_id` runs. `audit_log` platform rows need `app.scope = 'platform'`; S2-03 deliberately never sets it, and this ticket decides who may. `users` has no RLS and `api_app` still has `SELECT` on it (0003 revoked only INSERT and UPDATE), so `api_app` can read every `password_hash` (review note on #38) |

### Decisions taken in this refinement (technical, inside ADR-012; no owner decision needed)
1. **Principals.** The matrix uses six principals: anonymous; pending (a `pending_totp` session); account viewer (viewer context, membership role `viewer`); account owner (viewer context, membership role `account_owner`); platform admin (admin context, `platform_role = 'admin'`); platform owner (admin context, `platform_role = 'owner'`). Each signed-in principal is tested against its own account and another account. This supersedes the four-role list in "Testing requirements" below. The session's current context counts, never the user's highest role.
2. **Declarations.** Every route declares exactly one of: `public`, `pending`, `session` (any signed-in context, no account scope), `account_viewer`, `account_owner`, `platform_admin`, `platform_owner`. Account declarations take the account only from `sessions.active_account_id`; platform declarations need the admin context. Owner actions that also need a hardware-key step-up get it from S2-05; this ticket only provides the declaration.
3. **Database context per declaration.** `account_*` handlers run in `account_tx(session)`, which sets `app.user_id` and `app.account_id` with `set_config(..., true)` from the session. `platform_*` handlers run in `platform_tx(session)`, which sets `app.user_id` and `app.scope = 'platform'` and never `app.account_id`. No handler sets these settings itself.
4. **Users lookup in scope (review note on #38).** Migration `0004_users_lookup` revokes `SELECT ON users FROM api_app` and adds two functions, each `SECURITY DEFINER`, owned by the table owner, `SET search_path = pg_catalog, public`, `REVOKE ALL ... FROM PUBLIC`, `GRANT EXECUTE ... TO api_app`:
   - `auth_user_by_email(email text)` returns at most one row `(id, password_hash, platform_role, disabled boolean)`; used only by `POST /auth/login`.
   - `auth_user_by_id(id uuid)` returns at most one row `(id, email, platform_role, disabled boolean)`, **without** `password_hash`, and only when `id = app_user_id()`; otherwise no row.
   `UserRow` loses `password_hash` on the id path. Foreign-key checks and the owner bootstrap are unaffected (they run as the table owner).

### Contracts

Migration `0004_users_lookup` (revises `0003`; earlier migrations are **not modified**):

| Change | Detail |
|---|---|
| Grants on `users` | `REVOKE SELECT ON users FROM api_app` (no table privilege left for `api_app`) |
| `auth_user_by_email(text)` | As decision 4 |
| `auth_user_by_id(uuid)` | As decision 4; returns nothing unless `app.user_id` equals the argument |
| Downgrade | `GRANT SELECT ON users TO api_app`; drops both functions |

Python contracts: `tradeapi.rbac.roles.Declaration` (the seven values above); `requires(declaration)` FastAPI dependency; `tradeapi.rbac.matrix.MATRIX: dict[Declaration, frozenset[Principal]]`, the single source for tests and the SECURITY_CONTROLS table. Status codes: no or invalid session 401; signed in but not allowed 403; another account's data never returned (the account comes only from the session). No new endpoint.

### Failure modes

| Failure | Required behaviour |
|---|---|
| A route has no declaration, or two | App creation raises at start-up; the test client cannot start (deny by default) |
| `account_*` route with `active_account_id` NULL | 403 `no_active_account`; no database work |
| Membership removed while the session lives | 403 on the next account route (membership re-checked in `account_tx`) |
| `app.account_id` not set in a transaction | RLS returns no rows and refuses writes (tested at the database level) |
| `auth_user_by_id` called without `app.user_id`, or with another id | No row; the caller answers 401 |
| Platform admin calls an account route for an account they are not a member of | 403; no account data |
| Malformed session context value | 401 (fail closed) |

### Implementation increments
1. Migration 0004 with database tests: `api_app` cannot `SELECT` from `users`; each function returns at most one row; `auth_user_by_id` returns nothing without or with a different `app.user_id`; neither function is executable by `trading_app`, `api_login` without `api_app`, or PUBLIC; round trip to 0003. Update `test_api_app_allowed_reads_and_writes`.
2. `sessions.py` uses the functions; S2-03 auth tests still pass.
3. `rbac/roles.py`, `deps.py`, `matrix.py`; declare every existing route; start-up check.
4. `account_tx` / `platform_tx`; probe routes mounted only in the test app; matrix test.
5. Docs: SECURITY_CONTROLS (matrix table generated from `MATRIX`, with a test that the doc and code match), DATABASE_ARCHITECTURE (0004), progress register, BACKLOG.

### Migration and backward compatibility
Removes one grant; the only `api_app` reads of `users` are the two lookups in `sessions.py`, which move to the functions in the same PR. Fully reversible to 0003.

### Test commands
```sh
uv sync --frozen
uv run ruff check . && uv run ruff format --check .
uv run mypy
uv run pytest -q
uv run pytest api/tests --cov=tradeapi --cov-fail-under=90
DATABASE_URL=postgresql+psycopg://<owner>:<pw>@127.0.0.1:5432/<db> REQUIRE_DB=1 uv run pytest -q db/tests api/tests
python .github/scripts/governance_check.py && pre-commit run --all-files
```

### Evidence artefacts
CI run link (all checks green on the head commit); the matrix test's case count (routes x principals x own/other) from the CI log; the names of the new grant and function tests; `tradeapi` coverage figure (>= 90%).

### Rollback
Revert the PR and run the 0004 downgrade; the S2-03 behaviour returns unchanged.

## Objective
Enforce Viewer, Admin and Owner permissions on every endpoint, denying by default, with an automatically generated test for every endpoint × role.

## Business justification
Several people use the platform, each with their own account (A27, ADR-012). Roles separate people and accounts, and also contexts, so a stolen Viewer session, an Admin slip or another user cannot perform an account owner's or the platform owner's actions.

## Technical requirements
- A dependency `requires(Role.X)`. App start-up fails if any route lacks a declaration (deny by default).
- Role order: Viewer < Admin < Owner, where the session's current context counts, not the user's highest role.
- A permission table in `tradeapi/rbac/matrix.py` that is the single source for the tests and for the docs.


## Multi-user requirements (ADR-012, A27)
- Every route declares a role **and** a scope: `platform` (platform owner or admin) or `account` (account owner or viewer of the session's `active_account_id`).
- Account-scoped handlers get the account only from the session, never from a request parameter. Every database transaction sets `app.account_id` from it, so row-level security (S2-02) applies.
- The platform admin role reads no account's balances, orders, ledger or keys. The platform owner can halt every account but cannot read any exchange secret.
- The matrix test runs every route × {anonymous, viewer, account owner, platform admin, platform owner} × {own account, other account}. Every "other account" case must be denied or return no data.
- The business justification changes: several people use the platform (A27), so roles now separate people as well as contexts.

## Implementation scope
**In:** enforcement, start-up check, matrix, tests, and the `users` lookup functions (migration 0004, review note on #38).
**Out:** the Owner step-up mechanism (S2-05).

## Files or components
`api/src/tradeapi/rbac/{roles,deps,matrix}.py`, `api/tests/rbac/test_matrix.py`, `db/migrations/versions/0004_users_lookup.py` (full list under Ticket control).

## Dependencies
S2-03.

## Security considerations
Privilege escalation through context confusion, and missing declarations on new routes. The start-up check is the guard against forgetting.

## Testing requirements
- A parametrised test over every route × the six principals of decision 1 × {own account, other account} asserts the expected status for each case (supersedes the earlier four-role list).
- Database tests for migration 0004 (increment 1).
- A test asserts that a route without a declaration makes app creation fail.

## Acceptance criteria
- The matrix test covers 100% of routes, for every principal and for own and other account.
- Adding an undeclared route fails CI.
- Every other-account case is denied or returns no data.
- The platform admin cannot read any account's balances, orders, ledger or keys (probe routes).
- `api_app` cannot `SELECT` from `users`; `auth_user_by_id` never returns `password_hash` or another user's row.
- The SECURITY_CONTROLS permission table matches `MATRIX` (test).

## Definition of done
Global definition of done, plus the evidence artefacts under Ticket control and the owner's merge.

## Documentation updates
`docs/security/SECURITY_CONTROLS.md` (permission matrix, with a test that docs and code match).

## Pull request expectations
Branch `feat/38-rbac`. Critical (grants migration, auth): draft PR, detailed review, the owner merges.

## Risks and rollback
Medium: a wrong declaration could lock users out or expose a route; the start-up check and the matrix test guard both. Rollback: revert and run the 0004 downgrade.
