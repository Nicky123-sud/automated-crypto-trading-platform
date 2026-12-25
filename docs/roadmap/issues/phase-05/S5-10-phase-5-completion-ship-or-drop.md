# [S5-10] Phase 5 completion report: ship-or-drop decision for the ML filter

| Field | Value |
|---|---|
| ID | S5-10 |
| Phase | 5: Machine learning (Sprint 5) |
| State | **SPEC**: filed 15 Dec 2026 in the phase and issue sync (A62). Not READY: Claude Web refines it against the code and marks it READY; the owner's approvals below still apply |
| GitHub | #300 (filed 15 Dec 2026 in the phase and issue sync, #275) |
| Labels | `priority:high`, `type:documentation`, `type:governance`, `area:ml` |
| Depends on | S5-04 (#77) evaluation; S5-06 (#79) |
| Requirements | Phase 5 exit: the filter ships only if it beats the unfiltered strategy out of sample, otherwise it is dropped |

## Objective
Record, for the owner, whether the ML filter and regime detector beat the unfiltered strategy out of sample, and the resulting ship or drop recommendation.

## Business justification
Phase 5 is optional by design; the decision must be explicit and evidence-based so Phase 6 knows what it deploys.

## Detailed instructions
1. Summarise the walk-forward comparison (verdicts and statistics only; no model files or parameters).
2. Recommendation; owner decision line.

## Implementation scope
**In:** the steps above, their tests and documentation.
**Out:** anything not listed; any live mode, production credential or host, real-money action, risk-limit change or cloud spend.

## Files or components (hypotheses until refined)
`docs/reports/PHASE_5_COMPLETION_REPORT.md` (new)

## Dependencies
S5-04 (#77) evaluation; S5-06 (#79)

## Security considerations
No trained models, features with real balances or tuned parameters in the repository (A32).

## Testing requirements
- Governance check.

## Acceptance criteria
- [ ] A ship or drop recommendation with out-of-sample evidence.
- [ ] If dropped, S5-07 integration stays disabled and is documented as such.

## Definition of done
The general definition of done (`docs/quality/DEFINITION_OF_DONE.md`): every acceptance criterion met with evidence from real runs, CI green, documentation updated, progress register entry written.

## Documentation updates
Progress register; roadmap.

## Deliverables
The report.

## Pull request expectations
Draft PR on its own branch `<type>/<issue>-<slug>` using `.github/pull_request_template.md`, every section filled, "Known limitations" honest; waits for the owner's "merge N" (A47).

## Risks and rollback
Revert.

## Owner approvals
Owner decides ship or drop; the owner's "merge N". Filing this issue authorises nothing (A25, A62).
