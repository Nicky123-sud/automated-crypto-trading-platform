# [S5-08] Drift monitoring feeding the permission gate

| Field | Value |
|---|---|
| ID | S5-08 |
| Phase | 5: Machine learning (conditional) |
| State | NOT AUTHORISED, SPEC: its phase needs the owner's written approval, and Claude Web refines it to the full ticket standard before it can be READY (docs/EXECUTION_PROTOCOL.md, sections 2 and 6) |
| GitHub | #81 (published 3 Dec 2026 on the owner's instruction, A25; label `status:not-authorised`) |
| Labels | `priority:high`, `type:feature`, `area:ml`, `area:risk` |
| Depends on | S5-07, S4-06 |
| Requirements | ADR-008 ("no ML drift"), owner directive (model drift monitoring) |

## Objective
Measure feature and prediction drift of the active model against its training distribution. When drift exceeds a threshold, the gate's ML condition fails and entries stop.

## Business justification
A model trained on one market regime silently degrades in another. Drift closes the gate before the losses show up.

## Technical requirements
- Population stability index per feature, plus a calibration check (predicted versus realised hit rate over a rolling window).
- The drift state is written to Redis and Postgres hourly. The gate (S4-06) reads it, and an unknown or stale state counts as drifted.
- Thresholds live in versioned config. Loosening them is a risk-increasing change (S3-09).

## Implementation scope
**In:** drift computation, gate input, dashboard indicator.
**Out:** automatic retraining on drift (S9-02 may schedule it; promotion stays guarded).

## Files or components
`ml/src/ml/drift.py`, `risk/src/riskengine/gate/ml_drift.py`, tests.

## Dependencies
S5-07, S4-06.

## Security considerations
Fail closed when the state is unknown.

## Testing requirements
Known-answer PSI; a synthetic shift triggers drift; a stale state closes the gate.

## Acceptance criteria
The gate closes on drift and on a stale state (tests).

## Definition of done
Global definition of done.

## Documentation updates
ADR-008 notes, `ML_ARCHITECTURE.md`.

## Pull request expectations
Branch `feat/<issue>-ml-drift`.

## Risks and rollback
False drift means no trades (safe failure). Rollback: revert.
