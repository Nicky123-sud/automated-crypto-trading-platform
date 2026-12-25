# [TD-47] An accepted order whose answer cannot be read is unknown, not rejected

| Field | Value |
|---|---|
| ID | TD-47 |
| Phase | 4: Risk and execution |
| State | **SPEC**, filed 25 Dec 2026 from the independent review of PR #354. Not READY |
| GitHub | #359 |
| Labels | `priority:critical`, `type:bug`, `area:trading` |
| Depends on | S4-10 (#68), TD-39 (#319) |
| Requirements | ADR-011, NFR-05 |

## Objective
An order the exchange accepted is never recorded as rejected.

## Business justification
A rejected order is final: the halt does not cancel it and the reconciler does not follow it, while it is open on the exchange.

## Background
VERIFIED on `d836b4c` with a probe on the mocked exchange: when a `POST` for a new order is answered with status 200 and a body that cannot be read, `TestnetClient.place` raises `ExchangeError`. `engine/execution/lifecycle.py` reads that as a definite refusal and records `rejected`. No order has ever been sent, so nothing was affected.

## Detailed instructions
1. In `place`, treat an answer that is not a clear refusal (status 4xx with an exchange code) and not a readable order as unknown: look the order up again, and raise `OutcomeUnknownError` when the attempts run out.
2. The row stays `new` for the reconciler.
3. Check the same case in `cancel` and in the lookup.

## Scope
**In:** `engine/execution/client.py`, its tests, the lifecycle tests. **Out:** any new endpoint, retry limit or order type; any testnet order.

## Security considerations
No answer body in a message or log: it can hold account data.

## Testing requirements
- Status 200 with HTML, an empty body, a list, an object without the fields, and a number that is not a number: found by the next lookup, and placed once.
- The same with the lookup unanswered: `OutcomeUnknownError`, row still `new`.
- A real refusal is still `rejected`.

## Acceptance criteria
- [ ] Every test above passes, and fails without the change.
- [ ] Done before the first authorised testnet order (#329).

## Definition of done
The general definition of done (`docs/quality/DEFINITION_OF_DONE.md`).

## Documentation updates
Progress register; the client's module text if a rule changes.

## Deliverables
The change, its tests and the documents above.

## Pull request expectations
Critical: a draft PR that waits for the owner's "merge N".

## Risks and rollback
An extra lookup after an odd answer. Revert the PR.
