# [S4-24] Testnet execution mode for Freqtrade, behind the guard

| Field | Value |
|---|---|
| ID | S4-24 |
| Phase | 4: Risk and execution |
| State | **SPEC**, filed 24 Dec 2026 (owner's completion directive). Not READY: Claude Web refines it against the code and marks it READY |
| GitHub | #329 (filed 24 Dec 2026 on the owner's completion directive) |
| Labels | `priority:critical`, `type:feature`, `area:trading`, `area:risk` |
| Depends on | M19 result (#12), S4-11 (#69), S4-21 (#326), S4-22 (#327), S4-23 (#328), S4-04 Part B (#62), TD-37 (#268), S2-16 (#277), S2-14 (#111) |
| Requirements | A46, ADR-001, ADR-010, ADR-014, FR-20 |

## Objective
Freqtrade, and only Freqtrade, can place risk-approved spot orders on Binance Spot Testnet, and no other venue is reachable.

## Business justification
The directive requires approved testnet orders end to end, and no ticket covers how the bot does it.

## Background
VERIFIED at `c2bd319`: the guard refuses any configuration whose `dry_run` is not true, and the strategy base gives every mode other than dry-run and backtest a client that refuses all entries. That is safe. S4-10's platform client may not place orders from a service (ADR-014).

## Detailed instructions
1. Write an ADR first: how a testnet run is told apart from a live one when Freqtrade needs `dry_run: false` for both. CLAUDE.md forbids setting that value today, so the ADR must propose the exact rule change for the owner.
2. Add a separate testnet configuration and guard profile that accept only the testnet hosts, spot, the three pairs and exchange-side stops. The dry-run profile stays unchanged.
3. Deliver the sealed testnet key only to that bot, checked first for no withdrawal, transfer or margin permission.
4. Block production hosts at the network level as well as in configuration.
5. Prepare the first-run case list for the owner; do not run it.

## Implementation scope
**In:** the steps above, their tests and documentation.
**Out:** Live mode, production hosts or keys, any order run in CI, the run itself. Any live mode, production credential or host, real money, risk-limit change or cloud spend.

## Files or components (hypotheses until refined)
New ADR, `engine/guard/validate_config.py`, `engine/config/`, `engine/strategy/base.py`, `infra/compose/`

## Dependencies
M19 result (#12), S4-11 (#69), S4-21 (#326), S4-22 (#327), S4-23 (#328), S4-04 Part B (#62), TD-37 (#268), S2-16 (#277), S2-14 (#111)

## Security considerations
Highest risk in the plan: a mistake here is a live order. Two independent barriers must each stop a production host. The testnet label travels with every record.

## Testing requirements
- Every production Binance host refused by the guard and by the network rule, separately.
- Mutations: remove either barrier and a test fails.
- Mocked exchange: approved entry, refused entry, partial fill, rejection, stop placement, restart mid-order.

## Acceptance criteria
- [ ] The ADR is approved in writing before any code.
- [ ] No configuration can reach a production host.
- [ ] The case list is ready for the owner's separate authorisation.
- [ ] CI places no order.

## Definition of done
The general definition of done (`docs/quality/DEFINITION_OF_DONE.md`), with evidence from real runs and a progress register entry.

## Documentation updates
ADR, THREAT_MODEL, EXCHANGE_INTEGRATION, RUNBOOK.

## Deliverables
ADR, guard profile, tests, case list.

## Pull request expectations
One draft PR on its own branch from the template, split if it cannot be reviewed in detail. It waits for the owner's "merge N" (A47).

## Risks and rollback
A live order by mistake. Remove the profile; only dry-run remains.

## Owner approvals
Owner decision on the ADR and the rule change; Critical: a draft PR with evidence, individual review and the owner's "merge N". Every testnet order run needs separate written approval. Filing this issue authorises nothing (A25).
