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

## Batch 10 refinement: Part A, local demo runbook (Claude Web, 10 Dec 2026; filed in step 0)
This refinement changes no risk limit, gate or scope decision.

### Ticket control
| Item | Value |
|---|---|
| State | Part A: READY in batch 10 (Track C2), once step 0 is opened. The other runbooks: SPEC (they need the deployed system) |
| GitHub | #92 ("Refs #92"; #92 closes when every runbook exists with its drill) |
| Branch | `docs/92-local-demo-runbook` |
| Requirements | SDLC document section 9.3; A40 (every value labelled) |
| Prerequisites | None beyond what is on main |

**Business outcome.** The owner can start, show, halt and stop the platform on their own machine from one document, without saying or showing anything that is not true.

**Part A scope.** `docs/operations/LOCAL_DEMO_RUNBOOK.md`: start-up; environment check; walkthrough; halt drill with the owner-only clear; shutdown; "what must never be shown or said" (no returns claimed; every value labelled live, testnet, simulated or unavailable per A40). Only what exists on main; anything unbuilt is "not available yet" with its ticket. Every command copied from existing scripts and verified on the owner's machine where it does not place, amend or cancel an order; each step labelled VERIFIED or NOT VERIFIED. The investor wording from the demo critical path (AfrikaFX assessment, section 6) is included unchanged.

**Out of scope.** Any order-generating step; deployed-system runbooks (the rest of this ticket).

**Files likely affected.** `docs/operations/LOCAL_DEMO_RUNBOOK.md` (new), `docs/operations/README.md` index, `docs/README.md`.

**API and data contracts.** None.

**Security and financial impact.** None on behaviour. No hosts, keys, account ids or IPs (public repository).

**Failure modes.** A step that does not work as written: labelled NOT VERIFIED with the reason, never presented as working.

**Tests.** Each command run once locally where allowed; the governance check.

**Test commands.** The commands in the runbook itself; `python .github/scripts/governance_check.py`.

**Acceptance criteria (Part A).** The runbook exists; each step is labelled VERIFIED or NOT VERIFIED; no secret, host, account id or IP; nothing claims returns; unbuilt features say "not available yet" with their ticket.

**Evidence.** The verification notes per step, in the PR.

**Documentation.** The operations index; the progress register.

**Rollback.** Revert.

**Owner approvals.** The owner's "merge N" (non-critical, docs; not a governance document).

**Definition of done.** The general DoD.
