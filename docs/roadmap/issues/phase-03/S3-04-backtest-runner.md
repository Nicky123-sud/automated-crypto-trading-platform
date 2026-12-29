# [S3-04] Backtest runner, baselines and doubled-cost reports

| Field | Value |
|---|---|
| ID | S3-04 |
| Phase | 3: Trading research and backtesting |
| State | **DONE** (PR #195, `defdfbc`) |
| GitHub | #50 (published 3 Dec 2026 on the owner's instruction, A25; label `status:not-authorised`) |
| Labels | `priority:high`, `type:feature`, `area:trading` |
| Depends on | S3-02, S3-03 (both DONE), S3-10 (stack on it while unmerged); refuses S3-02's `NoCost` placeholder in any report |
| Requirements | FR-16, A5 (blueprint metrics) |

## Ticket control (full standard, EXECUTION_PROTOCOL.md section 6)

Refined by Claude Web on 8 Dec 2026 against `main` at `29f3afe`, after the owner's decisions of 8 Dec 2026, 03:28 UTC (A42 to A47). **Every PR for this ticket waits for the owner's "merge N" (A47); Claude Code never self-merges.**

| Item | Value |
|---|---|
| Branch | `feat/50-backtest-runner`, stacked on the S3-10 PR while it is unmerged |
| Owner approvals | Before starting: none. Before merging: the owner's "merge N" (A47). Not critical under A34 (research code, places no order) |
| New dependencies | None |
| Migration | None (uses `research_runs` from S3-10) |
| Files (hypotheses) | `backtest/src/backtest/{run,baselines,report,regime}.py`, `backtest/tests/`, `docs/development/TESTING_STRATEGY.md` |

### Decisions (refinement)
1. Pairs are BTC/USDT, ETH/USDT and BNB/USDT only (A30); anything else is refused.
2. Freqtrade runs in the pinned image with the dry-run guard applied, from local candles only (no exchange call). 5m candles for research, 1m for validation.
3. Every report goes through the S3-10 store and gets a `research_runs` row; only a redacted summary (strategy, verdict, inputs hash) may be committed. No balances are real: the starting balance is a labelled simulation value.
4. Any candle gap in the period refuses the run (no interpolation). Changed on 29 Dec 2026 by the owner's choice in #463: a gap that equals an entry of `backtest.halts` exactly (candles Binance itself does not have) is passed over and named in the report. Any `NoCost` model refuses the report.
5. Times are UTC-aware everywhere (A44); naive timestamps are refused.

### Failure modes
Gap in data: refuse with the gap list. Freqtrade failure or timeout: no report, non-zero exit. Store failure: no `research_runs` row, non-zero exit.

### Test commands
```sh
uv run pytest -q backtest/tests --cov=backtest --cov-fail-under=95
uv run python -m backtest.run --strategy <fixture> --from <d1> --to <d2> --pairs BTC/USDT   # fixture period, local store
```

### Acceptance criteria
As below, plus: the same inputs give the same hash twice; a planted gap refuses; a report written with `NoCost` is refused.

### Evidence artefacts
CI link; the fixture run's redacted summary (no parameters, no balances).

### Rollback
Revert the PR.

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
