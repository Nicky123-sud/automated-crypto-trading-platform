# [TD-43] Free a closed page's live-price connection at once

| Field | Value |
|---|---|
| ID | TD-43 |
| Phase | 2: Backend and dashboard |
| State | **IN REVIEW**: named READY for the 25 Dec 2026 run (lane 3, S2) |
| GitHub | #347 |
| Labels | `priority:low`, `type:bug`, `area:backend` |
| Depends on | S2-07 (#41) |
| Requirements | FR-05 |

## Objective
Closing or reloading a dashboard page frees its live-price connection immediately.

## Business justification
Someone who reloads or moves between pages quickly sees polled prices for up to about 10 seconds instead of live ones.

## Background
VERIFIED on 24 Dec 2026, in CI and locally: `WS /api/v1/ws/prices` allows 5 connections per session and notices a closed browser only when it next sends, at the 5 s heartbeat. Six page opens within 5 s get a 403 on the sixth. The dashboard falls back to polling and reconnects after 10 s, so no wrong price is shown.

## Detailed instructions
1. In `api/src/tradeapi/market/ws.py`, listen for the browser's disconnect while relaying, and stop the relay when it arrives.
2. Keep the limit of 5, the session check and the origin check unchanged.
3. Cancel the relay cleanly: the Redis subscription is always closed and the count always goes down.

## Scope
**In:** the steps above and their tests. **Out:** the limit, the message format, the dashboard's fallback.

## Security considerations
The per-session limit stops one session from holding many connections; it must still hold for connections that are really open.

## Testing requirements
- Open and close 10 connections in a row in one session, with no heartbeat between them: none is refused.
- A sixth connection that is really open is still refused.
- No Redis subscription is left after a disconnect.

## Acceptance criteria
- [x] Ten quick reloads never get a 403. `api/tests/market/test_ws_prices_release.py` (real server) and `web/e2e/price-connection.spec.ts` (browser)
- [x] The limit test of S2-07 passes unchanged.

## Definition of done
The general definition of done (`docs/quality/DEFINITION_OF_DONE.md`).

## Documentation updates
The module's description and the progress register.

## Deliverables
The code change and its tests.

## Pull request expectations
One draft PR; waits for the owner's "merge N" (A47).

## Risks and rollback
A cancelled relay could leave a subscription open: tested. Revert the PR.
