# [S8-04] Small-live daily review procedure and G4 report

| Field | Value |
|---|---|
| ID | S8-04 |
| Phase | 8: Small-live readiness (separate owner decision) |
| State | NOT AUTHORISED, SPEC: its phase needs the owner's written approval, and Claude Web refines it to the full ticket standard before it can be READY (docs/EXECUTION_PROTOCOL.md, sections 2 and 6) |
| GitHub | #104 (published 3 Dec 2026 on the owner's instruction, A25; label `status:not-authorised`) |
| Labels | `priority:high`, `type:documentation`, `needs:owner-decision`, `status:blocked` |
| Depends on | S8-03 merged by the owner; the owner has chosen to start small live |
| Requirements | G4 |

## Objective
Define the owner's daily review during small-live operation, and produce the G4 report after 4+ weeks.

## Business justification
G4 requires evidence that slippage, fees and limits behaved as modelled with real money.

## Technical requirements
- `docs/operations/DAILY_REVIEW.md`: a checklist (reconciliation status, alerts, halts, slippage versus model, fees, drawdown versus floor, watchdog findings).
- The weekly G4 tracking report is automated (S6-09 report, live source).
- `docs/reports/RELEASE_REPORTS/g4-report.md` after at least 4 weeks.

## Implementation scope
**In:** procedure, report template, report.
**Out:** any capital decision.

## Files or components
As above.

## Dependencies
S8-03.

## Security considerations
Real balances never go into the public repo; the report is redacted.

## Testing requirements
None.

## Acceptance criteria
The G4 report states each criterion's status.

## Definition of done
The owner records the G4 decision.

## Documentation updates
Decision register.

## Pull request expectations
Branch `docs/<issue>-daily-review`.

## Risks and rollback
Real losses are possible. The halt and the kill switch remain the controls.
