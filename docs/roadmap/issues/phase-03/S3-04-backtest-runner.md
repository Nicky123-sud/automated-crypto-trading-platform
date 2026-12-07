# [S3-04] Backtest runner, baselines and doubled-cost reports

| Field | Value |
|---|---|
| ID | S3-04 |
| Phase | 3: Trading research and backtesting |
| State | NOT AUTHORISED, SPEC: its phase needs the owner's written approval, and Claude Web refines it to the full ticket standard before it can be READY (docs/EXECUTION_PROTOCOL.md, sections 2 and 6) |
| GitHub | #50 (published 3 Dec 2026 on the owner's instruction, A25; label `status:not-authorised`) |
| Labels | `priority:high`, `type:feature`, `area:trading` |
| Depends on | S3-02, S3-03, S3-10; refuses S3-02's `NoCost` placeholder in any report |
| Requirements | FR-16, A5 (blueprint metrics) |

## Objective
One command runs a strategy over a period through Freqtrade, re-simulates it with the realism layer at 1× and 2× costs, computes `tradecore.metrics`, compares against the baselines and writes a report to private storage.

## Business justification
G1 needs comparable, reproducible reports. Running each strategy against "hold cash" and "buy and hold BTC" stops a weak strategy from looking good in a bull market.

## Technical requirements
- `python -m backtest.run --strategy X --from --to --pairs BTC/USDT,ETH/USDT`:
  1. runs a Freqtrade backtest inside the pinned image (dry-run config, guard applied);
  2. extracts intents;
  3. re-simulates at 1× and 2× costs;
  4. computes metrics.
- Splits: by pair and by regime label (simple ATR/trend regime until S5-09).
- Report: JSON plus Markdown, with an inputs hash (data, strategy, config, code commit) for reproducibility. Written to private storage (S3-10). Only a redacted summary (strategy name, verdict, hash) may be committed.
- Refuses to run if the candle gap report shows gaps in the period (no interpolation).

## Implementation scope
**In:** runner, baselines, splits, reports.
**Out:** walk-forward (S3-05), UI (S3-11).

## Files or components
`backtest/src/backtest/{run,baselines,report}.py`, tests.

## Dependencies
S3-02, S3-03, S3-10.

## Security considerations
Results and parameters stay out of the public repo (CLAUDE.md public-repo rule).

## Testing requirements
- End-to-end run on a short fixture period with a trivial strategy, against a known expected report.
- The same inputs produce the same hash.
- A gap in the period makes the run refuse.

## Acceptance criteria
- The report contains every metric, both cost levels, both baselines and the splits.
- The run is reproducible.

## Definition of done
Global definition of done.

## Documentation updates
[TESTING_STRATEGY.md](../../../development/TESTING_STRATEGY.md) (strategy validation), progress register.

## Pull request expectations
Branch `feat/<issue>-backtest-runner`.

## Risks and rollback
Long runtimes on 1m data, mitigated by using 5m for research and 1m for validation. Rollback: revert.
