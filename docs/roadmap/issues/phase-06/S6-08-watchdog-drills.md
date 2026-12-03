# [S6-08] Watchdog drills

| Field | Value |
|---|---|
| ID | S6-08 |
| Phase | 6: Paper trading and operational monitoring |
| State | NOT AUTHORISED, SPEC: its phase needs the owner's written approval, and Claude Web refines it to the full ticket standard before it can be READY (docs/EXECUTION_PROTOCOL.md, sections 2 and 6) |
| GitHub | #90 (published 3 Dec 2026 on the owner's instruction, A25; label `status:not-authorised`) |
| Labels | `priority:critical`, `type:testing`, `area:infrastructure` |
| Depends on | S6-06, S6-07, S6-04 |
| Requirements | A7 (watchdog testing before real capital), ADR-004 |

## Objective
Run each watchdog drill on the deployed dry-run stack and record pass or fail against the criteria.

## Business justification
A7 makes watchdog testing a precondition for real capital.

## Technical requirements
Scenarios from [ACCEPTANCE_CRITERIA.md](../../../project/ACCEPTANCE_CRITERIA.md) section 5:
- kill the engine mid-trade;
- freeze the price feed;
- inject an order without an approval record (testnet);
- create a balance mismatch (a ledger fixture);
- simulate floor proximity.

The kill-switch drill (S4-15) is repeated on the cloud stack, now with alert *delivery* timing. Report: `docs/reports/TEST_REPORTS/phase-06-watchdog-drills.md`.

## Implementation scope
**In:** drill scripts, runs, report.
**Out:** none.

## Files or components
`watchdog/drills/`, the report.

## Dependencies
S6-04, S6-06, S6-07.

## Security considerations
Order-injection drills use the testnet only.

## Testing requirements
The drills themselves.

## Acceptance criteria
Every scenario passes, or the failure is reported with the issue left open. The watchdog placed no order in any scenario (exchange order history evidence).

## Definition of done
Global definition of done; the owner reviews the report.

## Documentation updates
The report, the watchdog runbook.

## Pull request expectations
Branch `test/<issue>-watchdog-drills`.

## Risks and rollback
None to capital, because everything runs in dry-run and on the testnet.
