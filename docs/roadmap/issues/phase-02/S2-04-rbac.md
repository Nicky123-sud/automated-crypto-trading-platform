# [S2-04] RBAC with deny-by-default and permission-matrix tests

| Field | Value |
|---|---|
| ID | S2-04 |
| Phase | 2: Backend and owner dashboard |
| State | SPEC: Phase 2 is approved (A26). Claude Web refines this ticket to the full standard (docs/EXECUTION_PROTOCOL.md, section 6) before it can be READY |
| GitHub | #38 (published 3 Dec 2026, A25; Phase 2 approved, A26) |
| Labels | `priority:critical`, `type:security`, `area:backend` |
| Depends on | S2-03 |
| Requirements | FR-02, NEW-8 |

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
**In:** enforcement, start-up check, matrix, tests.
**Out:** the Owner step-up mechanism (S2-05).

## Files or components
`api/src/tradeapi/rbac/{roles,deps,matrix}.py`, `api/tests/rbac/test_matrix.py`.

## Dependencies
S2-03.

## Security considerations
Privilege escalation through context confusion, and missing declarations on new routes. The start-up check is the guard against forgetting.

## Testing requirements
- A parametrised test over every route × {anonymous, viewer, admin, owner} asserts the expected status for each pair.
- A test asserts that a route without a declaration makes app creation fail.

## Acceptance criteria
- The matrix test covers 100% of routes.
- Adding an undeclared route fails CI.

## Definition of done
Global definition of done.

## Documentation updates
`docs/security/SECURITY_CONTROLS.md` (permission matrix, with a test that docs and code match).

## Pull request expectations
Branch `feat/<issue>-rbac`.

## Risks and rollback
Low. Rollback: revert.
