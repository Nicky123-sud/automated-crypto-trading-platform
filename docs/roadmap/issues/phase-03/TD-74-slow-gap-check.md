# [TD-74] The check for missing candles takes minutes on a long history

| Field | Value |
|---|---|
| ID | TD-74 |
| Phase | 3: Trading research and backtesting |
| State | **IN REVIEW** (READY by Claude Web on 29 Dec 2026, built the same day; the owner approved the merge on 29 Dec 2026) |
| GitHub | #464 |
| Labels | `priority:high`, `type:bug`, `area:trading` |
| Depends on | S3-15 (#324, DONE in code) |
| Requirements | FR-05, NFR-05 |

## Objective
The candle service checks years of stored candles in seconds, with the same result as today.

## Business justification
After each restart, and once a day, the candles must be current again quickly. Otherwise new data waits behind a slow check.

## Background
Found on the owner's laptop on 28 Dec 2026 with five years of 5m candles: the service's first pass took 75 minutes, and it was unhealthy meanwhile (docs/evidence/laptop/2026-12-28-laptop-runs.md, section 3, PR #459). `find_gaps` joins the table with a list of every expected candle. PostgreSQL expects 1,000 rows from that list whatever its length, and may look each candle up in every 30-day chunk of the table.

## Detailed instructions
1. Read the stored candles of the series once and compare neighbours, with the two edges of the checked time. No join, and no planner setting.
2. Same result as before: gaps inside and at both edges, an empty series, rows that are not on the timeframe's grid.

## Scope
**In:** `find_gaps` and its tests.
**Out:** The table, its indexes and chunks. Any live mode, production credential or host, real money, risk-limit change or cloud spend.

## Files or components
`engine/downloader/store.py`, `db/tests/test_candle_store.py`, `engine/tests/test_downloader_store.py`

## Dependencies
S3-15 (#324).

## Security considerations
Read only, with the rights the services already have. All values stay query parameters.

## Testing requirements
- The old and the new check give the same gaps on random series of all six timeframes.
- On five years over some 60 chunks, the plan that PostgreSQL ran has no join and reads each chunk once.

## Acceptance criteria
- [ ] Both tests above pass in CI.
- [ ] Five years of 5m candles are checked in seconds, with the measured time in the pull request.

## Definition of done
`docs/quality/DEFINITION_OF_DONE.md`, with evidence from real runs and a progress register entry.

## Documentation updates
Progress register, BACKLOG.

## Deliverables
The change and its tests.

## Pull request requirements
Its own small draft PR from the template, every section filled.

## Risks and rollback
Low. A wrong result would leave a gap unfilled or read stored candles again; the comparison with the old check guards against both. Rollback is a revert; nothing stored changes.

## Decision: the health check stays as it is
`candles` is healthy when every series was current in the last rounds. During a first pass they are not current, so "unhealthy" is true, and nothing restarts the container because of it. Its start period of ten minutes covers a first pass once this check is fast.

## Owner approvals
The owner's "merge N". Filing this issue authorises nothing (A25).
