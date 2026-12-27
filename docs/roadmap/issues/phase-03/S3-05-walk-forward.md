# [S3-05] Walk-forward, deflated Sharpe and Monte Carlo

| Field | Value |
|---|---|
| ID | S3-05 |
| Phase | 3: Trading research and backtesting |
| State | **DONE** (PR #207, `dd3e5dc`; the DSR is reported with no threshold, owner 10 Dec) |
| GitHub | #51 (published 3 Dec 2026 on the owner's instruction, A25; label `status:not-authorised`) |
| Labels | `priority:high`, `type:feature`, `area:trading` |
| Depends on | S3-04 (stack on it while unmerged) |
| Requirements | FR-17, G2 |

## Ticket control (full standard, EXECUTION_PROTOCOL.md section 6)

Refined by Claude Web on 8 Dec 2026 against `main` at `29f3afe`, after the owner's decisions of 8 Dec 2026, 03:28 UTC (A42 to A47). **Every PR for this ticket waits for the owner's "merge N" (A47); Claude Code never self-merges.**

| Item | Value |
|---|---|
| Branch | `feat/51-walk-forward`, stacked on S3-04 while it is unmerged |
| Owner approvals | Before merging: the owner's "merge N" (A47). Not critical under A34 |
| New dependencies | None (NumPy and pandas already come with Freqtrade's pinned stack; if either is not already a locked dependency of `backtest`, stop and ask) |
| Migration | None |
| Files (hypotheses) | `backtest/src/backtest/{walkforward,dsr,montecarlo,verdict}.py`, tests |

### Decisions (refinement)
1. At most 3 tuned parameters; every variant tried is counted automatically and fed to the deflated Sharpe ratio.
2. In-sample and out-of-sample windows never overlap; at least 5 windows.
3. Monte Carlo: 10,000 bootstrap resamples, fixed seed in tests.
4. Best parameters per window go to the private store only (S3-10); the repository gets the verdict and reasons.
5. The G2 verdict uses the criteria in `docs/project/ACCEPTANCE_CRITERIA.md` unchanged; a "fail" is a valid result.

### Test commands
```sh
uv run pytest -q backtest/tests --cov=backtest --cov-fail-under=95
```

### Acceptance criteria
As below; the future-peeking dummy scores badly out of sample; the DSR known-answer test matches the paper's example.

### Rollback
Revert the PR.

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
