# [S2-04] RBAC with deny-by-default and permission-matrix tests

| Field | Value |
|---|---|
| ID | S2-04 |
| Phase | 2: Backend and owner dashboard |
| State | NOT AUTHORISED, SPEC: its phase needs the owner's written approval, and Claude Web refines it to the full ticket standard before it can be READY (docs/EXECUTION_PROTOCOL.md, sections 2 and 6) |
| GitHub | #38 (published 3 Dec 2026 on the owner's instruction, A25; label `status:not-authorised`) |
| Labels | `priority:critical`, `type:security`, `area:backend` |
| Depends on | S2-03 |
| Requirements | FR-02 |

## Objective
Enforce Viewer, Admin and Owner permissions on every endpoint, denying by default, with an automatically generated test for every endpoint × role.

## Business justification
One person holds all three roles (A10). The roles separate *contexts*, so a stolen Viewer session or an Admin slip cannot perform Owner actions.

## Technical requirements
- A dependency `requires(Role.X)`. App start-up fails if any route lacks a declaration (deny by default).
- Role order: Viewer < Admin < Owner, where the session's current context counts, not the user's highest role.
- A permission table in `tradeapi/rbac/matrix.py` that is the single source for the tests and for the docs.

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
