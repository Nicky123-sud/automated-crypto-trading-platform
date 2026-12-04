# [S9-03] Maintenance plan and handover

| Field | Value |
|---|---|
| ID | S9-03 |
| Phase | 9: Controlled operation (separate owner decision) |
| State | NOT AUTHORISED, SPEC: its phase needs the owner's written approval, and Claude Web refines it to the full ticket standard before it can be READY (docs/EXECUTION_PROTOCOL.md, sections 2 and 6) |
| GitHub | #107 (published 3 Dec 2026 on the owner's instruction, A25; label `status:not-authorised`) |
| Labels | `priority:high`, `type:documentation`, `needs:owner-decision` |
| Depends on | O13 (who maintains, patch cadence, exchange maintenance windows) |
| Requirements | SDLC document section 9, O13 |

## Objective
A maintenance guide and calendar the owner can run alone, plus a recorded handover session.

## Business justification
The system's safety depends on routine work: patching, drills and Freqtrade upgrades that re-run the M18 trace.

## Technical requirements
`docs/operations/MAINTENANCE_GUIDE.md`:
- weekly, monthly and quarterly tasks (dependency PRs, monthly kill-switch and watchdog drills, quarterly restore, key rotation, Freqtrade upgrade procedure with the M18 and M19 checks, exchange maintenance windows);
- who does what (O13).

## Implementation scope
**In:** guide, calendar, handover.
**Out:** none.

## Files or components
`docs/operations/MAINTENANCE_GUIDE.md`.

## Dependencies
O13.

## Security considerations
Patch cadence for security advisories.

## Testing requirements
One cycle of the monthly tasks executed with the guide.

## Acceptance criteria
The owner signs acceptance.

## Definition of done
Decision register updated.

## Documentation updates
`docs/operations/README.md`.

## Pull request expectations
Branch `docs/<issue>-maintenance`.

## Risks and rollback
None.
