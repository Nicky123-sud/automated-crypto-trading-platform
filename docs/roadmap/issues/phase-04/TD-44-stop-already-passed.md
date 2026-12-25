# [TD-44] Close a trade at once when the price has already passed its approved stop

| Field | Value |
|---|---|
| ID | TD-44 |
| Phase | 4: Risk and execution |
| State | **SPEC**, filed 24 Dec 2026 from the CI failure and the independent review of PR #346 (R1). Not READY; the fix has its own pull request |
| GitHub | #349 |
| Labels | `priority:critical`, `type:bug`, `area:risk`, `area:trading` |
| Depends on | S3-01 (#121), S4-21 (#326) |
| Requirements | A3, #122, ADR-009 |

## Objective
No open trade is left with only the 10% backstop when an approved stop exists.

## Business justification
Position size is computed from the approved stop. A trade that ignores it can lose about five times the approved 0.5%.

## Background
VERIFIED in the pinned Freqtrade: with an entry at 500 and an approved stop at 491.01, a first price of 486.20 after the fill leaves the trade open until 449. `custom_stoploss` returned a distance of 0 for a stop above the price; Freqtrade ignores 0 and keeps the class stop of -10%. The code has been on `main` since S3-01. Entries are still refused in normal use, so no trade was affected.

Backtests do not have the gap (checked in the pinned source, `optimize/backtesting.py`, `_try_close_open_order`): they set the stop from the entry's own price, which is above the approved stop.

## Detailed instructions
1. When the price is at or below the approved stop, set the stop at the price itself, so that Freqtrade closes the trade at market.
2. Do not use a limit exit: in a falling market it can rest above the price.

## Scope
**In:** the strategy base, its tests, the end-to-end run. **Out:** the approved limits, testnet orders.

## Security considerations
None.

## Testing requirements
- In the pinned Freqtrade, a first price at, just below and far below the stop gives a stop-loss exit.
- End to end, one price move that both fills the entry and passes its stop closes the trade.

## Acceptance criteria
- [ ] The end-to-end check fails without the fix and passes with it.
- [ ] A normal trade keeps its approved stop unchanged.

## Definition of done
The general definition of done (`docs/quality/DEFINITION_OF_DONE.md`).

## Documentation updates
Progress register.

## Deliverables
The fix, its tests and the end-to-end evidence.

## Pull request expectations
Critical (stop handling): a draft PR that waits for the owner's "merge N".

## Risks and rollback
A trade closes earlier than before when the price is already past its stop. Revert the PR.
