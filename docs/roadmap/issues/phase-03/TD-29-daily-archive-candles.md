# [TD-29] Candle downloader: daily archives for the current month

| Field | Value |
|---|---|
| ID | TD-29 |
| Phase | 3 (research data). Batch 10, Track B3 |
| State | READY (batch 10, named by the owner in the prompt refreshed by Claude Web on 10 Dec 2026); filed in step 0 |
| GitHub | #233 (published 11 Dec 2026 with `publish_phase_issues.sh`, batch 10 step 0) |
| Labels | `priority:medium`, `type:feature`, `area:trading` |
| Depends on | S1-08 (DONE, the public candle downloader and store) |
| Requirements | FR-16 (backtests on enough history), NFR-06 (data integrity) |

## Business outcome
The research store reaches the last complete UTC day, not only the last complete month, so a backtest or walk-forward window is never short by up to a month.

## Scope
1. The public candle downloader (`engine/downloader/`) also reads Binance Vision **daily** archives for the current month, after the monthly archives.
2. Each daily file is checked against its published checksum, exactly like the monthly files; a mismatch refuses the file.
3. Same pairs only: BTC/USDT, ETH/USDT and BNB/USDT (A30, ADR-013). Public data only; no key, no account.
4. Idempotent: a re-run inserts nothing twice (the store's existing conflict rule).
5. After merge-ready tests, load 1 Dec 2026 to the last complete UTC day for the three pairs on the owner's machine and report counts and gaps from the database.

## Out of scope
Other pairs, other venues, live streams (S2-07), trades or order-book data.

## Prerequisites
None beyond S1-08.

## Files likely affected (hypotheses until verified)
`engine/downloader/binance_vision.py`, its command-line entry, `engine/tests/test_downloader*.py`, `docs/architecture/DATA_ARCHITECTURE.md` or the downloader's section of the docs.

## API and data contracts
Input: `https://data.binance.vision/data/spot/daily/klines/<SYMBOL>/<interval>/<SYMBOL>-<interval>-<YYYY-MM-DD>.zip` and its `.CHECKSUM`. Output: rows in the existing `candles` table. No new table, no migration.

## Security and financial impact
None on orders or keys: public market data. Downloads use the existing https-only, allowlisted fetch; an archive is treated as untrusted input (checksum before parsing, size limits as for the monthly files).

## Failure modes
- A daily file not yet published (today, or late publishing): skipped and reported, never an error that stops the run.
- A checksum mismatch or a corrupt archive: the file is refused and reported; nothing from it is inserted.
- A day already loaded from a monthly file: no duplicate rows.
- The network fails mid-run: the run stops with a clear message; a re-run continues.

## Implementation steps
1. A function that lists the daily files from the first day after the last complete month to yesterday (UTC).
2. Fetch, verify, parse and insert with the existing code paths.
3. Tests with mocked HTTP.
4. The local load and the report.

## Migration and backward compatibility
None. The monthly path is unchanged.

## Tests
Unit tests with mocked HTTP (no network in CI): the list of days at month boundaries; a checksum mismatch refuses the file; a missing day is skipped; a re-run inserts nothing twice; only the three pairs are accepted.

## Test commands
`uv run --locked pytest engine/tests -q -k downloader`; the database store tests in `db/tests/test_candle_store.py` (CI).

## Acceptance criteria
- Daily archives are read for the current month, each checksum-verified; a mismatch refuses the file (tested).
- A re-run is idempotent (tested).
- No network call in CI.
- The local load reaches the last complete UTC day; counts and gaps reported from the database (VERIFIED), no data committed.

## Evidence
CI run link; the local counts per pair and the gap report (in the PR and progress register, counts only).

## Documentation
The downloader docs; the progress register.

## Rollback
Revert the PR; rows already loaded are valid public candles and may stay.

## Owner approvals
Before starting: the batch 10 prompt. Before merging: the owner's "merge N" (non-critical).

## Definition of done
The general DoD.
