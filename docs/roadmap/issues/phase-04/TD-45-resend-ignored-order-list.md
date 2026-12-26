# [TD-45] Send the practice bot's order list again when the books ignored it

| Field | Value |
|---|---|
| ID | TD-45 |
| Phase | 4: Risk and execution |
| State | **SPEC**, filed 24 Dec 2026 from the independent review of PR #346 (follow-ups 1 and 2). Not READY |
| GitHub | #351 |
| Labels | `priority:medium`, `type:bug`, `area:risk`, `area:trading` |
| Depends on | S4-22 (#327), PR #346 |
| Requirements | ADR-017 |

## Objective
An open entry without an approval halts the account at once, even after the bot's clock has stepped back.

## Business justification
The practice books must show the bot's orders as they are, and a missing approval must stop trading without delay.

## Background
The bot sends its list of open orders only when the list changes. The books ignore a list that is not newer than the last one and answer `duplicate`. The bot takes that answer as delivered. If its clock steps back, the list is lost until the orders change again. An entry without an approval would then halt the account only when it fills. Its room still counts, so no cap is loosened.

## Detailed instructions
1. After a `duplicate` answer, keep the list as not delivered and send it again with a new time on the next loop. Do not stop the bot's loop, and log one warning, not one for each loop.
2. In `docs/operations/LOCAL_STACK_RUNBOOK.md`, name the halt reason "filled after it was recorded cancelled" and say that clearing the halt works there, because the fill is already in the books.

## Scope
**In:** the strategy base's report of open orders, its client, tests, the runbook. **Out:** the rule that an old list changes nothing.

## Security considerations
None. A replayed list must still change nothing.

## Testing requirements
- The bot sends the list again after `duplicate`, and stops once it is recorded.
- With a clock that steps back, an unapproved open entry halts the account as soon as the clock passes the last list's time.

## Acceptance criteria
- [ ] Both tests pass, and fail without the change.
- [ ] The runbook covers the halt reason.

## Definition of done
The general definition of done (`docs/quality/DEFINITION_OF_DONE.md`).

## Documentation updates
Runbook and progress register.

## Deliverables
The change, its tests and the runbook text.

## Pull request expectations
Critical (feeds risk decisions): a draft PR that waits for the owner's "merge N".

## Risks and rollback
Repeated requests while the clock is behind; at most one for each loop. Revert the PR.
