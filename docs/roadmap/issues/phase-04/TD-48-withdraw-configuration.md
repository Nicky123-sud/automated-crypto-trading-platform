# [TD-48] Withdraw an approved strategy configuration

| Field | Value |
|---|---|
| ID | TD-48 |
| Phase | 4: Risk and execution |
| State | **SPEC**, filed 25 Dec 2026 from S4-23 (#328, PR #358). Not READY |
| GitHub | #360 |
| Labels | `priority:high`, `type:feature`, `area:backend`, `area:trading` |
| Depends on | S4-23 (#328), S3-09 (#55) |
| Requirements | FR-11, FR-32, A15 |

## Objective
The owner can take a strategy configuration out of force, and the bot goes to cash.

## Business justification
Today the owner can only replace a configuration or halt the account. After approving a second strategy, the bot stays in cash for good, because two are in force and neither can be withdrawn.

## Background
`strategy_config_cancel` works only before an approval takes effect. The launcher treats two strategies in force as cash (ADR-018).

## Detailed instructions
1. A database function and API route that end a configuration in force, for the account owner only, with the hardware-key step and an audit row.
2. It takes effect at once: it only lowers risk.
3. `strategy_config_in_force` leaves it out; an older approval never comes back into force.
4. A new approval of the same content needs the normal delay again.

## Scope
**In:** migration, API, tests, runbook. **Out:** the screen (S3-09b), any change of the 24 hours.

## Security considerations
The owner of another account cannot withdraw it. Withdrawing never raises risk.

## Testing requirements
- Withdrawn: not in force, the bot goes to cash, positions keep their stops.
- Two strategies in force, one withdrawn: the bot runs the other.
- Another account, a missing key step, a repeated call.

## Acceptance criteria
- [ ] The end-to-end run shows a withdrawal putting the bot in cash.
- [ ] Every test above passes.

## Definition of done
The general definition of done (`docs/quality/DEFINITION_OF_DONE.md`).

## Documentation updates
ADR-018, DATABASE_ARCHITECTURE, LOCAL_STACK_RUNBOOK, progress register.

## Deliverables
The change, its tests and the documents above.

## Pull request expectations
Critical: a draft PR that waits for the owner's "merge N".

## Risks and rollback
An older configuration returning by mistake; tested. Revert to cash.
