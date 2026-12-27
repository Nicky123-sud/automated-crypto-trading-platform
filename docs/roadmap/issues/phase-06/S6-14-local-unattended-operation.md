# [S6-14] Local stack runs unattended: restart rules, resource limits and safe start order

| Field | Value |
|---|---|
| ID | S6-14 |
| Phase | 6: Paper trading and operational monitoring |
| State | Part A **DONE** (PR #412, `2eac9b7`). Part A was READY by Claude Web, 26 Dec 2026: restart rules, limits, log rotation and the recovery proof on the local practice stack. The 72-hour run (criterion 3) needs the owner's computer, so the issue stays open after Part A |
| GitHub | #332 (filed 24 Dec 2026 on the owner's completion directive) |
| Labels | `priority:high`, `type:feature`, `area:devops` |
| Depends on | S1-04 (#5, DONE), S4-22 (#327), S2-17 (#290) |
| Requirements | NFR-01; owner directive, 24 Dec 2026 (section 2J) |

## Objective
The full local stack comes back safely after a crash, a Docker restart or a reboot, with halts kept.

## Business justification
The directive asks for 24/7 local operation. The Phase 6 deployment tickets assume AWS, which is not approved.

## Background
VERIFIED at `c2bd319`: only the optional price relay has a `restart` rule, and no service has a memory or CPU limit. Starting the whole system takes several manual commands.

## Detailed instructions
1. Add restart rules, memory and CPU limits and log rotation to every service.
2. Add one documented command that starts everything, runs migrations and provisions roles without printing a secret.
3. A service whose dependency is missing must wait or refuse, never trade.
4. After any restart, entries stay blocked until reconciliation succeeds. A halt is never cleared by a restart.
5. Note what a laptop cannot give: sleep, power and network loss.

## Implementation scope
**In:** the steps above, their tests and documentation.
**Out:** Cloud deployment (#84), clearing halts automatically. Any live mode, production credential or host, real money, risk-limit change or cloud spend.

## Files or components (hypotheses until refined)
`infra/compose/compose.yaml`, new `infra/scripts/`, `docs/operations/`

## Dependencies
S1-04 (#5, DONE), S4-22 (#327), S2-17 (#290)

## Security considerations
No published port beyond 127.0.0.1. Secrets only in the ignored `.env`.

## Testing requirements
- Kill each service in turn and restart Docker, with a halt set and with none.
- Memory limit reached in one service.

## Acceptance criteria
- [ ] Every service returns healthy without help, and the halt state is unchanged.
- [ ] No entry is approved before a successful reconciliation.
- [ ] A recorded 72-hour local run.

## Definition of done
The general definition of done (`docs/quality/DEFINITION_OF_DONE.md`), with evidence from real runs and a progress register entry.

## Documentation updates
LOCAL_STACK_RUNBOOK.

## Deliverables
Compose changes, start command, evidence.

## Pull request expectations
One draft PR on its own branch from the template, split if it cannot be reviewed in detail. It waits for the owner's "merge N" (A47).

## Risks and rollback
A restart loop hides a fault, so failures are counted and shown. Revert.

## Owner approvals
Critical: a draft PR with evidence, individual review and the owner's "merge N". It changes how protective services run. Filing this issue authorises nothing (A25).
