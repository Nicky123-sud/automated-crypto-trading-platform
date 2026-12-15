# [S2-15k] Orders and Research screens on the design system

| Field | Value |
|---|---|
| ID | S2-15k |
| Phase | 2: Backend and owner dashboard (Sprint 2) |
| State | **SPEC**: filed 15 Dec 2026 in the phase and issue sync (A62). Not READY: Claude Web refines it against the code and marks it READY; the owner's approvals below still apply |
| GitHub | #286 (filed 15 Dec 2026 in the phase and issue sync, #275) |
| Labels | `priority:medium`, `type:feature`, `area:frontend` |
| Depends on | S2-15j; S4-16 Part B (#234) |
| Requirements | the AfrikaFX design-system proposal pack of 15 Dec 2026 (project files, `proposals/2026-12-15-afrikafx-design-system/`, sections D.1, G.2 FE-3) |

## Objective
Move Orders and Research & backtests onto the shared DataTable and shell, with SIMULATED, TESTNET or LIVE labels taken only from each row's `source`.

## Business justification
The two live data screens must match the rest of the dashboard and keep their labelling guarantees.

## Detailed instructions
1. Orders and fills tables on DataTable with responsive columns.
2. Backtest list and detail under Strategies as a child item, with the "simulated, never live; not a prediction" notice.
3. S4-16 paging behaviour unchanged.

## Implementation scope
**In:** the steps above, their tests and documentation.
**Out:** anything not listed; any live mode, production credential or host, real-money action, risk-limit change or cloud spend.

## Files or components (hypotheses until refined)
`web/src/features/orders/`, `web/src/features/backtests/`

## Dependencies
S2-15j; S4-16 Part B (#234)

## Security considerations
Frontend only: no change to `web/src/proxy.ts`, `web/src/api/client.ts`, session or role logic, or any backend file (a diff check in the PR). No browser storage. No marketing claim, no returns claimed, nothing presented as live that is not confirmed live. LIVE shown only if a row's source is `live` (none exist today).

## Testing requirements
- Vitest unit tests for every new component or helper; the existing Vitest files, the CSP hash test and the no-browser-storage test pass unchanged.
- `pnpm --dir web lint`, `pnpm --dir web exec tsc --noEmit`, `pnpm --dir web test`.
- Every displayed value carries its label (live, testnet, simulated or unavailable, A40); a test feeds an unavailable response and asserts no number is invented.
- S4-16 paging tests pass unchanged.
- A row with an unknown source renders UNAVAILABLE, never LIVE.

## Acceptance criteria
- [ ] Both screens use the shared components.
- [ ] Labels come from `source` only.
- [ ] Paging unchanged (tests).

## Definition of done
The general definition of done (`docs/quality/DEFINITION_OF_DONE.md`): every acceptance criterion met with evidence from real runs, CI green, documentation updated, progress register entry written.

## Documentation updates
None beyond the progress register.

## Deliverables
Restyled Orders and Research screens.

## Pull request expectations
Draft PR on its own branch `feat/<issue>-<slug>` using the PR template; before/after screenshots at 375 px and 1440 px in dark and light themes, including halted and unavailable states; empty dependency diff unless the ticket names an approved dependency; waits for the owner's "merge N" (A47).

## Risks and rollback
Revert.

## Owner approvals
Non-critical: owner's "merge N". Filing this issue authorises nothing (A25, A62).
