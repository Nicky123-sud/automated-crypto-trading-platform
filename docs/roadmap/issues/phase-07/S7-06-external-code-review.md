# [S7-06] External independent code review (O7)

| Field | Value |
|---|---|
| ID | S7-06 |
| Phase | 7: System validation |
| State | NOT AUTHORISED, SPEC: its phase needs the owner's written approval, and Claude Web refines it to the full ticket standard before it can be READY (docs/EXECUTION_PROTOCOL.md, sections 2 and 6) |
| GitHub | #98 (published 3 Dec 2026 on the owner's instruction, A25; label `status:not-authorised`) |
| Labels | `priority:critical`, `type:security`, `needs:owner-decision`, `status:blocked` |
| Depends on | O7: owner names and engages an external reviewer |
| Requirements | A7, A18, blueprint A4 (human review from outside) |

## Objective
An external engineer reviews the risk, execution, key-handling and auth code. Every finding is tracked to closure or to the owner's written acceptance.

## Business justification
Claude writes the code and the owner cannot be an independent reviewer of it. A23 (owner merges) does not remove that risk until this review happens.

## Technical requirements
Claude prepares the review package:
- scope: `risk/`, `engine/` execution and strategy base, `libs/tradecore/`, `api/` auth and halt, `watchdog/`, the IAM Terraform;
- the threat model, the S7-03 report, the adversarial suite results, the architecture docs;
- a commit range.

Findings are filed as issues (`type:security`) and fixed through normal PRs. The reviewer's sign-off is recorded in `docs/reports/SECURITY_REPORTS/`.

## Implementation scope
**In:** the package, finding tracking, fixes.
**Out:** choosing or paying the reviewer (owner).

## Files or components
`docs/reports/SECURITY_REPORTS/external-review-package.md`, the sign-off record.

## Dependencies
O7.

## Security considerations
The reviewer gets read access to the public repo only; no credentials.

## Testing requirements
Each fix includes a regression test.

## Acceptance criteria
The reviewer's sign-off is recorded, and every critical or high finding is fixed or accepted in writing by the owner.

## Definition of done
Global definition of done.

## Documentation updates
Decision register (O7 resolved).

## Pull request expectations
One PR per finding fix.

## Risks and rollback
Reviewer lead time: engage during Phase 5 or 6.
