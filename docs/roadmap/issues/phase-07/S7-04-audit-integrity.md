# [S7-04] Audit-log integrity verification and tamper tests

| Field | Value |
|---|---|
| ID | S7-04 |
| Phase | 7: System validation |
| State | NOT AUTHORISED, SPEC: its phase needs the owner's written approval, and Claude Web refines it to the full ticket standard before it can be READY (docs/EXECUTION_PROTOCOL.md, sections 2 and 6) |
| GitHub | #96 (published 3 Dec 2026 on the owner's instruction, A25; label `status:not-authorised`) |
| Labels | `priority:high`, `type:security`, `area:backend` |
| Depends on | S2-06, S6-03 |
| Requirements | FR-31, owner directive (audit-log integrity) |

## Objective
Verify the audit hash chain nightly in production, anchor the daily head hash outside the database, and prove a tamper is detected.

## Business justification
S2-06 left one gap: a superuser could recompute the whole chain. External anchoring closes it.

## Technical requirements
- A nightly job runs the S2-06 verifier and alerts on failure.
- Daily head-hash anchoring to the S3 bucket with Object Lock (S6-03), and optionally to the owner's email.
- The verifier checks the chain *and* that each daily anchor matches the chain at that point.
- Tamper drill on a restored copy: edit a row as superuser, recompute the chain, and the anchor mismatch is detected.

## Implementation scope
**In:** nightly verify, anchoring, drill.
**Out:** none.

## Files or components
`api/src/tradeapi/audit/{anchor,verify}.py`, infra job, the drill report.

## Dependencies
S2-06, S6-03.

## Security considerations
The anchor bucket is write-once (Object Lock).

## Testing requirements
The tamper drill; anchor mismatch detection tests.

## Acceptance criteria
The drill detects a full-chain recomputation.

## Definition of done
Global definition of done.

## Documentation updates
`DATABASE_ARCHITECTURE.md`, `SECURITY_CONTROLS.md`.

## Pull request expectations
Branch `security/<issue>-audit-anchor`.

## Risks and rollback
Low.
