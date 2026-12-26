# [TD-56] The one-command start also runs and checks the practice account's service

| Field | Value |
|---|---|
| ID | TD-56 |
| Phase | 2: Backend and dashboard |
| State | **READY** (Claude Web, 25 Dec 2026, under the owner's completion directive of 24 Dec 2026) |
| GitHub | #383 |
| Labels | `priority:high`, `type:feature`, `area:infra` |
| Depends on | TD-40 (#321), S4-21 (#326), S4-23 (#328), TD-42 (#344) |
| Requirements | Owner directive, 24 Dec 2026 (section 4) |

## Objective
`.\afrikafx.cmd start` starts the practice account's price and balance service (`practicefeed`), and `status` says whether it works.

## Business justification
Without it the practice account's balance is unknown, so the risk service refuses every practice entry. The owner should not need a separate Docker command.

## Background
The service needs an account that has a starting balance labelled `simulated`, equal to the practice bot's own `dry_run_wallet`. The bot must serve the same account. Today the owner has to put the account's id in `infra/compose/.env` by hand.

## Detailed instructions
1. Use `TRADEPLAT_ACCOUNT_ID` from `.env`; if empty, the owner's only account.
2. If that account has a matching practice starting balance, give its id to the bot and the service, and start the service. Otherwise start neither with the account and say what is missing.
3. Report the service in `start` and `status`: healthy, no prices, unknown balance, or not running. It is a note, not a failure: the dashboard works without it.
4. `stop` and `logs practicefeed` cover it.

## Scope
**In:** the steps above, their tests and guide. **Out:** setting the balance (the owner does it once, with a security key), approving a strategy, gate thresholds (#64), risk limits, clearing a halt, testnet or live.

## Security considerations
The tool only reads the balance. The bot's account binding cannot enable a trade: entries still need an approved configuration, a cleared halt and the permission gate.

## Testing requirements
- Unit tests for each case of steps 1 to 3.
- `local-start` in CI: nothing joined without a balance; with one, the service records equity, every halt stays, and the bot has no approved configuration.

## Acceptance criteria
- [ ] With a matching practice balance, one command starts the service and a balance is recorded.
- [ ] Without one, the report says what is missing and the rest starts as before.
- [ ] No command sets a balance, clears a halt or approves a strategy.

## Definition of done
The general definition of done (`docs/quality/DEFINITION_OF_DONE.md`).

## Documentation updates
`RUN_IN_BROWSER.md`, `LOCAL_STACK_RUNBOOK.md`, progress register.

## Deliverables
The change to `scripts/afrikafx.py` and its tests.

## Pull request expectations
One draft PR. It touches a CI workflow (critical): waits for the owner's "merge N".

## Risks and rollback
Revert the PR; the service can still be started by hand.
