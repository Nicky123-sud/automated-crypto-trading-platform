# [S5-02] Point-in-time feature pipeline with leakage tests

| Field | Value |
|---|---|
| ID | S5-02 |
| Phase | 5: Machine learning (conditional) |
| State | NOT AUTHORISED, SPEC: its phase needs the owner's written approval, and Claude Web refines it to the full ticket standard before it can be READY (docs/EXECUTION_PROTOCOL.md, sections 2 and 6) |
| GitHub | #75 (published 3 Dec 2026 on the owner's instruction, A25; label `status:not-authorised`) |
| Labels | `priority:critical`, `type:feature`, `area:ml` |
| Depends on | S5-01 |
| Requirements | FR-13, owner directive (data leakage prevention) |

## Objective
Compute features only from data available at the signal's decision time, and prove it with automated tests.

## Business justification
Leakage produces models that look brilliant in testing and fail live. It is the most common ML failure in trading.

## Technical requirements
- `ml.features.build(candles, books, as_of)` uses only rows with `open_time + timeframe ≤ as_of` (closed candles) and book snapshots with `exchange_ts ≤ as_of`.
- Feature set v1 (small, documented): returns over several horizons, ATR %, RSI, EMA distance, volume z-score, spread and depth imbalance from recorded books, hour of day.
- A feature hash (names, parameters, code version) is stored with every model.
- Normalisation statistics are fitted on the training window only.

## Implementation scope
**In:** feature builder, hash, tests.
**Out:** labels (S5-03).

## Files or components
`ml/src/ml/features.py`, `ml/tests/test_features_leakage.py`.

## Dependencies
S5-01.

## Security considerations
None special.

## Testing requirements
- **Lookahead test:** compute features at `t`; append arbitrary future data; recompute at `t`; the result must be identical.
- **Scaler test:** statistics come from the training window only.
- Known-answer tests for each feature.

## Acceptance criteria
The lookahead and scaler tests pass for every feature. Coverage ≥ 90%.

## Definition of done
Global definition of done.

## Documentation updates
`ML_ARCHITECTURE.md` (feature list).

## Pull request expectations
Branch `feat/<issue>-ml-features`.

## Risks and rollback
Subtle leakage via resampling. The test must also cover the 5m and 1h resampling paths. Rollback: revert.
