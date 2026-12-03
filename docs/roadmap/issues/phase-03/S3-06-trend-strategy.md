# [S3-06] Candidate: EMA/RSI trend

| Field | Value |
|---|---|
| ID | S3-06 |
| Phase | 3: Trading research and backtesting |
| State | NOT AUTHORISED, SPEC: its phase needs the owner's written approval, and Claude Web refines it to the full ticket standard before it can be READY (docs/EXECUTION_PROTOCOL.md, sections 2 and 6) |
| GitHub | #52 (published 3 Dec 2026 on the owner's instruction, A25; label `status:not-authorised`) |
| Labels | `priority:high`, `type:research`, `area:trading` |
| Depends on | S3-01, S3-05 |
| Requirements | FR-10 |

## Objective
Implement an EMA-crossover trend strategy with an RSI filter on the `TradeSignalStrategy` base, and take it through G1 and G2.

## Business justification
Trend-following is the SDLC document's core candidate and the simplest to validate honestly.

## Technical requirements
- Signals on closed candles only: no use of the current, unfinished candle.
- Entry when fast EMA > slow EMA and RSI is in a band; exit on cross-back or target.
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
