# [S6-13] Phase 6 completion report with the watchdog and restore drill assessment

| Field | Value |
|---|---|
| ID | S6-13 |
| Phase | 6: Paper trading and operational monitoring (Sprint 6) |
| State | **SPEC**: filed 15 Dec 2026 in the phase and issue sync (A62). Not READY: Claude Web refines it against the code and marks it READY; the owner's approvals below still apply |
| GitHub | #303 (filed 15 Dec 2026 in the phase and issue sync, #275) |
| Labels | `priority:high`, `type:documentation`, `type:governance`, `area:infrastructure` |
| Depends on | S6-01 to S6-12; S6-03 restore drill; S6-08 watchdog drills |
| Requirements | Phase 6 exit gate (watchdog and restore drills) |

## Objective
Close Phase 6 with a formal report: deployment evidence, restore and watchdog drill results, alert latency, paper-run start and open findings, with a verdict.

## Business justification
Phase 7 validation and G3 depend on a deployed, drilled dry-run system.

## Detailed instructions
1. Evidence per ticket; drill logs; measured alert latency.
2. Verdict and open items.

## Implementation scope
**In:** the steps above, their tests and documentation.
**Out:** anything not listed; any live mode, production credential or host, real-money action, risk-limit change or cloud spend.

## Files or components (hypotheses until refined)
`docs/reports/PHASE_6_COMPLETION_REPORT.md` (new)

## Dependencies
S6-01 to S6-12; S6-03 restore drill; S6-08 watchdog drills

## Security considerations
No account ids, IPs, hostnames or keys (public repository).

## Testing requirements
- Governance check.

## Acceptance criteria
- [ ] Both drill types passed with logs, or the verdict says why not.
- [ ] Verdict with reasons.

## Definition of done
The general definition of done (`docs/quality/DEFINITION_OF_DONE.md`): every acceptance criterion met with evidence from real runs, CI green, documentation updated, progress register entry written.

## Documentation updates
Progress register.

## Deliverables
The report.

## Pull request expectations
Draft PR on its own branch `<type>/<issue>-<slug>` using `.github/pull_request_template.md`, every section filled, "Known limitations" honest; waits for the owner's "merge N" (A47).

## Risks and rollback
Revert.

## Owner approvals
The owner signs; the owner's "merge N". Filing this issue authorises nothing (A25, A62).
