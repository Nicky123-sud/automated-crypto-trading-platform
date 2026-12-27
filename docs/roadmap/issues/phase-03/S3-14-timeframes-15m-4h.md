# [S3-14] Add the 15m and 4h research timeframes end to end

| Field | Value |
|---|---|
| ID | S3-14 |
| Phase | 3: Trading research and backtesting |
| State | **SPEC**, filed 24 Dec 2026 (owner's completion directive). Not READY: Claude Web refines it against the code and marks it READY |
| GitHub | #323 (filed 24 Dec 2026 on the owner's completion directive) |
| Labels | `priority:high`, `type:feature`, `area:backend` |
| Depends on | S1-08 (#9, DONE), TD-29 (#233, DONE) |
| Requirements | FR-05, FR-06; owner directive, 24 Dec 2026 (section 2B) |

## Objective
Candles for 5m, 15m, 1h, 4h and 1d can be downloaded, stored, checked for gaps, served and charted for BTC/USDT, ETH/USDT and BNB/USDT.

## Business justification
The owner's directive names five research timeframes; two of them cannot be stored today.

## Background
VERIFIED at `c2bd319`: the `candles` table check, `engine/downloader/store.py`, the API's `Timeframe` type and the dashboard list all allow only 1m, 5m, 1h and 1d.

## Detailed instructions
1. Migration with the next free number: extend the `timeframe` check. A downgrade refuses while 15m or 4h rows exist, rather than deleting them.
2. Extend the downloader and its gap rules; keep checksum checks and UTC open times.
3. Extend the API type, regenerate `openapi.json` and `schema.ts`, and add the chart choices.
4. Keep 1m: calibration uses it.

## Implementation scope
**In:** the steps above, their tests and documentation.
**Out:** Resampling one timeframe from another, strategy changes, any new pair. Any live mode, production credential or host, real money, risk-limit change or cloud spend.

## Files or components (hypotheses until refined)
`db/migrations/versions/`, `engine/downloader/`, `backtest/src/backtest/candles.py`, `api/src/tradeapi/market/routes.py`, `web/src/features/overview/`

## Dependencies
S1-08 (#9, DONE), TD-29 (#233, DONE)

## Security considerations
Public data only; no key.

## Testing requirements
- Migration up, down and refusal to drop rows.
- Insert twice gives no duplicate; a removed candle is reported as a gap; UTC boundaries for 4h.
- Contract and chart tests.

## Acceptance criteria
- [ ] A real public download of each new timeframe for the three pairs reports rows and gaps, and a second run inserts nothing.
- [ ] The API and the chart serve both.
- [ ] CI green.

## Definition of done
The general definition of done (`docs/quality/DEFINITION_OF_DONE.md`), with evidence from real runs and a progress register entry.

## Documentation updates
DATABASE and SYSTEM_ARCHITECTURE timeframe lists.

## Deliverables
Migration, code, download evidence.

## Pull request expectations
One draft PR on its own branch from the template, split if it cannot be reviewed in detail. It waits for the owner's "merge N" (A47).

## Risks and rollback
Schema change on a hypertable. Tested downgrade.

## Owner approvals
Non-critical: a draft PR with evidence, review and the owner's "merge N" (A47). The data run is on the owner's machine or an evidence workflow. Filing this issue authorises nothing (A25).
