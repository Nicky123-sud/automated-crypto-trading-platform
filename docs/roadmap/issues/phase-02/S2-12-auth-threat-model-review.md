# [S2-12] Auth threat-model update and phase security review

| Field | Value |
|---|---|
| ID | S2-12 |
| Phase | 2: Backend and owner dashboard |
| State | Part A **DONE** (PR #256, `9f4c60e`); Part B **IN REVIEW** (25 Dec 2026) |
| GitHub | #46 (published 3 Dec 2026, A25; Phase 2 approved, A26) |
| Labels | `priority:high`, `type:security`, `type:documentation` |
| Depends on | S2-01..S2-11 |
| Requirements | NEW-5, A18 (preparation), NEW-8 |

## Ticket control (full standard, EXECUTION_PROTOCOL.md section 6)

### Part A: API and tenant-isolation threat model and internal review (DONE, PR #256, `9f4c60e`)

| Item | Value |
|---|---|
| Branch / PR | `docs/46-threat-model-api`, PR #256 (merged 14 Dec 2026 on the owner's instruction) |
| Critical? | No: documentation, not a governance document |
| Scope | The backend surface merged on `main` at `1eddd46`: login, TOTP, the WebAuthn step-up, sessions, invitations, exchange keys, the audit chain, crypto-shredding, RLS, RBAC, the throttle and no-lockout rule, the price endpoints and WebSocket relay, the risk service's caller authentication and approval contract |
| Deliverables | `docs/security/THREAT_MODEL.md` section 5 (STRIDE rows A-1 to A-30, each with control, test and residual risk); `docs/reports/SECURITY_REPORTS/phase-02-review.md` (OWASP ASVS 4.0.3 L2 V2, V3, V4 with the multi-tenant items, V7; pass, fail or N/A with evidence; O7's status: not named); `docs/security/SECURITY_CONTROLS.md` 5.6 (links) |
| Findings | #254 (ASVS V2 credential lifecycle, TD-31) and #255 (ASVS V3 session lifetime and listing, TD-32), by class only; nothing fixed in Part A |
| Evidence | 188 `file::test` citations checked against `main`, 0 missing; CI 11/11 |
| Rollback | Revert PR #256 |

### Part B: the screens, headers and CSP, and the package for O7 (after #181)

| Item | Value |
|---|---|
| Deliverables (25 Dec 2026) | `docs/security/THREAT_MODEL.md` section 6 (B-1 to B-30, and every API route mapped to its rows); `phase-02-review.md` Part B (16 ASVS rows on screens and headers, three password-field items); `docs/reports/SECURITY_REPORTS/external-review-package.md` |
| O7 | **Not named.** The package is prepared, not sent |
| Finding | #382 (TD-55); nothing fixed here |
| Start when | #181 (S2-11) merged and the screens S2-05b, S2-13b and S2-14b exist; not in batch 11e |
| Scope | STRIDE rows and ASVS items for the dashboard screens; a review of the response headers and the CSP as deployed by the web server; the package handed to the external reviewer (O7): scope, threat model, review, open findings, how to run the tests |
| Owner approvals | Naming O7 (the external reviewer) before the package is sent |
| Acceptance | Every Phase 2 screen in the threat model; headers and CSP checked against the ASVS V14 items that apply; the package complete; O7's status stated |
| Rollback | Revert |

## Objective
Update the threat model for the new API and dashboard surface, run an internal review against it, and prepare the package for the external reviewer (O7).

## Business justification
Auth code is in the external-review scope (A7). A prepared package shortens and cheapens that review.

## Technical requirements
- [THREAT_MODEL.md](../../../security/THREAT_MODEL.md): STRIDE rows for login, session, step-up, audit, WebSocket and headers, each mapped to a control and a test.
- Internal review checklist (OWASP ASVS Level 2 sections V2 authentication, V3 session management, V4 access control, V7 errors and logging); every item marked pass, fail or N/A with evidence.
- Every finding is filed as a GitHub issue (`type:security`); nothing is hidden.
- `docs/reports/SECURITY_REPORTS/phase-02-review.md`.


## Multi-user requirements (ADR-012, A27)
- The threat model and review cover tenant isolation: cross-account reads and writes, key exposure between users, RLS bypass, invitation abuse and account switching (ASVS V4 multi-tenant items).

## Implementation scope
**In:** documentation, checklist, findings filed as issues.
**Out:** fixing findings (each one is its own issue).

## Files or components
`docs/security/THREAT_MODEL.md`, `docs/reports/SECURITY_REPORTS/phase-02-review.md`.

## Dependencies
All other S2 issues.

## Security considerations
The repository is public: describe the vulnerability class of an unfixed finding, not a working exploit, until it is fixed.

## Testing requirements
Each threat row links to an existing test, or to an issue that will add one.

## Acceptance criteria
- Every Phase 2 endpoint appears in the threat model.
- The checklist is complete.
- Findings are filed.
- The status of O7 (reviewer named or not) is stated.

## Definition of done
Global definition of done; the Phase 2 completion report references this review.

## Documentation updates
As above, plus the progress register.

## Pull request expectations
Branch `docs/<issue>-phase2-security-review`.

## Risks and rollback
None. Documentation only.
