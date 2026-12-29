# [TD-78] Two strategies on one account each count their own losses

| Field | Value |
|---|---|
| ID | TD-78 |
| Phase | 4: Risk and execution |
| State | **SPEC**, written 29 Dec 2026 from the review of S4-28's loss count (#426). Not READY |
| GitHub | #480 (filed 29 Dec 2026) |
| Labels | `priority:medium`, `type:feature`, `area:risk`, `area:trading` |
| Depends on | S4-28 (#426, the loss count), S3-16 (#424, which strategies pass at all) |
| Requirements | ADR-008, ADR-018, ADR-019 question 5 |

## Objective
Two approved strategies can trade on one account, and the losses of one do not stop the other.

## Business justification
#424 tests a trend strategy and a range strategy, which are meant for different markets. Used one at a time, each waits while the other's market is there.

## Background
The permission gate pauses a strategy after too many losses in a row, or after losing too much of its share of the account. S4-28 measures both from the account's own books, and only from the moment the owner approved the version.

VERIFIED in the code of that change: the account's books name the approval of a purchase, but a sale does not name a strategy, and the result of the account is one number for all strategies. So when more than one strategy has traded since the approval, neither value can be told for one of them. Both are then unknown, and unknown refuses. After the first trade of a second strategy, both stay refused until both are approved again, and then it repeats.

This is on the safe side, and it blocks nothing today: no strategy is approved, and with two in force the bot stays in cash (ADR-018).

## Detailed instructions
1. Tie every sale to the strategy that opened the position. If a position has buys of two strategies, both values stay unknown.
2. Count the losses in a row from the strategy's own closed trades.
3. Measure the loss of a strategy from its own fills and its own open position at the current bid, fees included, against its approved share of the equity at its approval. The account's own limits (2% a day, 10% in total) stay as they are and count everything together.
4. Decide with an ADR, before any code, how one account runs two strategies: one bot that holds both, or two bots on one account's money. ADR-018 allows neither today.
5. Decide in the same ADR what happens when both want the same pair at the same time.

## Scope
**In:** `risk/src/riskengine/losses.py`, the practice books, one migration if a sale has to be stored with its strategy, the ADR, tests. **Out:** the thresholds (#64), the account's limits and caps, a second person's account. Any live mode, production credential or host, real money, testnet order, risk-limit change or cloud spend.

## Files or components (hypotheses until refined)
As in the scope, and `engine/strategy/launcher` if one bot is to hold two strategies.

## Dependencies
The loss count of #426 on `main`. It has to be settled before two strategies are approved for one account, not earlier.

## Security considerations
A strategy never says itself whose trade it was: the approval does. Row-level security and a cross-account test cover anything new that is stored.

## Testing requirements
- Two strategies trade by turns: each count equals the one it would have alone.
- One strategy reaches its limit and is paused; the other still trades.
- A position with buys of both, a sale without a known strategy, and a missing fill each refuse.
- Both together never exceed the account's caps, its daily limit or its floor.

## Acceptance criteria
- [ ] Losses of one strategy do not change the other's values.
- [ ] Anything that cannot be tied to one strategy refuses.
- [ ] The practice run holds two strategies at once.

## Definition of done
`docs/quality/DEFINITION_OF_DONE.md`, with evidence from real runs and a progress register entry.

## Documentation updates
The new ADR, ADR-018, ADR-019, RISK_ENGINE_ARCHITECTURE, DATABASE_ARCHITECTURE.

## Deliverables
The ADR, the change, its tests and the documents above.

## Pull request requirements
Critical (risk engine, perhaps a migration): a draft PR from the template that waits for the owner's "merge N".

## Risks and rollback
The risk is a loss counted for the wrong strategy, so that a losing one goes on. That is why anything unclear refuses. Rollback: revert the PR; both strategies are then refused as before.

## Owner approvals
The ADR, and later "merge N". Writing this ticket authorises nothing (A25).
