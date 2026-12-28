# [TD-73] Bring the status documents up to date, and scan the chaos scripts too

| Field | Value |
|---|---|
| ID | TD-73 |
| Phase | 2: Backend and owner dashboard |
| State | Part A (the documents): **READY** (marked by Claude Web on 28 Dec 2026). Part B (the scan of the chaos scripts): **READY** (28 Dec 2026, for the security thread) |
| GitHub | #453 |
| Labels | `priority:low`, `type:documentation`, `area:devops` |
| Depends on | None |
| Requirements | NEW-5 |

## Objective
The documents that say what is built agree with the code, and the security scan reads every folder of ours.

## Business justification
A reviewer (O7) or a new session that reads "not built" for a working control judges the system wrongly.

## Background
VERIFIED on 28 Dec 2026: FINANCIAL_SAFETY_SPEC still says "not built" for the floor, the daily loss check and the permission gate. The traceability matrix says "Planned" for finished requirements such as FR-07 and FR-19. SYSTEM_ARCHITECTURE says "Planned" for the API, the dashboard and the risk service. Bandit does not read `tests/chaos`.

## Detailed instructions
1. **Part A, documents:** correct each status against the code, with the test that proves it.
2. **Part B, scan:** add `tests/chaos` to the Bandit step, and fix what it finds.

## Scope
**In:** The named documents and one line of CI.
**Out:** Any change to a limit, a decision or a requirement. Any live mode, production credential or host, real money, risk-limit change or cloud spend.

## Files or components (hypotheses until refined)
`docs/architecture/`, `docs/roadmap/TRACEABILITY_MATRIX.md`, `.github/workflows/ci.yml`

## Dependencies
None.

## Security considerations
Part B only adds to a security check.

## Testing requirements
- The governance check. For Part B, Bandit green without a new exception.

## Acceptance criteria
- [ ] No document calls a built control unbuilt, or the reverse.
- [ ] Bandit reads `tests/chaos`.

## Definition of done
`docs/quality/DEFINITION_OF_DONE.md`, with evidence from real runs and a progress register entry.

## Documentation updates
The documents themselves.

## Deliverables
The change, its tests and the documents above.

## Pull request requirements
Its own small draft PR from the template, every section filled.

## Risks and rollback
Low. Revert.

## Owner approvals
Part A: the owner's "merge N" (financial safety document). Part B: critical, CI. Filing this issue authorises nothing (A25).
