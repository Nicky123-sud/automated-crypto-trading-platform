# [S4-25] One isolated bot, worker and key per account

| Field | Value |
|---|---|
| ID | S4-25 |
| Phase | 4: Risk and execution |
| State | **SPEC**, filed 24 Dec 2026 (owner's completion directive). Not READY: Claude Web refines it against the code and marks it READY |
| GitHub | #330 (filed 24 Dec 2026 on the owner's completion directive) |
| Labels | `priority:medium`, `type:feature`, `area:devops`, `area:trading` |
| Depends on | S4-22 (#327), S4-23 (#328), S4-24 (#329), TD-38 (#318) |
| Requirements | ADR-012, ADR-014, A27 |

## Objective
A second user can trade their own testnet account without sharing a bot, key, database or halt with the first.

## Business justification
The platform is multi-user, but the stack runs one bot for one account.

## Background
VERIFIED at `c2bd319`: compose defines one `freqtrade` service with one `TRADEPLAT_ACCOUNT_ID`. TD-33 gives the risk service per-account keys; TD-38 covers wiring them.

## Detailed instructions
1. Define how a bot, a worker and their secrets are created, updated and removed for an account.
2. Give each its own database file, network identity, risk key and exchange key.
3. Disabling an account stops its bot after open entries are cancelled; protective stops stay.
4. Measure memory per account and state the limit of one machine.

## Implementation scope
**In:** the steps above, their tests and documentation.
**Out:** Pooled funds or orders, public sign-up, other users' real money (O22). Any live mode, production credential or host, real money, risk-limit change or cloud spend.

## Files or components (hypotheses until refined)
`infra/compose/`, new provisioning script, `docs/architecture/SYSTEM_ARCHITECTURE.md`

## Dependencies
S4-22 (#327), S4-23 (#328), S4-24 (#329), TD-38 (#318)

## Security considerations
Cross-account tests for every secret, log and record. A bot can never name another account.

## Testing requirements
- Two throwaway accounts at once: halt, key and order of one never affect the other.
- Disable one while it has an open entry (mocked exchange).

## Acceptance criteria
- [ ] Two accounts run in isolation in a local stack.
- [ ] Removing one leaves the other running.

## Definition of done
The general definition of done (`docs/quality/DEFINITION_OF_DONE.md`), with evidence from real runs and a progress register entry.

## Documentation updates
SYSTEM_ARCHITECTURE, SECRETS_MANAGEMENT.

## Deliverables
Provisioning, tests, resource figures.

## Pull request expectations
One draft PR on its own branch from the template, split if it cannot be reviewed in detail. It waits for the owner's "merge N" (A47).

## Risks and rollback
Resource use. Remove the second account's services.

## Owner approvals
Critical: a draft PR with evidence, individual review and the owner's "merge N". Not needed for the owner's own first testnet account. Filing this issue authorises nothing (A25).
