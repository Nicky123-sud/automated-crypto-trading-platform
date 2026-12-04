# [S6-10] Operational runbooks

| Field | Value |
|---|---|
| ID | S6-10 |
| Phase | 6: Paper trading and operational monitoring |
| State | NOT AUTHORISED, SPEC: its phase needs the owner's written approval, and Claude Web refines it to the full ticket standard before it can be READY (docs/EXECUTION_PROTOCOL.md, sections 2 and 6) |
| GitHub | #92 (published 3 Dec 2026 on the owner's instruction, A25; label `status:not-authorised`) |
| Labels | `priority:high`, `type:documentation`, `area:infrastructure` |
| Depends on | S6-02..S6-08 |
| Requirements | SDLC document section 9.3; Phase 0 report section B (runbooks missing) |

## Objective
Write step-by-step runbooks for the deployed system, each tested once in a drill:
- kill switch fired;
- key compromise;
- exchange outage;
- restore;
- watchdog alert;
- deployment and rollback;
- routine maintenance.

## Business justification
In an incident the owner acts alone (A10). The runbook is the plan.

## Technical requirements
Files in `docs/operations/`:
- `DEPLOYMENT_GUIDE.md`
- `BACKUP_AND_RECOVERY.md`
- `MONITORING_AND_ALERTING.md`
- `WATCHDOG_RUNBOOK.md`
- `KILL_SWITCH_RUNBOOK.md`
- `EXCHANGE_OUTAGE_RUNBOOK.md`

Key compromise goes in `docs/security/INCIDENT_RESPONSE.md`.

Each runbook has: trigger, first 5 minutes, decision points, exact commands (no secrets), how to verify, how to clear (Owner), and the post-incident report template. Every runbook is exercised once (drill log linked).

## Implementation scope
**In:** runbooks and drill links.
**Out:** none.

## Files or components
`docs/operations/*.md`, `docs/security/INCIDENT_RESPONSE.md`.

## Dependencies
The deployed system.

## Security considerations
No secrets, account IDs, IPs or hostnames (public repo). Use placeholders.

## Testing requirements
One drill per runbook.

## Acceptance criteria
Every runbook exists and has a linked drill.

## Definition of done
Global definition of done.

## Documentation updates
`docs/operations/README.md` index updated from "planned" to "written".

## Pull request expectations
Branch `docs/<issue>-runbooks`.

## Risks and rollback
None.
