# [S2-15i] Shared dashboard components with all data states

| Field | Value |
|---|---|
| ID | S2-15i |
| Phase | 2: Backend and owner dashboard (Sprint 2) |
| State | **SPEC**: filed 15 Dec 2026 in the phase and issue sync (A62). Not READY: Claude Web refines it against the code and marks it READY; the owner's approvals below still apply |
| GitHub | #282 (filed 15 Dec 2026 in the phase and issue sync, #275) |
| Labels | `priority:high`, `type:feature`, `area:frontend`, `accessibility` |
| Depends on | S2-15b |
| Requirements | the AfrikaFX design-system proposal pack of 15 Dec 2026 (project files, `proposals/2026-12-15-afrikafx-design-system/`, sections D.4, E, F) |

## Objective
Build the shared component set (buttons, status badge, KPI card, data table, nav item, dialog, tabs, tooltip, empty and error states) once, with every data state.

## Business justification
Screens built from one tested component set behave the same in loading, unavailable, stale, halted and error states, which is where trust is won or lost.

## Detailed instructions
1. Create components in `web/src/components/` per pack D.4.
2. Each data component handles eight states: loading, ready, empty, unavailable, stale, halted, error, forbidden.
3. `StatusBadge` accepts only the C.8 labels and renders UNVERIFIED for anything else; `NavItem` has live, active and PLANNED (not a link) states.
4. Money through `lib/money.ts` (decimal strings, never floats).

## Implementation scope
**In:** the steps above, their tests and documentation.
**Out:** anything not listed; any live mode, production credential or host, real-money action, risk-limit change or cloud spend.

## Files or components (hypotheses until refined)
`web/src/components/` (new), `web/src/lib/money.ts`

## Dependencies
S2-15b

## Security considerations
Frontend only: no change to `web/src/proxy.ts`, `web/src/api/client.ts`, session or role logic, or any backend file (a diff check in the PR). No browser storage. No marketing claim, no returns claimed, nothing presented as live that is not confirmed live.

## Testing requirements
- Vitest unit tests for every new component or helper; the existing Vitest files, the CSP hash test and the no-browser-storage test pass unchanged.
- `pnpm --dir web lint`, `pnpm --dir web exec tsc --noEmit`, `pnpm --dir web test`.
- Every displayed value carries its label (live, testnet, simulated or unavailable, A40); a test feeds an unavailable response and asserts no number is invented.
- Eight-state tests per data component.
- Keyboard tests for dialog, tabs and tooltip.
- `StatusBadge` with an unknown label renders UNVERIFIED.

## Acceptance criteria
- [ ] Every data component has eight-state tests.
- [ ] PLANNED nav items are not links and are announced as planned.
- [ ] No float in money formatting (test).

## Definition of done
The general definition of done (`docs/quality/DEFINITION_OF_DONE.md`): every acceptance criterion met with evidence from real runs, CI green, documentation updated, progress register entry written.

## Documentation updates
`docs/brand/DESIGN_SYSTEM.md` component list.

## Deliverables
Component library and tests.

## Pull request expectations
Draft PR on its own branch `feat/<issue>-<slug>` using the PR template; before/after screenshots at 375 px and 1440 px in dark and light themes, including halted and unavailable states; empty dependency diff unless the ticket names an approved dependency; waits for the owner's "merge N" (A47).

## Risks and rollback
Revert; no screen uses it yet.

## Owner approvals
Non-critical: owner's "merge N". Filing this issue authorises nothing (A25, A62).
