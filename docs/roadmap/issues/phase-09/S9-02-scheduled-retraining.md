# [S9-02] Scheduled retraining under the promotion policy

| Field | Value |
|---|---|
| ID | S9-02 |
| Phase | 9: Controlled operation (separate owner decision) |
| State | NOT AUTHORISED, SPEC: its phase needs the owner's written approval, and Claude Web refines it to the full ticket standard before it can be READY (docs/EXECUTION_PROTOCOL.md, sections 2 and 6) |
| GitHub | #106 (published 3 Dec 2026 on the owner's instruction, A25; label `status:not-authorised`) |
| Labels | `priority:medium`, `type:feature`, `area:ml`, `status:blocked` |
| Depends on | ML shipped (S5-04 decision); S5-06; G4 |
| Requirements | FR-14 |

## Objective
Schedule the S5-06 retraining weekly. Candidates are produced automatically; activation still needs the policy checks **and** Owner approval.

## Business justification
Weekly retraining keeps the filter current without giving up control over which model trades.

## Technical requirements
A weekly scheduled job (EventBridge, or cron on the instance), resource limits, a failure alert, a candidate report sent to the owner, and no auto-activation.

## Implementation scope
**In:** scheduling, alerting.
**Out:** auto-promotion.

## Files or components
Infra job definition; `ml/src/ml/retrain.py` entry point.

## Dependencies
S5-06, G4.

## Security considerations
The training job has no exchange access.

## Testing requirements
A scheduled dry run in staging; a failure-alert test.

## Acceptance criteria
Four consecutive weekly candidate reports.

## Definition of done
Global definition of done.

## Documentation updates
`docs/operations/MAINTENANCE_GUIDE.md`.

## Pull request expectations
Branch `feat/<issue>-scheduled-retraining`.

## Risks and rollback
Disable the schedule.
