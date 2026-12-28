# [S5-03] Triple-barrier labelling

| Field | Value |
|---|---|
| ID | S5-03 |
| Phase | 5: Machine learning (conditional) |
| State | **IN REVIEW** (marked READY by Claude Web on 28 Dec 2026 under A75), built on S5-02 |
| GitHub | #76 (published 3 Dec 2026 on the owner's instruction, A25; label `status:not-authorised`) |
| Labels | `priority:high`, `type:feature`, `area:ml` |
| Depends on | S5-02. The tool choice (S5-01) is no longer needed first (A75) |
| Requirements | FR-13 (SDLC document 5.4) |

## Objective
Label each historical strategy signal with the triple-barrier method: upper barrier (target), lower barrier (the strategy's stop) and a time barrier. Labels are aligned with how the strategy actually exits, including costs.

## Business justification
Labels that ignore the stop or costs teach the model the wrong question.

## Technical requirements
- `ml.labels.triple_barrier(signals, candles, rules, cost_model, timeframe, max_hold)` (each signal carries its own stop and target) returns {+1, 0, −1} and the touch time.
- Pessimistic intra-candle order: if both barriers are touched within one candle, the stop wins (ADR-005 rule).
- Purging and embargo: training samples whose label window overlaps the test window are removed.

## Implementation scope
**In:** labelling, purge and embargo helper.
**Out:** training (S5-04).

## Files or components
`ml/src/ml/labels.py`, tests.

## Dependencies
S5-02. The tool choice (S5-01) is no longer needed first (A75).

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

## Ticket control
(Added 28 Dec 2026 to bring the ticket to the full standard, EXECUTION_PROTOCOL section 6.)

- **Prerequisites and approvals:** S5-02 and A75. It does not open #74, a trained model or any use in trading.
- **Files (verified):** `ml/src/ml/labels.py`, `ml/tests/test_labels.py`, `docs/architecture/ML_ARCHITECTURE.md`.
- **API and data contracts:** no endpoint, message, table or migration.
- **Rules it must share, not copy:** the fills of `backtest.fills` (a target must be traded through by one tick, a stop fills at the stop or at a worse open, the stop wins inside one candle) and the costs of `backtest.costs`.
- **The stop** is the one the strategy had at the signal.
- **Security and financial impact:** none on trading. The import test of S5-02 covers this file.
- **Failure modes:** a missing candle, missing cost inputs, or a window that is not complete yet gives no label, with the reason. A label is never guessed.
- **Implementation steps:** the outcome of one signal; its cost; the purge and the embargo; the tests.
- **Migration and compatibility:** none.
- **Test commands:** as in S5-02.
- **Acceptance criteria, made exact:**
  - [x] Hand-built price paths for the target, the stop, the time limit, a gap below the stop and both barriers in one candle.
  - [x] The outcome is what `backtest.fills.simulate` gives for the same trade, because it is that function; 400 made-up markets agree with the rules written a second time.
  - [x] A win that costs more than it earned is not a win.
  - [x] An incomplete window gives no label.
  - [x] After the purge no training label's window overlaps the test window, and the embargo holds.
- **Evidence:** the pull request and its CI run.
- **Rollback:** revert the pull request; nothing else uses the file.
- **Owner approvals:** A75 to start.
