# [S8-06] Go-live cutover, first-day checks and rollback to dry-run (runbook and testnet rehearsal)

| Field | Value |
|---|---|
| ID | S8-06 |
| Phase | 8: Small-live readiness (Sprint 8, separate owner decision for any live step) |
| State | **BLOCKED**: filed 15 Dec 2026 in the phase and issue sync (A62). Not READY: Claude Web refines it against the code and marks it READY; the owner's approvals below still apply |
| GitHub | #305 (filed 15 Dec 2026 in the phase and issue sync, #275) |
| Labels | `priority:critical`, `type:documentation`, `type:security`, `area:trading`, `needs:owner-decision`, `status:blocked` |
| Depends on | G3 signed (S7-08); S8-02 (#102); S8-03 (#103); S6-10 (#92) |
| Requirements | A7, G3; CLAUDE.md: never enable live mode without the owner's explicit written approval |

## Objective
A step-by-step runbook the owner executes to move one account from dry-run to small live and back: pre-checks, the owner's approval record, first-hour and first-day checks, abort criteria and an immediate rollback to dry-run with positions held behind stops (A53). Rehearsed end to end on testnet first.

## Business justification
The cutover is the riskiest single step in the project; it must be written, rehearsed and reversible before it is ever used.

## Detailed instructions
1. Write `docs/operations/GO_LIVE_RUNBOOK.md` (no secrets, hosts or account ids).
2. Rehearse the full sequence on testnet with the owner (an owner-authorised testnet run, A46).
3. Record the rehearsal log and fix gaps.

## Implementation scope
**In:** the steps above, their tests and documentation.
**Out:** anything not listed; any live mode, production credential or host, real-money action, risk-limit change or cloud spend.

## Files or components (hypotheses until refined)
`docs/operations/GO_LIVE_RUNBOOK.md` (new), rehearsal log under `docs/evidence/`

## Dependencies
G3 signed (S7-08); S8-02 (#102); S8-03 (#103); S6-10 (#92)

## Security considerations
Claude never performs the live step, never sees production credentials, and never sets `dry_run: false`. The runbook only describes the owner's own actions.

## Testing requirements
- The testnet rehearsal itself, logged.

## Acceptance criteria
- [ ] Runbook exists with abort criteria and rollback.
- [ ] Testnet rehearsal completed by the owner and logged.
- [ ] Nothing in the repository enables live mode.

## Definition of done
The general definition of done (`docs/quality/DEFINITION_OF_DONE.md`): every acceptance criterion met with evidence from real runs, CI green, documentation updated, progress register entry written.

## Documentation updates
Operations index.

## Deliverables
Runbook and rehearsal log.

## Pull request expectations
Draft PR on its own branch `<type>/<issue>-<slug>` using `.github/pull_request_template.md`, every section filled, "Known limitations" honest; waits for the owner's "merge N" (A47).

## Risks and rollback
Revert.

## Owner approvals
Owner authorises the testnet rehearsal; going live is a separate written owner decision after G3. Filing this issue authorises nothing (A25, A62).
