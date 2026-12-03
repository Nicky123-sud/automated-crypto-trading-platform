# [S2-07] Public live-price relay through Redis

| Field | Value |
|---|---|
| ID | S2-07 |
| Phase | 2: Backend and owner dashboard |
| State | NOT AUTHORISED, SPEC: its phase needs the owner's written approval, and Claude Web refines it to the full ticket standard before it can be READY (docs/EXECUTION_PROTOCOL.md, sections 2 and 6) |
| GitHub | #41 (published 3 Dec 2026 on the owner's instruction, A25; label `status:not-authorised`) |
| Labels | `priority:high`, `type:feature`, `area:trading`, `area:backend` |
| Depends on | S2-01; S1-09 recorder patterns |
| Requirements | FR-05 (live prices by WebSocket) |

## Objective
Stream public BTC/USDT and ETH/USDT tickers from the exchange's market-data WebSocket into Redis pub/sub and on to browsers through an authenticated API WebSocket, with explicit staleness.

## Business justification
The owner needs to see live prices. The same feed later drives the 30-second stale-data pause (ADR-007 L1).

## Technical requirements
- `engine/marketfeed`:
  - connects to `wss://data-stream.binance.vision` (public, no key), streams `@bookTicker` and `@miniTicker`;
  - publishes `{symbol, bid, ask, last, exchange_ts, received_ts, source:"public"}` to `prices.<symbol>` as Decimal strings;
  - keeps the latest value in `prices:last:<symbol>`.
- Reconnect with capped exponential backoff; log each reconnect.
- `GET /api/v1/ws/prices` (Viewer+) relays messages and adds `stale: true` when `now - exchange_ts > 30s`.
- Pairs outside BTC/USDT and ETH/USDT are refused (A13).

## Implementation scope
**In:** publisher, relay, staleness flag, compose service.
**Out:** using staleness for trading decisions (S4-06).

## Files or components
`engine/marketfeed/{__main__,binance_public}.py`, `api/src/tradeapi/market/ws.py`, `infra/compose/compose.yaml`, tests.

## Dependencies
S2-01; Redis in the stack (S1-04).

## Security considerations
Public data only. The WebSocket requires a session cookie and an origin check. Prices are strings, never floats.

## Testing requirements
- Unit tests with recorded messages: parsing, staleness boundary at 30 s, refusal of other pairs.
- Integration test: the publisher sends to Redis and the WebSocket client receives within 1 s.
- Failure test: stop the upstream and the client sees `stale: true` within 31 s.

## Acceptance criteria
Live prices are visible through the WebSocket locally. The stale flag works. A 24-hour local run logs its reconnects.

## Definition of done
Global definition of done. Evidence from a local run; CI uses recorded fixtures because GitHub runners may be geo-blocked.

## Documentation updates
`docs/architecture/EXCHANGE_INTEGRATION.md`, progress register.

## Pull request expectations
Branch `feat/<issue>-price-relay`.

## Risks and rollback
Binance public endpoints may be blocked in some regions. Rollback: revert; no schema change.
