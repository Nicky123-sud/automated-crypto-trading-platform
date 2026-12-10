# [S3-12] G1 evaluator: a recorded G1 verdict from a backtest run

| Field | Value |
|---|---|
| ID | S3-12 |
| Phase | 3: Trading research and backtesting. Batch 9, Track B |
| State | READY (batch 9, named by the owner in the prompt of 10 Dec 2026); filed in step 0 |
| GitHub | #223 (published 10 Dec 2026 with `publish_phase_issues.sh`, batch 9 step 0) |
| Labels | `priority:high`, `type:research`, `area:trading` |
| Depends on | S3-04 (DONE, runner and report), S3-05 (DONE, walk-forward and the G2 verdict pattern) |
| Requirements | FR-16, FR-17, G1 |

## Business outcome
A candidate strategy's G1 assessment is computed, the same way every time, from the criteria the owner approved, rather than by reading a report by hand. A "fail" is reported as plainly as a "pass".

## Scope
1. A `g1` module in `backtest/src/backtest/`, next to `verdict.py` (G2). It works from the S3-04 runner's report, with the walk-forward command's inputs where they are needed, at ADR-005 costs and at doubled costs.
2. Every G1 criterion of `docs/project/ACCEPTANCE_CRITERIA.md` section 3, **unchanged**, each with its own reason:
   - at least 3 years of data, including the 2022 bear market and a sideways period (checked from the candle period);
   - profit factor above 1.2 after fees, spread and slippage (ADR-005 model);
   - still profitable with costs doubled;
   - maximum drawdown below the approved 10%;
   - 100 or more trades;
   - the full metric set is present (win rate never shown alone).
3. The sideways-period rule needs a stated, testable definition. The implementer proposes one in the PR, marked OWNER DECISION REQUIRED, and the owner decides before any real verdict is recorded.
4. Reasons name criteria and counts only, never a parameter, a balance or a metric value (A32), as in `backtest/verdict.py`.

## Out of scope
Running G1 on real data (it needs the owner's calibration file and the backfilled candles); the dashboard (S3-11); any change to the criteria.

## Prerequisites
S3-04 and S3-05 merged (both DONE). The sideways-period definition: OWNER DECISION REQUIRED before a real verdict.

## Files likely affected (hypotheses until verified)
`backtest/src/backtest/g1.py` (new), `backtest/tests/test_g1.py`, maybe `backtest/src/backtest/report.py` (only if a needed field is missing), `docs/development/TESTING_STRATEGY.md`, `docs/progress-register.md`.

## API and data contracts
Input: the S3-04 report (the JSON in the research store) and the candle period. Output: `{"verdict": "pass" | "fail", "reasons": [...], "criteria": {...}, "basis": ...}`, the same shape as `verdict.g2`. No table, no migration.

## Security and financial impact
None on orders or keys: research tooling. The verdict is the developer's recorded assessment. It is **never** a gate pass by itself (each gate needs its formal assessment and the owner's sign-off for G3) and never permission to trade.

## Failure modes
- A required field or metric missing from the report: the criterion fails with the reason "not reported", never a guess.
- Fewer candles than claimed, or a gap: the data-coverage criterion fails.
- Any value not computable (no trades, no losses for the profit factor): fail with a reason, never a pass by default.

## Implementation steps
1. The criteria as small pure functions with Decimal inputs.
2. The data-coverage check from the period, with the 2022 and sideways rules.
3. `g1(report, period)` returning the verdict, and a redacted summary.
4. Tests and docs.

## Migration and backward compatibility
None.

## Tests
Unit tests at, just under and just over every threshold (1.2, 10%, 100 trades, 3 years); 2022 missing; a period without a sideways stretch; costs doubled turning a profit into a loss; a missing metric; reasons free of values. No float (the no-float check covers `backtest/src`). Backtest coverage at least 95%.

## Test commands
`uv run --locked pytest -q backtest/tests --cov=backtest/src --cov-branch --cov-fail-under=95`; `uv run --locked python -m tradecore.nofloat backtest/src`.

## Acceptance criteria
- Each G1 criterion is computed from the documented criteria, unchanged, with its own reason.
- `pass` needs every criterion, each at the cost level G1 names (profit factor, drawdown and trades at ADR-005 costs; profitability at doubled costs; the metric set at both); a `fail` is a valid result.
- The sideways definition is stated and testable, and marked OWNER DECISION REQUIRED.
- CI green; backtest coverage at least 95%.

## Evidence
The CI run link; the test names for each threshold.

## Documentation
`docs/development/TESTING_STRATEGY.md` section 4; the progress register.

## Rollback
Revert the PR.

## Owner approvals
Before starting: the batch 9 prompt. Before a real verdict: the sideways-period definition. Before merging: the owner's "merge N" (non-critical, A47).

## Definition of done
The general DoD.
