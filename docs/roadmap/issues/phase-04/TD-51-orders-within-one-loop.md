# [TD-51] Record an exit order that the bot places and cancels within one loop

| Field | Value |
|---|---|
| ID | TD-51 |
| Phase | 4: Risk and execution |
| State | **IN PROGRESS**, filed 25 Dec 2026 from a CI failure on PR #357 |
| GitHub | #366 |
| Labels | `priority:high`, `type:bug`, `area:trading` |
| Depends on | S4-22, practice part (#346) |
| Requirements | ADR-017, NFR-06 |

## Objective
Every order the practice bot places is on our record, however short its life.

## Business justification
The owner must be able to trust that the order list is complete. The same gap makes the required `practice end-to-end` check fail by chance on any pull request.

## Background
VERIFIED in the pinned Freqtrade. In one loop the bot places a stop, asks for the price again and, if it has just passed the stop, cancels that stop and sells at market. Our record comes from the list of open orders sent at the start of each loop and from fills. Such a stop is in neither, so it is missing for good. Money, balances and limits are not affected. #346 named this as a known limitation.

## Detailed instructions
1. With a trade's fills, the strategy base also reports each exit order that closed without a fill, once, and repeats it until it arrives, as with a fill.
2. The risk service records it through the existing database function; what it became still comes from the books.
3. Entries are not reported this way: Freqtrade deletes an entry that never filled.

## Scope
**In:** `engine/strategy/{base,risk_http}.py`, `risk/src/riskengine/{contracts,practice,app}.py`, the end-to-end run, tests. **Out:** testnet and live accounts, any limit, any migration.

## Security considerations
Signed and bounded like the other practice reports. It can never approve an entry.

## Testing requirements
- The end-to-end run makes the price fall right after the stop is placed, so the case is hit every time.
- Database: recorded once, never from filled to cancelled, an entry refused.

## Acceptance criteria
- [ ] The end-to-end run fails without the change and passes with it.
- [ ] An undelivered report holds back entries, never exits.

## Definition of done
The general definition of done (`docs/quality/DEFINITION_OF_DONE.md`).

## Documentation updates
ADR-017, RISK_ENGINE_ARCHITECTURE, progress register.

## Deliverables
The change and its tests.

## Pull request expectations
Critical (risk service, bot reporting): a draft PR that waits for the owner's "merge N".

## Risks and rollback
The bot and the risk service must be updated together, as they are in the local stack. Revert the PR.
