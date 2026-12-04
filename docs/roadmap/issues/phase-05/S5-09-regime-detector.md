# [S5-09] Regime detector (FR-12)

| Field | Value |
|---|---|
| ID | S5-09 |
| Phase | 5: Machine learning (conditional) |
| State | NOT AUTHORISED, SPEC: its phase needs the owner's written approval, and Claude Web refines it to the full ticket standard before it can be READY (docs/EXECUTION_PROTOCOL.md, sections 2 and 6) |
| GitHub | #82 (published 3 Dec 2026 on the owner's instruction, A25; label `status:not-authorised`) |
| Labels | `priority:high`, `type:feature`, `area:risk`, `area:ml` |
| Depends on | S4-06, S3-04 |
| Requirements | FR-12 (Provisional: raised to Must), ADR-008 |

## Objective
Classify the market regime (trend up, trend down, range, high volatility) from closed candles. Store it as a time series and feed it to the permission gate, replacing the simple Phase 3 and 4 regime rule. This issue ships even if the ML filter is dropped.

## Business justification
The gate allows a strategy only in regimes it was validated in. Backtest reports by regime (S3-04) use the same labels.

## Technical requirements
- A transparent rule-based classifier first (ADX or EMA slope for trend, ATR percentile for volatility, range width). An ML classifier is allowed only if it beats the rules on a documented criterion.
- Point-in-time (S5-02 lookahead test applies).
- `regime_labels` table (0006); `GET /api/v1/regime`.
- Each strategy declares its validated regimes in its approved configuration.

## Implementation scope
**In:** classifier, storage, gate integration, backtest re-split.
**Out:** none.

## Files or components
`ml/src/ml/regime.py`, `risk/src/riskengine/gate/regime.py`, tests.

## Dependencies
S4-06, S3-04.

## Security considerations
An unknown regime means the gate fails.

## Testing requirements
Synthetic series for each regime; lookahead test; a gate test per regime.

## Acceptance criteria
- Labels are reproducible.
- The gate uses them.
- Backtest reports split by the same labels.

## Definition of done
Global definition of done.

## Documentation updates
ADR-008, `ML_ARCHITECTURE.md`.

## Pull request expectations
Branch `feat/<issue>-regime`.

## Risks and rollback
Low. Rollback: revert to the simple rule.
