# [S2-08] Read-only market, portfolio and halt endpoints

| Field | Value |
|---|---|
| ID | S2-08 |
| Phase | 2: Backend and owner dashboard |
| State | SPEC: Phase 2 is approved (A26). Claude Web refines this ticket to the full standard (docs/EXECUTION_PROTOCOL.md, section 6) before it can be READY |
| GitHub | #42 (published 3 Dec 2026, A25; Phase 2 approved, A26) |
| Labels | `priority:high`, `type:feature`, `area:backend` |
| Depends on | S2-04, S2-07 |
| Requirements | FR-07, FR-08 (data), FR-09 (read only), NEW-8 |

## Objective
Provide typed read endpoints for candles, prices, portfolio, metrics and halt state. Each value carries its source, so simulated data is never shown as live.

## Business justification
The dashboard's honesty depends on the API declaring where every number comes from.

## Technical requirements
- `GET /api/v1/candles?symbol&timeframe&from&to`: from TimescaleDB; max 5,000 rows; Decimal strings.
- `GET /api/v1/portfolio`: balances from the local Freqtrade dry-run REST API with `source:"dry-run"`. Testnet balances come later with `source:"testnet"`. Sources are never mixed in one total.
- `GET /api/v1/halt`: the `halt_state` row (Viewer+).
- `GET /api/v1/metrics?scope=dry-run`: `tradecore.metrics` over dry-run trades.
- Pydantic response models. CI exports the OpenAPI schema to `api/openapi.json` for the web client (S2-09) and fails if the committed copy is stale.


## Multi-user requirements (ADR-012, A27)
- `portfolio`, `halt` and `metrics` are account-scoped: they return only the session's active account. `candles` is shared market data.
- `GET /api/v1/halt` returns the account's halt and the platform-wide halt separately.
- Cross-account tests: user A's session never receives user B's values, including through query parameters.

## Implementation scope
**In:** read endpoints and contracts.
**Out:** any write, control or order endpoint.

## Files or components
`api/src/tradeapi/{market,portfolio,halt,metrics}/routes.py`, `api/openapi.json`, tests.

## Dependencies
S2-04, S2-07.

## Security considerations
- No fabricated or demonstration values presented as live account data (owner rule, 7 Dec 2026; see Acceptance criteria).
Viewer may read everything here. Input validation on symbols, timeframes and ranges. The Freqtrade API credentials come from the environment.

## Testing requirements
- Contract tests: schema snapshot.
- Database integration for candles.
- Mocked Freqtrade API for the portfolio.
- Matrix tests (S2-04) extended to the new routes.

## Acceptance criteria
- **Owner rule (7 Dec 2026, 15:22 UTC): real data only.** Every metric, balance, price and status shown comes from an actual backend interface. No fabricated or demonstration value is ever shown as live account data. Where no data exists the screen shows an explicit empty or "no data" state; sample data, only where unavoidable, is visibly labelled as sample and never styled or worded as live. Every value carries its source label (live, testnet, simulated/dry-run, unavailable). A test proves that with the backend returning nothing, no number appears.
- Each response has `source` (`live`, `testnet`, `simulated` or `unavailable`) and `as_of`. When a value cannot be obtained, the response says `unavailable`; it never substitutes zero or a cached value without saying so.
- Invalid symbols return 422.
- A stale `openapi.json` fails CI.

## Definition of done
Global definition of done.

## Documentation updates
`docs/architecture/SYSTEM_ARCHITECTURE.md` (API contracts).

## Pull request expectations
Branch `feat/<issue>-read-endpoints`.

## Risks and rollback
Low. Rollback: revert.
