# [S3-15] Supervised market-data service: scheduled candles, gap repair and the recorder

| Field | Value |
|---|---|
| ID | S3-15 |
| Phase | 3: Trading research and backtesting |
| State | **IN REVIEW** (27 Dec 2026). Public data only, opt-in services, retention off until the owner approves a period. The 24-hour run (criterion 1) needs the owner's computer, so the issue stays open after the PR. Critical: a new database role and CI. Owner's "merge N" |
| GitHub | #324 (filed 24 Dec 2026 on the owner's completion directive) |
| Labels | `priority:high`, `type:feature`, `area:backend`, `area:devops` |
| Depends on | S3-14 (#323), S1-09 (#10, DONE), S2-07 (#41) |
| Requirements | FR-05, NEW-2, NFR-01 |

## Objective
Historical candles, order books and public trades keep themselves current and recover by themselves after an interruption.

## Business justification
Charts, calibration and paper-versus-backtest checks need continuous data. Today it depends on someone running commands.

## Background
VERIFIED at `c2bd319`: the candle downloader and the recorder are command-line tools; neither is a compose service and nothing schedules them. The only market-data service is the live price relay, in an opt-in profile.

## Detailed instructions
1. Add one opt-in compose service that downloads closed candles after each interval, and one for the existing recorder.
2. On start and daily, detect gaps and refill them from the public archive or API; a gap that cannot be filled stays recorded.
3. Write a last-success time per pair and timeframe for the health page (S2-17, #290).
4. Set a retention rule for order books and trades by disk use, off until the owner approves a period.

### As built (27 Dec 2026)
- `engine/marketdata` reads `/api/v3/klines` for every pair and timeframe whose newest closed candle is not stored; the exchange's clock decides what is closed. All repair goes through that API (1,000 candles a request), not the archive. An empty database gets 30 days.
- `engine/recorder` runs without an end and records what it missed: trades by their numbers, order books by time.
- `market_data_status` and `market_data_gaps` (migration 0038) and the role `market_app`, which cannot delete. The health page (S2-17) does not show the status yet; `afrikafx status` does.
- The retention rule works by whole days and disk use, is off in `config/market_data.toml`, and only the database owner can apply it.
- The 24-hour run is one command: `.\afrikafx.cmd market-data --test-hours 24`.

## Implementation scope
**In:** the steps above, their tests and documentation.
**Out:** Trading decisions on this data, private endpoints, cloud storage. Any live mode, production credential or host, real money, risk-limit change or cloud spend.

## Files or components (hypotheses until refined)
`engine/downloader/`, `engine/recorder/`, `infra/compose/compose.yaml`

## Dependencies
S3-14 (#323), S1-09 (#10, DONE), S2-07 (#41)

## Security considerations
No credential in these services. Read-only file systems and dropped capabilities as in the other services. Never delete data without an approved retention value.

## Testing requirements
- Kill and restart mid-download: no duplicate, no missing day.
- Connection cut during recording: the gap is recorded and the service resumes.
- Clock test at UTC midnight and month end.

## Acceptance criteria
- [ ] A 24-hour local run keeps every timeframe current, with one forced interruption recovered.
- [ ] Row counts, gaps and reconnects recorded as evidence.
- [ ] CI green with a recorded fixture; CI does not depend on Binance.

## Definition of done
The general definition of done (`docs/quality/DEFINITION_OF_DONE.md`), with evidence from real runs and a progress register entry.

## Documentation updates
RUNBOOK (start, stop, gap repair).

## Deliverables
Services, tests, 24-hour evidence.

## Pull request expectations
One draft PR on its own branch from the template, split if it cannot be reviewed in detail. It waits for the owner's "merge N" (A47).

## Risks and rollback
Disk growth and rate limits. Stop the profile.

## Owner approvals
Non-critical: a draft PR with evidence, review and the owner's "merge N" (A47). The retention period is the owner's. Filing this issue authorises nothing (A25).
