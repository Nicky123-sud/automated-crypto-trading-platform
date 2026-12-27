# [TD-62] An entry right after a losing sale is judged on the equity from before it

| Field | Value |
|---|---|
| ID | TD-62 |
| Phase | 4: Risk and execution |
| State | **IN REVIEW**, filed 27 Dec 2026 from a failed practice check of PR #419 |
| GitHub | #420 |
| Labels | `priority:high`, `type:bug`, `area:trading` |
| Depends on | S4-21 practice part (#341, merged) |
| Requirements | FR-22, FR-23, A5, A44, A72, NFR-06 |

## Objective
No entry is approved on an equity value that is older than the account's last fill, so the 2% daily loss limit, the capital floor, the 0.5% sizing and the exposure caps see every loss that is already in the books.

## Business justification
The approved limits must hold in the seconds after a loss, which is when they matter most.

## Background
The practice feed records equity every ten seconds. The risk service uses the newest value, up to 90 seconds old. A sale that lands between two rounds is in the books at once, but not in that value. In a practice run on 27 Dec 2026 a sale took the day's loss above 2%, and one second later the service approved two entries. Usually Freqtrade leaves a pair alone until the next candle, and that hid the gap; here the sale happened at the change of candle. The gap exists on `main` since #341 and only concerns simulated money: nothing else can place an order.

## Detailed instructions
1. When the service reads the equity, it also reads whether the books hold a fill recorded at or after the time of that value.
2. If so, an entry that passes the day, capital and floor checks is refused with `equity_older_than_fill`. It is not a pause: the next round of the feed (ten seconds) ends it.
3. The earlier checks keep their order, so a loss or a floor breach that is already visible is still named and still pauses the day.
4. The practice run checks that no entry is on record between the loss and the refusal by the daily limit.

## Scope
**In:** the read, one refusal, its words on the signals page, tests, documentation. **Out:** any limit, the interval of the feed, a database change, testnet accounts (their balance feed is the open part of #326 and must meet the same rule).

## Files or components
`risk/src/riskengine/{pipeline,snapshots,app}.py`, `risk/tests/`, `risk/e2e/practice_run.py`, `web/src/features/signals/words.ts`, `docs/architecture/RISK_ENGINE_ARCHITECTURE.md`

## Security considerations
The change can only refuse more. It reads two tables the risk service already reads, for its own account scope.

## Testing requirements
- A loss above 2% recorded after the last equity value: the entry is refused, no pause is recorded for that reason, and after the next round the daily limit refuses and pauses.
- A buy recorded after the last value refuses as well; after the next round an entry is judged as before.
- A loss that is already visible is still named first.
- The practice run with the real bot.

## Acceptance criteria
- [ ] No entry is approved on an equity value older than the account's last fill.
- [ ] The refusal ends with the next equity value and never pauses the day by itself.
- [ ] No approved limit changed.

## Definition of done
The general definition of done (`docs/quality/DEFINITION_OF_DONE.md`).

## Documentation updates
RISK_ENGINE_ARCHITECTURE, progress register.

## Deliverables
The check and its tests.

## Pull request expectations
Critical (risk engine logic): a draft PR that waits for the owner's "merge N".

## Risks and rollback
Low: after each fill the account waits up to about ten seconds for its next entry. Revert the commit.
