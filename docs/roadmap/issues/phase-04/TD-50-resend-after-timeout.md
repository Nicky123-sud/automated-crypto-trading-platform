# [TD-50] Never send an order twice after a timeout

| Field | Value |
|---|---|
| ID | TD-50 |
| Phase | 4: Risk and execution |
| State | **SPEC**, filed 25 Dec 2026 from the independent review of PR #362. Not READY |
| GitHub | #364 |
| Labels | `priority:critical`, `type:bug`, `area:trading` |
| Depends on | TD-47 (#359) |
| Requirements | ADR-011, NFR-05 |

## Objective
A send that got no answer never leads to a second order.

## Business justification
Two orders for one approval would double the position and the risk.

## Background
`TestnetClient.place` sends again after a timeout or a 5xx, once a lookup says that the order is absent (rule R2 of #219). The first request can still be on its way: the exchange accepts it for 5 seconds (`recvWindow`), and its reads can lag. One "absent" answer is then no proof. A limit order that is still open is protected, because the exchange refuses its id a second time; an order that has already filled is not. Found by reading and review, INFERRED: no order has ever been sent.

## Detailed instructions
1. Choose one and record why: never send again in the same call after a send without an answer (as TD-47 does for unclear answers), or trust an absence only after the receive window and a margin have passed. The first is simpler and is recommended.
2. The row stays `new`, and `OutcomeUnknownError` tells the caller.
3. Check that `lifecycle.reconcile` does not expire a `new` row before the same time has passed.

## Scope
**In:** `engine/execution/client.py`, `engine/execution/lifecycle.py`, tests. **Out:** new endpoints or order types; any testnet order.

## Security considerations
None.

## Testing requirements
- Mocked exchange: the first request is taken after the lookup said "absent"; one order exists at the end, for a limit and a market order.
- A send that never arrived: the row ends expired, with nothing sent twice.

## Acceptance criteria
- [ ] Both tests pass, and the first fails without the change.
- [ ] Done before the first authorised testnet order (#329).

## Definition of done
The general definition of done (`docs/quality/DEFINITION_OF_DONE.md`).

## Documentation updates
Progress register; the client's module text.

## Deliverables
The change and its tests.

## Pull request expectations
Critical (order placement): a draft PR that waits for the owner's "merge N".

## Risks and rollback
An order that never arrived is not repeated, so an entry can be missed. That is the safe failure. Revert the PR.
