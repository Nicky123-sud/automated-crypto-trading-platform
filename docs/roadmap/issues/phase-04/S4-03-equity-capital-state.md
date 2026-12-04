# [S4-03] Equity, start-of-day snapshot and capital floor

| Field | Value |
|---|---|
| ID | S4-03 |
| Phase | 4: Risk and execution |
| State | NOT AUTHORISED, SPEC: its phase needs the owner's written approval, and Claude Web refines it to the full ticket standard before it can be READY (docs/EXECUTION_PROTOCOL.md, sections 2 and 6) |
| GitHub | #61 (published 3 Dec 2026 on the owner's instruction, A25; label `status:not-authorised`) |
| Labels | `priority:critical`, `type:feature`, `area:risk` |
| Depends on | S4-02; owner decision O12 (daily reset time; default 00:00 UTC, Provisional) and O10 (floor ratchet; default off) |
| Requirements | FR-22, FR-23, A4, A5 |

## Objective
Compute equity from exchange balances and marks in Decimal; snapshot start-of-day equity at the reset time; derive the capital floor from C0.

## Business justification
Daily loss (2%) and the floor (C0 × 0.90) are only as correct as the equity behind them.

## Technical requirements
- `equity = free + locked quote + Σ(base qty × mark)`. Marks are the best bid (conservative for long positions) from fresh data; stale marks make equity "unknown", which means refuse entries.
- Balances come from the exchange via a **read-only** testnet key held by the owner's environment (never in CI). In tests, from fixtures.
- `equity_snapshots` table (in 0005): `kind in ('start_of_day','periodic')`, NUMERIC.
- `C0` is read from `config/capital.toml` (`starting_capital`, a quoted string). There is no default: if the file is absent the service refuses everything. Testnet values are labelled as test values.
- `floor = C0 × (1 − max_drawdown)` with `max_drawdown` from `tradecore.config` (ceiling-guarded at 0.10).
- No ratchet unless O10 is decided; the code has an explicit `ratchet: off` assertion.

## Implementation scope
**In:** equity computation, snapshot job, floor, capital config loader.
**Out:** acting on the numbers (S4-05, S4-08).

## Files or components
`risk/src/riskengine/{equity,capital_config,snapshots}.py`, `config/capital.example.toml`, tests.

## Dependencies
S4-02; O10, O12.

## Security considerations
The read-only key is checked with `tradecore.keycheck` before use. The capital config is not secret, but real values must never be committed (public repo); only the example file is.

## Testing requirements
- Known-answer equity cases.
- A stale mark makes equity unknown, so entries are refused.
- Snapshot exactly at the reset boundary (frozen clock).
- Floor arithmetic.
- A missing C0 refuses everything.
- Property test: equity is never negative for non-negative balances.

## Acceptance criteria
Equity, snapshot and floor are correct to the smallest unit in every test. The missing-config and stale-data paths refuse.

## Definition of done
Global definition of done.

## Documentation updates
`RISK_ENGINE_ARCHITECTURE.md`; decision register notes the defaults used for O10 and O12 as Provisional.

## Pull request expectations
Branch `feat/<issue>-equity`.

## Risks and rollback
Mark choice affects floor timing; best bid is conservative. Rollback: revert.
