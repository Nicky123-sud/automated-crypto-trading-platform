# [S2-07] Public live-price relay through Redis

| Field | Value |
|---|---|
| ID | S2-07 |
| Phase | 2: Backend and owner dashboard |
| State | REFINED (7 Dec 2026). Not READY until Claude Web marks it READY |
| GitHub | #41 (published 3 Dec 2026, A25; Phase 2 approved, A26) |
| Labels | `priority:high`, `type:feature`, `area:trading`, `area:backend` |
| Depends on | S2-01; S1-09 recorder patterns |
| Requirements | FR-05 (live prices by WebSocket), NEW-8 |

## Ticket control (full standard, EXECUTION_PROTOCOL.md section 6)

Refined by Claude Web on 7 Dec 2026 against `main` at `813c498`. Not READY until Claude Web marks it READY.

| Item | Value |
|---|---|
| Branch | `feat/41-price-relay` |
| Owner approvals | Before starting: none (Phase 2 approved; `redis` 8.2.0 and `websockets` already approved and locked). Before merging: classed **critical** as exchange integration under #125 (public, keyless, read-only, but it is the first live feed later used by the L1 stale-data pause): the owner's "merge N" |
| Correction (ADR conflict fixed) | The spec says "BTC/USDT and ETH/USDT (A13)". A30 and ADR-013 (5 Dec 2026) added **BNB/USDT**. The relay serves exactly `BTC/USDT`, `ETH/USDT`, `BNB/USDT`, taken from one shared constant, and refuses anything else |
| Migration | None |
| Files (hypotheses, checked against `main` at `813c498`) | New `engine/marketfeed/{__init__,__main__,binance_public}.py` (reuses `WS_BASE_URL` and symbol mapping from `engine/recorder/binance_public.py`), new `engine/tests/test_marketfeed.py` with recorded fixtures; new `api/src/tradeapi/market/{__init__,ws}.py`, `api/src/tradeapi/app.py`, new `api/tests/market/`; `infra/compose/compose.yaml` (service `marketfeed`); root `pyproject.toml` (add the already-locked `redis` to the root member, no new package); `docs/architecture/EXCHANGE_INTEGRATION.md` |
| Facts from the code | The recorder already streams from `wss://data-stream.binance.vision` with `websockets` and has `APPROVED_PAIRS` with BNB (`engine/recorder/session.py`). Binance spot `@bookTicker` payloads carry **no event time** (fields `u, s, b, B, a, A`); `@miniTicker` carries `E`. To verify against a recorded fixture in increment 1 |

### Decisions
1. Message `{symbol, bid, ask, last, exchange_ts, received_ts, source: "public"}`; numbers as Decimal strings exactly as received (no parse to float anywhere; the no-float check covers `engine/marketfeed` and `tradeapi/market`). `exchange_ts` is the latest miniTicker `E`; `received_ts` is the local receive time.
2. Staleness is computed by the relay, not the publisher: `stale = now - exchange_ts > 30 s`. The relay also sends a **heartbeat every 5 s** per pair from `prices:last:<symbol>`, so a client sees `stale: true` within 31 s even if the publisher or upstream dies (otherwise silence would show no flag).
3. WebSocket `GET /api/v1/ws/prices`: needs a signed-in session cookie (declaration `SESSION`, any context; prices are public and not account data), an `Origin` in the configured allow-list, and the CSRF rule for upgrades as in S2-03. Closes with 4401 or 4403 otherwise. Max 5 connections per session.
4. Reconnect: capped exponential backoff (1 s to 60 s, jitter), each reconnect logged; `prices:last:*` keeps the last value with its timestamp, so staleness is honest.
5. CI uses recorded fixtures only (GitHub runners get HTTP 451 from Binance). The 24-hour run is local evidence by the owner or on the owner's machine.

### Failure modes
| Failure | Behaviour |
|---|---|
| Upstream down or geo-blocked | Publisher retries with backoff; clients get `stale: true` within 31 s |
| Redis down | Publisher logs and retries; relay sends an `unavailable` status message, never old prices without the flag |
| Malformed or unknown-symbol message | Dropped and counted; never forwarded |
| Unauthenticated or wrong-origin client | Connection refused |

### Implementation increments
1. Publisher with fixture parsing tests (including the bookTicker/miniTicker time fact), Decimal strings, pair refusal.
2. Relay with session, origin and heartbeat; staleness boundary tests at 30 s and 31 s (frozen clock).
3. Integration (compose Redis): publish, client receives within 1 s; stop the publisher, client sees stale within 31 s.
4. Compose service, docs.

### Test commands
```sh
uv run ruff check . && uv run ruff format --check . && uv run mypy && uv run pytest -q
REQUIRE_REDIS=1 uv run pytest -q api/tests/market engine/tests/test_marketfeed.py
python .github/scripts/governance_check.py
```

### Acceptance criteria (in addition to those below)
- BNB/USDT is served; any other pair is refused (test).
- A dead publisher produces `stale: true` within 31 s (test).
- No float in either new package (no-float check).

### Evidence artefacts
CI run link; local run log summary (connect and reconnect counts only, no IPs or hostnames, public-repo rule).

### Rollback
Revert; remove the compose service. No schema change.

### Residual risks (recorded 8 Dec 2026, after merge of PR #153)
Both are known limits of the merged relay, not defects against its acceptance criteria. Prices are public market data and the socket sends nothing account-specific, so neither exposes account data. Neither may be relied on by a trading decision: the stale-data pause (S4-06, ADR-007 L1) must not reuse this flag as-is.

1. **The stale flag follows the miniTicker time only.** `exchange_ts` is the event time `E` of the latest `<symbol>@miniTicker` frame (`engine/marketfeed/binance_public.py`). The `@bookTicker` stream that carries bid and ask has no event time. So:
   - if bookTicker stops while miniTicker keeps arriving, bid and ask can be old while `stale` is `false`;
   - the relay compares the exchange's clock with the API host's clock (`now - exchange_ts > 30 s`, `api/src/tradeapi/market/ws.py`). A host clock running behind hides staleness by the size of the skew; one running ahead marks fresh prices stale.

   Mitigation if the flag ever feeds a decision: keep a receive time per stream at the publisher (today one `received_ts` covers the whole quote), take staleness from the older of the bid/ask and last-price receive times, and require NTP on the host (alarm on skew).
2. **An open price socket outlives a revoked session.** The session cookie, Origin and socket count are checked once, before the socket is accepted. The relay loop never checks the session again, so after logout, session revocation, user disablement or role change an already-open socket keeps receiving prices until the browser or the server closes it. The per-session socket counter lives in the API process's memory, so it is per process and resets on restart.

   Mitigation (proposed follow-up, not in any authorised ticket): re-check the session on each 5 s heartbeat (or subscribe to a revocation channel) and close with 4401 when it is gone; test logout and revocation closing an open socket.

## Objective
Stream public BTC/USDT, ETH/USDT and BNB/USDT (A30, ADR-013) tickers from the exchange's market-data WebSocket into Redis pub/sub and on to browsers through an authenticated API WebSocket, with explicit staleness.

## Business justification
The owner needs to see live prices. The same feed later drives the 30-second stale-data pause (ADR-007 L1).

## Technical requirements
- `engine/marketfeed`:
  - connects to `wss://data-stream.binance.vision` (public, no key), streams `@bookTicker` and `@miniTicker`;
  - publishes `{symbol, bid, ask, last, exchange_ts, received_ts, source:"public"}` to `prices.<symbol>` as Decimal strings;
  - keeps the latest value in `prices:last:<symbol>`.
- Reconnect with capped exponential backoff; log each reconnect.
- `GET /api/v1/ws/prices` (Viewer+) relays messages and adds `stale: true` when `now - exchange_ts > 30s`.
- Pairs outside BTC/USDT, ETH/USDT and BNB/USDT are refused (A13, A30).


## Multi-user requirements (ADR-012, A27)
- Prices are public market data, shared by all users. The WebSocket still requires a logged-in session of any role. Nothing account-specific is sent on this channel.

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
