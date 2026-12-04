# [S3-02] Realism layer: pessimistic fill rules

| Field | Value |
|---|---|
| ID | S3-02 |
| Phase | 3: Trading research and backtesting |
| State | NOT AUTHORISED, SPEC: its phase needs the owner's written approval, and Claude Web refines it to the full ticket standard before it can be READY (docs/EXECUTION_PROTOCOL.md, sections 2 and 6) |
| GitHub | #48 (published 3 Dec 2026 on the owner's instruction, A25; label `status:not-authorised`) |
| Labels | `priority:critical`, `type:feature`, `area:trading` |
| Depends on | S3-01 |
| Requirements | FR-16, NEW-2, ADR-005 |

## Objective
Re-simulate fills from a Freqtrade backtest's order intents using pessimistic rules, so results are not flattered by idealised execution.

## Business justification
Freqtrade fills a limit order at the exact touched price, with no spread, delay or partial fills. Strategies that only work under those fills lose money live.

## Technical requirements
- Package `backtest/` (uv workspace member, uses `tradecore` Decimal types).
- `fills.simulate(intents, candles, rules) -> list[Fill]`:
  - a limit order fills only if the price **trades through** it by at least one tick;
  - entries execute no earlier than the **next** candle;
  - when stop and target are both inside one candle, assume the **stop** hits first;
  - market orders fill at the next candle's open plus the cost model (S3-03).
- Exact exchange precision via `tradecore.money` (tick, step, minimum notional).
- Deterministic: the same inputs give byte-identical output.

## Implementation scope
**In:** fill engine, intent extraction from Freqtrade's backtest result, tests.
**Out:** costs (S3-03), order-book-level simulation (NautilusTrader upgrade path, ADR-005).

## Files or components
`backtest/pyproject.toml`, `backtest/src/backtest/{fills,intents}.py`, `backtest/tests/`.

## Dependencies
S3-01.

## Security considerations
None beyond Decimal-only arithmetic. The no-float check is extended to `backtest/src`.

## Testing requirements
Hand-built candle fixtures for each rule: touch with no fill; trade-through fills; next-candle entry; same-candle stop and target resolves to the stop; precision rounding down. Property test: fill price is never better than the limit.

## Acceptance criteria
- Every rule is covered by a fixture test.
- The no-float check passes on `backtest/src`.
- Coverage ≥ 95%.

## Definition of done
Global definition of done.

## Documentation updates
ADR-005 consequences (implemented), [EXCHANGE_INTEGRATION.md](../../../architecture/EXCHANGE_INTEGRATION.md) (precision).

## Pull request expectations
Branch `feat/<issue>-fill-rules`.

## Risks and rollback
Rules that are too pessimistic reject good strategies; calibration in S7-01 checks this. Rollback: revert.
