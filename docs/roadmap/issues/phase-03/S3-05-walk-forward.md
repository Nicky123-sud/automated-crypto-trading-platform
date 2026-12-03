# [S3-05] Walk-forward, deflated Sharpe and Monte Carlo

| Field | Value |
|---|---|
| ID | S3-05 |
| Phase | 3: Trading research and backtesting |
| State | NOT AUTHORISED, SPEC: its phase needs the owner's written approval, and Claude Web refines it to the full ticket standard before it can be READY (docs/EXECUTION_PROTOCOL.md, sections 2 and 6) |
| GitHub | #51 (published 3 Dec 2026 on the owner's instruction, A25; label `status:not-authorised`) |
| Labels | `priority:high`, `type:feature`, `area:trading` |
| Depends on | S3-04 |
| Requirements | FR-17, G2 |

## Objective
Evaluate strategies with at least 5 rolling in-sample/out-of-sample windows, a parameter-stability report, the deflated Sharpe ratio and Monte Carlo drawdown estimates.

## Business justification
G2 decides whether a strategy reaches paper trading. Overfitting is the most likely way to lose money with a strategy that "worked" in backtests.

## Technical requirements
- `walkforward.run(strategy, windows>=5, is_len, oos_len, param_grid)`: optimise in-sample over a small grid (≤ 3 tuned parameters), evaluate out of sample with the realism layer, and never let in-sample and out-of-sample windows overlap.
- Stability: report the best parameters per window and flag any jump of more than one grid step.
- Deflated Sharpe ratio (Bailey and López de Prado) using the number of variants tried, which is logged automatically.
- Monte Carlo: 10,000 bootstrap resamples of trade order, giving the 95th-percentile drawdown.
- Verdict: G2 pass or fail with the reasons.

## Implementation scope
**In:** framework, statistics, verdict.
**Out:** ML walk-forward (S5-04 reuses this module).

## Files or components
`backtest/src/backtest/{walkforward,dsr,montecarlo}.py`, tests.

## Dependencies
S3-04.

## Security considerations
None special.

## Testing requirements
- Window boundaries with no leakage (test with a future-peeking dummy strategy, which must score badly out of sample).
- Known-answer test for the deflated Sharpe ratio from the paper's example.
- Monte Carlo with a fixed seed is deterministic.

## Acceptance criteria
The G2 verdict is computed from the documented criteria in [ACCEPTANCE_CRITERIA.md](../../../project/ACCEPTANCE_CRITERIA.md).

## Definition of done
Global definition of done.

## Documentation updates
`docs/development/TESTING_STRATEGY.md`.

## Pull request expectations
Branch `feat/<issue>-walk-forward`.

## Risks and rollback
Statistical errors are subtle; the known-answer tests are mandatory. Rollback: revert.
