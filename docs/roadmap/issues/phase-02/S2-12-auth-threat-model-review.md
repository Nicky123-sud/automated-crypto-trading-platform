# [S2-12] Auth threat-model update and phase security review

| Field | Value |
|---|---|
| ID | S2-12 |
| Phase | 2: Backend and owner dashboard |
| State | NOT AUTHORISED, SPEC: its phase needs the owner's written approval, and Claude Web refines it to the full ticket standard before it can be READY (docs/EXECUTION_PROTOCOL.md, sections 2 and 6) |
| GitHub | #46 (published 3 Dec 2026 on the owner's instruction, A25; label `status:not-authorised`) |
| Labels | `priority:high`, `type:security`, `type:documentation` |
| Depends on | S2-01..S2-11 |
| Requirements | NEW-5, A18 (preparation) |

## Objective
Update the threat model for the new API and dashboard surface, run an internal review against it, and prepare the package for the external reviewer (O7).

## Business justification
Auth code is in the external-review scope (A7). A prepared package shortens and cheapens that review.

## Technical requirements
- [THREAT_MODEL.md](../../../security/THREAT_MODEL.md): STRIDE rows for login, session, step-up, audit, WebSocket and headers, each mapped to a control and a test.
- Internal review checklist (OWASP ASVS Level 2 sections V2 authentication, V3 session management, V4 access control, V7 errors and logging); every item marked pass, fail or N/A with evidence.
- Every finding is filed as a GitHub issue (`type:security`); nothing is hidden.
- `docs/reports/SECURITY_REPORTS/phase-02-review.md`.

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
