# [S3-08] Candidate: range mean-reversion

| Field | Value |
|---|---|
| ID | S3-08 |
| Phase | 3: Trading research and backtesting |
| State | REFINED (8 Dec 2026). READY when the owner names it in the Claude Code prompt |
| GitHub | #54 (published 3 Dec 2026 on the owner's instruction, A25; label `status:not-authorised`) |
| Labels | `priority:high`, `type:research`, `area:trading` |
| Depends on | S3-01 (DONE), S3-05 (stack on it while unmerged), TD-04 (DONE: exit-path guard); O16 decided (A32) |
| Requirements | FR-10 (Grid replacement), ADR-006, P13 |

## Ticket control (full standard, EXECUTION_PROTOCOL.md section 6)

Refined by Claude Web on 8 Dec 2026 against `main` at `29f3afe`, after the owner's decisions of 8 Dec 2026, 03:28 UTC (A42 to A47). **Every PR for this ticket waits for the owner's "merge N" (A47); Claude Code never self-merges.**

| Item | Value |
|---|---|
| Branch | `feat/54-range-mean-reversion` |
| Owner approvals | Before merging: **critical** (strategy code that will feed orders, #125 list): the owner's "merge N" |
| New dependencies | None (indicators from the libraries Freqtrade already pins) |
| Migration | None |

### Decisions (refinement)
1. The committed file holds default parameters only; tuned values, results and the G1/G2 evidence go to the private store (S3-10, A32). The progress register gets a redacted verdict.
2. Closed candles only, long only, every signal carries a stop; no position adjustment; the TD-04 exit-path guard must pass.
3. The strategy emits signals only: it never calls the exchange, and nothing in this ticket runs it in dry-run or live mode.
4. Evaluation runs locally on public historical candles for BTC/USDT, ETH/USDT and BNB/USDT.

### Test commands
```sh
uv run pytest -q engine/tests
uv run python -m backtest.run ... && uv run python -m backtest.walkforward ...   # results to the private store only
```

### Acceptance criteria
As below; the lookahead test passes; a "fail" verdict is reported honestly.

### Rollback
Revert the PR.

## Objective
Implement the range mean-reversion strategy that replaces Grid in v1 (ADR-006): one entry and one exit order at a time, active only in a detected range. Take it through G1 and G2.

## Business justification
Grid is excluded (A14), but sideways markets are common; this candidate covers them within Freqtrade's one-entry, one-exit limit.

## Technical requirements
- The range is detected from recent ATR and Bollinger or Donchian width. Buy near the lower band; exit at the mid or upper band.
- The stop is below the range by an ATR multiple. When the price leaves the range for more than N candles, the strategy stops emitting signals.
- At most 3 tuned parameters; closed candles only; long only.

## Implementation scope
**In:** strategy, evaluation, verdict.
**Out:** any resting multi-order grid.

## Files or components
`engine/user_data/strategies/range_mean_reversion.py`, tests.

## Dependencies
S3-01, S3-05; O16.

## Security considerations
No tuned parameters in the repo.

## Testing requirements
Synthetic range and breakout series (no entries after a breakout); lookahead test; every signal carries a stop.

## Acceptance criteria
A G1 and G2 verdict with evidence, reported honestly.

## Definition of done
Global definition of done.

## Documentation updates
ADR-006 consequences, progress register.

## Pull request expectations
Branch `research/<issue>-range-mean-reversion`.

## Risks and rollback
Losses on breakout, controlled by the stop and the regime gate. Rollback: remove the file.
