# [S5-03] Triple-barrier labelling

| Field | Value |
|---|---|
| ID | S5-03 |
| Phase | 5: Machine learning (conditional) |
| State | NOT AUTHORISED, SPEC: its phase needs the owner's written approval, and Claude Web refines it to the full ticket standard before it can be READY (docs/EXECUTION_PROTOCOL.md, sections 2 and 6) |
| GitHub | #76 (published 3 Dec 2026 on the owner's instruction, A25; label `status:not-authorised`) |
| Labels | `priority:high`, `type:feature`, `area:ml` |
| Depends on | S5-02 |
| Requirements | FR-13 (SDLC document 5.4) |

## Objective
Label each historical strategy signal with the triple-barrier method: upper barrier (target), lower barrier (the strategy's stop) and a time barrier. Labels are aligned with how the strategy actually exits, including costs.

## Business justification
Labels that ignore the stop or costs teach the model the wrong question.

## Technical requirements
- `ml.labels.triple_barrier(signals, candles, target, stop, max_hold, cost_model)` returns {+1, 0, −1} and the touch time.
- Pessimistic intra-candle order: if both barriers are touched within one candle, the stop wins (ADR-005 rule).
- Purging and embargo: training samples whose label window overlaps the test window are removed.

## Implementation scope
**In:** labelling, purge and embargo helper.
**Out:** training (S5-04).

## Files or components
`ml/src/ml/labels.py`, tests.

## Dependencies
S5-02.

## Security considerations
None special.

## Testing requirements
Hand-built price paths for each barrier outcome; the same-candle case; a purge test showing no overlap.

## Acceptance criteria
All path cases are correct, and the purge removes every overlapping sample.

## Definition of done
Global definition of done.

## Documentation updates
`ML_ARCHITECTURE.md`.

## Pull request expectations
Branch `feat/<issue>-ml-labels`.

## Risks and rollback
Low. Rollback: revert.
