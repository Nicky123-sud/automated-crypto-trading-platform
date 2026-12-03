# [S7-02] Long-running reliability and chaos suite

| Field | Value |
|---|---|
| ID | S7-02 |
| Phase | 7: System validation |
| State | NOT AUTHORISED, SPEC: its phase needs the owner's written approval, and Claude Web refines it to the full ticket standard before it can be READY (docs/EXECUTION_PROTOCOL.md, sections 2 and 6) |
| GitHub | #94 (published 3 Dec 2026 on the owner's instruction, A25; label `status:not-authorised`) |
| Labels | `priority:critical`, `type:testing`, `area:infrastructure` |
| Depends on | Phase 6 complete |
| Requirements | NFR-01, NFR-05; owner directive (failure simulation, recovery and restart testing) |

## Objective
Inject each failure into the deployed dry-run stack and the local stack, and verify the expected safe outcome and recovery.

## Business justification
The blueprint's compliance table requires stale prices, partial fills and restarts to be tested in a chaos suite.

## Technical requirements
`tests/chaos/`, one scenario per file, each with its expected outcome:

| Scenario | Expected outcome |
|---|---|
| Kill the engine | Watchdog: L2 within 2 min |
| Kill the risk service | Entries refused; exits OK |
| Restart the database | Halt persists; reconciliation clean on resume |
| Redis down | Prices stale; L1 |
| Network partition to the exchange | Backoff; L1; stops remain |
| Clock skew 5 s | NTP alarm; staleness logic correct |
| Disk 95% | Alarm; no data corruption |
| Restart mid-order | Exactly one order after reconciliation |
| Deploy during an open position | Position and stop intact |

A 7-day soak test on the cloud stack reports memory, CPU and error rates.

## Implementation scope
**In:** scenarios, runner, report.
**Out:** none.

## Files or components
`tests/chaos/*.py`, `docs/reports/TEST_REPORTS/phase-07-chaos.md`.

## Dependencies
Phase 6.

## Security considerations
Testnet and dry-run only.

## Testing requirements
This issue is tests.

## Acceptance criteria
Every scenario meets its expected outcome, or is reported as a failure with an issue filed.

## Definition of done
Global definition of done.

## Documentation updates
[TESTING_STRATEGY.md](../../../development/TESTING_STRATEGY.md), runbooks updated with lessons learned.

## Pull request expectations
Branch `test/<issue>-chaos`.

## Risks and rollback
Run destructive scenarios against the cloud stack only in a maintenance window agreed with the owner.
