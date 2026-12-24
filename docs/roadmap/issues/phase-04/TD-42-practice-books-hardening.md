# [TD-42] Practice account books: recovery after a lost approval, price checks and a separate role

| Field | Value |
|---|---|
| ID | TD-42 |
| Phase | 4: Risk and execution |
| State | **SPEC**, filed 24 Dec 2026 from the independent review of PR #341 (R3, R5, R6). Not READY |
| GitHub | #344 |
| Labels | `priority:medium`, `type:feature`, `area:risk`, `area:trading` |
| Depends on | S4-21 (#326, PR #341) |
| Requirements | ADR-017, ADR-011 |

## Objective
A practice account recovers from a badly timed bot restart, and a faulty bot cannot book an impossible price.

## Background
VERIFIED by the reviewer on PR #341: (1) a bot restart between placing an entry and its fill loses the approval link, and the refused fill halts the account again after every clear; (2) a buy reported at 1 USDT and a sale at 5,000,000 USDT are booked; (3) the feed connects as `risk_login`, which can also write approvals. All three fail closed or need a faulty bot, and concern practice accounts only.

## Detailed instructions
1. Save the approval and client order ids when the order is placed, so that a restart keeps them.
2. Refuse a fill whose price is far from the latest stored bid, both ways. State the tolerance and why; a stale bid must not lose a real exit.
3. Give the practice feed its own database role with only the rights it uses.

## Scope
**In:** the steps above, tests and ADR-017. **Out:** testnet and live accounts, any limit change, a way to edit booked fills.

## Security considerations
Least privilege for the feed; no new secret in the repository.

## Testing requirements
- Restart between order and fill, inside the pinned Freqtrade.
- Prices at, inside and outside the tolerance; a stale bid with a real exit.
- Exact grants of the new role; cross-account refusal.

## Acceptance criteria
- [ ] A restart at any moment of an entry leaves the account trading, with the fill booked once.
- [ ] The two prices above are refused.
- [ ] The feed cannot write an approval.

## Definition of done
The general definition of done (`docs/quality/DEFINITION_OF_DONE.md`).

## Documentation updates
ADR-017, LOCAL_STACK_RUNBOOK, DATABASE_ARCHITECTURE.

## Pull request expectations
One draft PR. Critical (risk engine, grants): waits for the owner's "merge N".

## Risks and rollback
A tolerance that is too tight refuses real fills and halts the account. Revert the PR.
