# [S3-03] Realism layer: fee, spread and slippage cost model

| Field | Value |
|---|---|
| ID | S3-03 |
| Phase | 3: Trading research and backtesting |
| State | NOT AUTHORISED, SPEC: its phase needs the owner's written approval, and Claude Web refines it to the full ticket standard before it can be READY (docs/EXECUTION_PROTOCOL.md, sections 2 and 6) |
| GitHub | #49 (published 3 Dec 2026 on the owner's instruction, A25; label `status:not-authorised`) |
| Labels | `priority:critical`, `type:feature`, `area:trading` |
| Depends on | S3-02; order-book data from S1-09 |
| Requirements | FR-16, NEW-2, ADR-005 |

## Objective
Charge every simulated fill realistic costs: maker and taker fees, half-spread, and size-dependent slippage. Support a cost multiplier for the doubled-cost stress test.

## Business justification
Costs decide whether a small edge exists at all. The permission gate (ADR-008) later requires an edge of at least 1.5× the round-trip cost, computed from this same model.

## Technical requirements
- `costs.CostModel` (frozen dataclass, Decimal):
  - `fee_maker`, `fee_taker` from a versioned fee table (Binance public tiers, labelled Provisional until O2);
  - `half_spread(symbol, ts)` from recorded order-book snapshots (median by hour of day when no snapshot exists);
  - `slippage(size, volume, atr) = k × atr × (size / volume)^α` with `k` and `α` calibrated from recorded trades;
  - `multiplier` (1 or 2).
- `round_trip_cost(symbol, size, ts)` is exposed for the permission gate.
- A calibration script fits `k` and `α` from `public_trades` and writes a versioned parameter file. Fitted values on real balances never apply here, because this is public data; the file may be committed only if it holds no strategy edge information.

## Implementation scope
**In:** cost model, calibration script, tests.
**Out:** live calibration against paper fills (S7-01).

## Files or components
`backtest/src/backtest/{costs,calibrate}.py`, `backtest/fees/binance_spot_v1.toml`, tests.

## Dependencies
S3-02; at least a few days of recorder data (S1-09).

## Security considerations
None special. Decimal only.

## Testing requirements
- Known-answer tests for fees, spread and slippage.
- A multiplier of 2 exactly doubles every cost component.
- The calibration recovers parameters from synthetic data within tolerance.

## Acceptance criteria
- Every fill in a backtest carries a cost breakdown.
- Doubled-cost mode works.
- Calibration output is versioned.

## Definition of done
Global definition of done.

## Documentation updates
ADR-005, `docs/architecture/EXCHANGE_INTEGRATION.md` (fees section).

## Pull request expectations
Branch `feat/<issue>-cost-model`.

## Risks and rollback
Short recorder history at this point: the calibration is preliminary and must be re-run in S7-01. Rollback: revert.
