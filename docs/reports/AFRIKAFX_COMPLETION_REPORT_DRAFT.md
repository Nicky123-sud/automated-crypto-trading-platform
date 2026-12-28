# AfrikaFX completion report (S7-10, #336): DRAFT

**Draft of 28 Dec 2026, against `main` at `9323824`. Not signed. It closes nothing, passes no gate and is not permission for live trading.**

Verdicts: **pass** (evidence on `main`), **fail** (shown not to hold), **not shown** (nobody has run it, or nothing on `main` proves it).

## How to read this

- The owner's directive of 24 Dec 2026 is not stored in the repository. The rows are the acceptance criteria of the 16 tickets filed from it (#321 to #336). OWNER DECISION REQUIRED: is this list complete?
- "CI" is the run on `9323824`, all 22 jobs green: [run 52174393883](https://github.com/Nicky123-sud/automated-crypto-trading-platform/actions/runs/52174393883). It runs on GitHub's computers, not the owner's.
- "Practice" is simulated money with the dry-run bot. The repository records no order sent to a real venue, testnet included.
- The run length and the pass limits were not agreed with the owner before this draft, which #336 step 1 requires.

## Requirements

| # | Ticket | Requirement | Verdict | Evidence, or what is missing |
|---|---|---|---|---|
| 1 | TD-40 #321 | Portfolio and metrics are labelled simulated for the bound account | pass | [local_start_check.py](../../.github/scripts/local_start_check.py), CI `local-start` |
| 2 | TD-40 #321 | A second account still gets `unavailable` | pass | [test_read_endpoints_unit.py](../../api/tests/test_read_endpoints_unit.py), CI `quality-api` |
| 3 | TD-40 #321 | With the settings empty, behaviour is unchanged | pass | [test_api_settings.py](../../api/tests/test_api_settings.py), CI `quality-api` |
| 4 | TD-41 #322 | The owner opens Backtests from the dashboard | pass | [admin-view.spec.ts](../../web/e2e/admin-view.spec.ts), CI `e2e` |
| 5 | TD-41 #322 | An account-only user never sees the control and the API refuses it | pass | Same file, second case |
| 6 | TD-41 #322 | A wrong code changes nothing | pass | Same file, first case |
| 7 | S3-14 #323 | A real download of 15m and 4h reports rows and gaps, and a second run inserts nothing | not shown | Done on the laptop on 28 December: the second run inserted 0 rows. Its record is not on `main` yet, so this becomes **pass** when that is merged |
| 8 | S3-14 #323 | The API and the chart serve both | not shown | Code and tests are there ([ChartParts.tsx](../../web/src/features/overview/ChartParts.tsx)); nobody has recorded seeing real 15m and 4h candles in the chart |
| 9 | S3-15 #324 | A 24-hour local run keeps every timeframe current, with one interruption recovered | not shown | No finished run |
| 10 | S3-15 #324 | Row counts, gaps and reconnects recorded | not shown | Comes with row 9 |
| 11 | S3-15 #324 | CI does not depend on Binance | pass | [test_marketdata.py](../../engine/tests/test_marketdata.py) and its recorded fixture, CI |
| 12 | S4-20 #325 | Options, evidence, one recommendation, ADR-011 rules R1 to R7, the owner's decision | pass | [ADR-017](../adr/ADR-017-practice-account-books.md), practice accounts only |
| 13 | S4-21 #326 | With fresh inputs the risk service knows the equity and the start of the day | pass, practice only | [test_practice_db.py](../../risk/tests/test_practice_db.py). Not built for testnet accounts |
| 14 | S4-21 #326 | With any input missing it still refuses | pass, practice only | Same file, `test_a_stale_price_or_a_missing_feed_refuses` |
| 15 | S4-22 #327 | Reconciliation succeeds after a start and the risk service passes that check | pass, practice only | Same file, `test_after_the_service_starts_only_a_later_check_lets_an_entry_through`; CI `practice end-to-end`. The testnet worker is not built |
| 16 | S4-22 #327 | A bot order appears once, with its approval and fills | pass, practice only | [test_practice_orders_db.py](../../risk/tests/test_practice_orders_db.py) |
| 17 | S4-22 #327 | A halt cancels open entries without a manual step | pass, practice only | [practice_run.py](../../risk/e2e/practice_run.py), CI `practice end-to-end` |
| 18 | S4-23 #328 | The bot reports the approved version; an unapproved or delayed change never takes effect; with nothing approved it stays in cash | pass | [test_configuration_db.py](../../risk/tests/test_configuration_db.py), CI `practice end-to-end` |
| 19 | S4-24 #329 | Testnet execution mode: approved ADR, no production host, case list | not shown | Ticket is SPEC; nothing built |
| 20 | S4-25 #330 | Two accounts run in isolation; removing one leaves the other | not shown | Ticket is SPEC; nothing built |
| 21 | S4-26 #331 | Every signal of a scripted practice run appears once, with its outcome | pass, practice only | [test_practice_signals_db.py](../../risk/tests/test_practice_signals_db.py), CI `practice end-to-end` |
| 22 | S4-26 #331 | Another account's signals are never returned | pass | [test_signals_routes.py](../../api/tests/orders/test_signals_routes.py) |
| 23 | S6-14 #332 | Every service returns healthy without help, halt unchanged | pass in CI, not shown on Windows | [practice_recovery.py](../../risk/e2e/practice_recovery.py), CI `practice recovery` and `stack`. A real reboot of the laptop is not recorded |
| 24 | S6-14 #332 | No entry is approved before a successful reconciliation | pass, practice only | [test_practice_db.py](../../risk/tests/test_practice_db.py), `test_entries_wait_for_the_first_check_after_a_start` |
| 25 | S6-14 #332 | A recorded 72-hour local run | not shown | No finished run |
| 26 | S6-15 #333 | A drill restores a backup, verifies the audit chain and matches the ledger | pass in CI, not shown on Windows | [local_start_check.py](../../.github/scripts/local_start_check.py), CI `local-start`. The owner's own backup and nightly task are not recorded |
| 27 | S6-15 #333 | A failed backup is visible | pass | Same script; [test_monitor_db.py](../../risk/tests/test_monitor_db.py) |
| 28 | S6-16 #334 | A stopped trading worker halts the account and alerts within the limits | pass, practice only | [test_monitor_db.py](../../risk/tests/test_monitor_db.py), CI `practice end-to-end` |
| 29 | S6-16 #334 | The first alert arrives within 60 seconds in a recorded drill | not shown | The drill on the owner's computer has not been done |
| 30 | S6-16 #334 | An unacknowledged critical alert repeats | pass | Same file, `test_a_critical_alert_is_told_again_until_it_is_seen` |
| 31 | S7-09 #335 | The whole run is green in CI from one command | pass, practice only | CI `practice end-to-end`, `practice recovery`, `practice refusals` |
| 32 | S7-09 #335 | The whole run is green on the owner's machine from one command | **fail** | `practice-test --all` ended NOT PASSED twice on 28 December (version `8fd5956d`), on a laptop that also ran the long tests. In the second run 15 of 20 recovery cases passed; the refusals part passed on its own, 23 of 23. The record is not on `main` yet |
| 33 | S7-09 #335 | Every scenario has a result and no skipped one counts as passed | pass in CI, incomplete on Windows | [practice_cases.py](../../risk/e2e/practice_cases.py), [test_practice_cases.py](../../risk/tests/test_practice_cases.py) |
| 34 | S7-10 #336 | Full run on practice and on testnet, with planned interruptions, a restore and a kill-switch drill | not shown | The kill-switch drill is #73; testnet runs are not authorised |
| 35 | S7-10 #336 | Results compared with the backtest over the same period, with costs | not shown | No strategy has a G1 or G2 verdict; the judged runs wait for #451 |
| 36 | S7-10 #336 | The owner signs or rejects the report | not shown | Draft |

## Failures and limits

One row is a **fail**: the practice test on the owner's computer (row 32). Of the other 35 rows, 11 are not shown, 3 are shown in CI but not on Windows, and 9 hold for practice accounts only.

- **On a slow computer one late approval can keep a pair refused for up to 15 minutes.** Seen in the practice test on Windows; the cause is inferred. It never allows too much exposure.
- The check for missing candles took 18 minutes for one series with a five-year history.
- **The bot cannot take an ordinary practice trade yet.** The permission gate has no approved thresholds (#64), so every entry is refused. The end-to-end run replaces those thresholds with test-only ones.
- Freqtrade fills a stop that the price jumped over at the stop's own price, so practice results are optimistic.
- Order books and trades that were missed cannot be read again.
- A laptop that sleeps, or loses power or internet, does not watch open practice positions. The independent watchdog (#88) does not exist.
- The backtest does not stop for the day after a 2% loss (#451).

## Not proven

Any profit; any behaviour on a real venue; partial fills on a real venue; two accounts side by side; operation over days on the owner's computer.
