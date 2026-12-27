# [S3-06] Candidate: EMA/RSI trend

| Field | Value |
|---|---|
| ID | S3-06 |
| Phase | 3: Trading research and backtesting |
| State | REFINED (8 Dec 2026). READY when the owner names it in the Claude Code prompt |
| GitHub | #52 (published 3 Dec 2026 on the owner's instruction, A25; label `status:not-authorised`) |
| Labels | `priority:high`, `type:research`, `area:trading` |
| Depends on | S3-01 (DONE), S3-05 (stack on it while unmerged), TD-04 (DONE: exit-path guard); O16 decided (A32) |
| Requirements | FR-10 |

## Ticket control (full standard, EXECUTION_PROTOCOL.md section 6)

Refined by Claude Web on 8 Dec 2026 against `main` at `29f3afe`, after the owner's decisions of 8 Dec 2026, 03:28 UTC (A42 to A47). **Every PR for this ticket waits for the owner's "merge N" (A47); Claude Code never self-merges.**

| Item | Value |
|---|---|
| Branch | `feat/52-trend-ema-rsi` |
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
Implement an EMA-crossover trend strategy with an RSI filter on the `TradeSignalStrategy` base, and take it through G1 and G2.

## Business justification
Trend-following is the SDLC document's core candidate and the simplest to validate honestly.

## Technical requirements
- Signals on closed candles only: no use of the current, unfinished candle.
- Entry when fast EMA > slow EMA and RSI is in a band; exit on cross-back. (The fixed 4% target was removed by S3-16, #424.)
- The stop comes from ATR × m and must be present on every signal.
- At most 3 tuned parameters.
- Long only (spot). No position adjustment (ADR-009).
- Tuned parameter values are stored privately (S3-10); the committed file holds only defaults.

## Implementation scope
**In:** strategy, G1/G2 evaluation, report in private storage, verdict in the progress register.
**Out:** live or dry-run deployment.

## Files or components
`engine/user_data/strategies/trend_ema_rsi.py`, `engine/tests/test_trend_ema_rsi.py`.

## Dependencies
S3-01, S3-05; O16.

## Security considerations
No tuned parameters in the repo.

## Testing requirements
- Unit tests on synthetic series: entry only after a closed-candle cross; no signal without a stop.
- A lookahead test: appending future candles does not change past signals.

## Acceptance criteria
A G1 and G2 verdict, with evidence held privately and a redacted summary committed. A "fail" verdict is acceptable and must be reported.

## Definition of done
Global definition of done.

## Documentation updates
Progress register (verdict), `docs/reports/` summary.

## Pull request expectations
Branch `research/<issue>-trend-ema-rsi`.

## Risks and rollback
Overfitting, controlled by S3-05. Rollback: remove the strategy file.
