# [S7-07] External penetration test (O8)

| Field | Value |
|---|---|
| ID | S7-07 |
| Phase | 7: System validation |
| State | NOT AUTHORISED, SPEC: its phase needs the owner's written approval, and Claude Web refines it to the full ticket standard before it can be READY (docs/EXECUTION_PROTOCOL.md, sections 2 and 6) |
| GitHub | #99 (published 3 Dec 2026 on the owner's instruction, A25; label `status:not-authorised`) |
| Labels | `priority:critical`, `type:security`, `needs:owner-decision`, `status:blocked` |
| Depends on | O8: owner names the provider and budget |
| Requirements | A7, blueprint A4 / D8 |

## Objective
An external penetration test of the dashboard, the API and the AWS configuration of the deployed dry-run system, with findings fixed and re-tested.

## Business justification
A7 makes an external pen test a precondition for real capital.

## Technical requirements
- A scope document and rules of engagement written for the owner to sign with the provider. Testnet keys only; dry-run only. An AWS pen-test policy check is included.
- Findings are filed as issues, fixed, and re-tested by the provider.
- The report is stored privately; a redacted summary goes in `docs/reports/SECURITY_REPORTS/`.

## Implementation scope
**In:** scope document, coordination, fixes.
**Out:** contracting (owner).

## Files or components
`docs/reports/SECURITY_REPORTS/pentest-scope.md`, the summary.

## Dependencies
O8.

## Security considerations
Testers never receive production credentials. Unfixed findings are not described publicly in exploitable detail.

## Testing requirements
A regression test for each fixed finding.

## Acceptance criteria
- The provider's re-test confirms the fixes.
- No open critical or high findings, or the owner has accepted them in writing.

## Definition of done
Global definition of done.

## Documentation updates
Decision register (O8 resolved).

## Pull request expectations
One PR per finding fix.

## Risks and rollback
Cost and lead time are owner decisions.
