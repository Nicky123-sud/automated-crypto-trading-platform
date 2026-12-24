# [S3-12] G1 evaluator: a recorded G1 verdict from a backtest run

| Field | Value |
|---|---|
| ID | S3-12 |
| Phase | 3: Trading research and backtesting. Batch 9, Track B |
| State | Evaluator **DONE** (PR #226, `bb18a53`). Part C (sideways-rule sensitivity) **READY** (batch 13 step 2, Claude Web, 14 Dec 2026). #223 stays open for the owner's decision |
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

## Part C: sideways-rule sensitivity and comparative analysis (batch 13 step 2; Ticket control)

| Item | Content |
|---|---|
| Requirements | FR-16, FR-17, G1; #223 (the owner's sideways-period rule); A32 |
| Outcome | The owner sees, per rule setting, how many sideways periods each pair has, whether G1 criterion 1 passes, and whether either candidate's G1 verdict changes, before choosing the rule |
| Scope | Keyword parameters `days` and `band` (defaults = the current constants) on `within_sideways_band`, `sideways_runs`, `regime.classify_at` and `regime.classify`; existing callers unchanged. Check `sideways_runs` against brief case 6 (a run across a missing day); if it slides by list index, fix it (consecutive calendar days, as `classify_at` checks) with a failing-first test, reported as a finding. New `backtest/src/backtest/sideways_sensitivity.py` and a CLI: grid days {30, 45, 60, 90, 120} x band {0.10, 0.15, 0.20, 0.25, 0.30}; BTC/USDT reference mode and each pair separately. Per cell: qualifying runs per pair and period; share of days labelled sideways, range, trend, unknown; G1 criterion 1 pass or fail per recorded backtest period. Comparative: for each candidate run in the private store (S3-06 EMA/RSI, S3-08 range mean-reversion), the G1 verdict per cell and per-regime trade statistics (count, win rate, expectancy in R, max drawdown %) |
| Out of scope | Changing `SIDEWAYS_DAYS`, `SIDEWAYS_BAND` or `SIDEWAYS_RULE_STATUS = "proposed"`; every G1 verdict stays provisional. Committing any result (A32) |
| Prerequisites | S3-12, S5-09 Part A (regime labels), B1 (#259). None from the owner to start |
| Files (hypotheses) | `backtest/src/backtest/g1.py`, `backtest/src/backtest/regime.py`, new `backtest/src/backtest/sideways_sensitivity.py`, `backtest/tests/` |
| Contracts | None (no API, no table). CLI output JSON and CSV only to a directory outside the repository working tree |
| Security and financial | Research only; no order path. Reason texts name the rule and counts only, never a close or a metric (A32) |
| Failure modes | An output path inside the repository: refused before anything is written. Missing candles: the cell reports `unknown` days, never invented ones. Missing private store: the comparative part is skipped and says so |
| Steps | (a) keyword parameters; (b) the case-6 check and fix if needed; (c) the module and CLI; (d) tests; (e) the local run on public Binance daily candles (Binance blocks GitHub runners) |
| Migration | None; defaults keep every existing result identical |
| Tests | Synthetic closes only: the nine known-answer cases of the owner decision brief (section 2); boundary cases for each grid edge; monotonicity (a wider band or a shorter window never reduces the run count); determinism; no float in the comparisons; the CLI refuses a path inside the repository |
| Commands | `uv run pytest backtest/tests -q --cov=backtest/src --cov-branch`; `uv run ruff check . && uv run ruff format --check . && uv run mypy` |
| Acceptance | All of the above tests pass; defaults reproduce every existing verdict; nothing from a run is committed; the batch report gives the owner a compact matrix (runs and G1 criterion-1 pass or fail per cell; whether either candidate's verdict changes) and names the robust cells |
| Evidence | CI run; the local command line used (not the results); the matrix in the batch report |
| Docs | `docs/research/` note on how to run it (no results), this file, the register |
| Rollback | Revert; nothing depends on the module |
| Owner approvals | None to start. Merge: the owner's "merge N" (non-critical). #223 closes only after the owner's decision and batch 11e step B2 |
| Definition of done | The general DoD (docs/quality/DEFINITION_OF_DONE.md); CI green on the head commit with `main` merged in; the register entry |
