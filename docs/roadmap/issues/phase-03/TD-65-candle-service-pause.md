# [TD-65] The candle service stops asking while Binance wants silence

| Field | Value |
|---|---|
| ID | TD-65 |
| Phase | 3: Trading research and backtesting |
| State | **READY** (28 Dec 2026, Claude Web); built on the branch of #426, its pull request opens later. Filed 28 Dec 2026 after the owner asked what is still missing |
| GitHub | #445 |
| Labels | `priority:medium`, `type:feature`, `area:trading` |
| Depends on | S4-28 step 2 (#426), S3-15 (#324) |
| Requirements | NFR-05 |

## Objective
When Binance answers "too many requests", every service of ours on that address is silent for the time it names.

## Business justification
Asking on during a ban makes the ban longer, and then the practice accounts have no fresh prices.

## Background
S4-28 step 2 stores the end of the silence in `market_rounds.quiet_until`, and the practice feed keeps to it. VERIFIED on 28 Dec 2026: `engine/marketdata` does not read it. The bot asks through Freqtrade, which has its own limits and stays outside this ticket.

## Detailed instructions
1. Let the candle service read the end of the silence before each request, and wait.
2. When the candle service itself gets 429 or 418, store the end the same way, never shorter than what is stored.
3. The recorder does the same before each order book request, and keeps the trades going (added by Claude Web in the review, 28 Dec 2026).
4. Show the wait in the log and in the service status.

## Scope
**In:** The candle service, the recorder's order book requests, one database right if it is needed, tests.
**Out:** The bot's own requests; the recorder's open WebSocket. Any live mode, production credential or host, real money, risk-limit change or cloud spend.

## Files or components (hypotheses until refined)
`engine/marketdata/klines.py`, `engine/marketdata/__main__.py`, a migration for the right to read and write the time

## Dependencies
S4-28 step 2 (#426), S3-15 (#324).

## Security considerations
Public data only. The new right covers one column, not the whole table.

## Testing requirements
- A stored silence stops every request until it ends, also after a restart.
- 429 and 418 on the candle service silence the practice feed too.
- Gaps left by the silence are repaired afterwards.

## Acceptance criteria
- [ ] No request leaves the candle service during a stored silence.
- [ ] Both services keep to a silence that either of them learned of.

## Definition of done
`docs/quality/DEFINITION_OF_DONE.md`, with evidence from real runs and a progress register entry.

## Documentation updates
MONITORING_AND_ALERTING, DATABASE_ARCHITECTURE.

## Deliverables
The change, its tests and the documents above.

## Pull request requirements
Its own small draft PR from the template, every section filled.

## Risks and rollback
Low. If the time cannot be read, the service waits instead of asking.

## Owner approvals
A changed database right: the owner's "merge N". Filing this issue authorises nothing (A25).
