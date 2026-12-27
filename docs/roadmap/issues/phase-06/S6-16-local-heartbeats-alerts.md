# [S6-16] Local heartbeats, alerts and searchable logs without cloud services

| Field | Value |
|---|---|
| ID | S6-16 |
| Phase | 6: Paper trading and operational monitoring |
| State | Parts A and B **DONE** (PRs #414 `5767d06` and #415 `ab3d166`); the drill on the owner's computer and the alert page are open. Part A was READY by Claude Web, 26 Dec 2026: the L2 halt for a silent bot of an active practice account, stored alerts with acknowledgement, detection of stopped services. Telegram stays off. The outside channel and the recorded drill on the owner's computer follow in Part B |
| GitHub | #334 (filed 24 Dec 2026 on the owner's completion directive) |
| Labels | `priority:high`, `type:feature`, `area:devops`, `area:backend` |
| Depends on | S4-22 (#327), S2-17 (#290). S6-04 (#86) and S6-11 (#301) later reuse it |
| Requirements | FR-28, ADR-007 (A53) |

## Objective
The owner learns quickly when a service stops, prices go stale, a stop is missing or a halt is raised.

## Business justification
The kill-switch rule is to hold and alert (A53). With no alert, a held position waits unseen.

## Background
No heartbeat, alert or notification code exists at `c2bd319`. S6-04 (#86) and S6-11 (#301) depend on cloud deployment.

## Detailed instructions
1. Each service writes a heartbeat; a missing one for two minutes raises an L2 halt for a trading engine and a critical alert.
2. Store alerts and show them in the dashboard until the owner acknowledges them.
3. Add one outside channel behind an interface. Telegram stays off until the owner creates and stores the bot token.
4. Keep structured logs with rotation and one documented way to search them by request, order or approval id.
5. Alert on disk, memory, failed backups and repeated exchange errors.

## Implementation scope
**In:** the steps above, their tests and documentation.
**Out:** Paid services, the independent watchdog (#88), commands that clear a halt or open a trade. Any live mode, production credential or host, real money, risk-limit change or cloud spend.

## Files or components (hypotheses until refined)
New `alerts` migration and `engine/notify/` (hypotheses), `infra/compose/`

## Dependencies
S4-22 (#327), S2-17 (#290). S6-04 (#86) and S6-11 (#301) later reuse it

## Security considerations
No secret, balance or account identifier in an alert. The alert channel can never change trading state.

## Testing requirements
- Stop each service: detection within the stated time (frozen clock and real).
- Channel down: the alert is kept and retried.
- Redaction.

## Acceptance criteria
- [ ] A stopped trading worker halts the account and alerts within the limits.
- [ ] The first alert arrives within 60 seconds in a recorded drill.
- [ ] An unacknowledged critical alert repeats.

## Definition of done
The general definition of done (`docs/quality/DEFINITION_OF_DONE.md`), with evidence from real runs and a progress register entry.

## Documentation updates
MONITORING_AND_ALERTING.

## Deliverables
Heartbeats, alerts, drill evidence.

## Pull request expectations
One draft PR on its own branch from the template, split if it cannot be reviewed in detail. It waits for the owner's "merge N" (A47).

## Risks and rollback
Alert noise. Turn off the channel; alerts stay stored.

## Owner approvals
Critical: a draft PR with evidence, individual review and the owner's "merge N". It can raise a halt. The Telegram token is the owner's. Filing this issue authorises nothing (A25).
