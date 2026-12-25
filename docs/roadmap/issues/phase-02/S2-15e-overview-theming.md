# [S2-15e] Overview KPI cards and chart theming

| Field | Value |
|---|---|
| ID | S2-15e |
| Phase | 2: Backend and owner dashboard (Sprint 2) |
| State | **SPEC**: filed 15 Dec 2026 in the phase and issue sync (A62). Not READY: Claude Web refines it against the code and marks it READY; the owner's approvals below still apply |
| GitHub | #285 (filed 15 Dec 2026 in the phase and issue sync, #275) |
| Labels | `priority:medium`, `type:feature`, `area:frontend`, `accessibility` |
| Depends on | S2-15j; PR #228 merged |
| Requirements | the AfrikaFX design-system proposal pack of 15 Dec 2026 (project files, `proposals/2026-12-15-afrikafx-design-system/`, sections D.2, G.2 FE-2); D6 (omit KPIs that are not served) |

## Objective
Rebuild the Overview on the design system: only served KPIs, chart colours from tokens, a text summary and a table alternative for the chart.

## Business justification
The Overview is the first screen investors and users see; it must look finished and never show a number without source, unit, kind and time.

## Detailed instructions
1. KPI cards per D.2 for served metrics only.
2. Chart colours from tokens; candles use `-text` shades on light.
3. Text summary and table alternative.

## Implementation scope
**In:** the steps above, their tests and documentation.
**Out:** anything not listed; any live mode, production credential or host, real-money action, risk-limit change or cloud spend.

## Files or components (hypotheses until refined)
`web/src/features/overview/`

## Dependencies
S2-15j; PR #228 merged

## Security considerations
Frontend only: no change to `web/src/proxy.ts`, `web/src/api/client.ts`, session or role logic, or any backend file (a diff check in the PR). No browser storage. No marketing claim, no returns claimed, nothing presented as live that is not confirmed live.

## Testing requirements
- Vitest unit tests for every new component or helper; the existing Vitest files, the CSP hash test and the no-browser-storage test pass unchanged.
- `pnpm --dir web lint`, `pnpm --dir web exec tsc --noEmit`, `pnpm --dir web test`.
- Every displayed value carries its label (live, testnet, simulated or unavailable, A40); a test feeds an unavailable response and asserts no number is invented.
- TD-26 unavailable-data guards pass.
- Chart attribution kept.

## Acceptance criteria
- [ ] No number without source, unit, kind and as-of time.
- [ ] Unserved KPIs omitted (D6).
- [ ] Chart has a table alternative.

## Definition of done
The general definition of done (`docs/quality/DEFINITION_OF_DONE.md`): every acceptance criterion met with evidence from real runs, CI green, documentation updated, progress register entry written.

## Documentation updates
None beyond the progress register.

## Deliverables
Themed Overview.

## Pull request expectations
Draft PR on its own branch `feat/<issue>-<slug>` using the PR template; before/after screenshots at 375 px and 1440 px in dark and light themes, including halted and unavailable states; empty dependency diff unless the ticket names an approved dependency; waits for the owner's "merge N" (A47).

## Risks and rollback
Revert.

## Owner approvals
Non-critical: owner's "merge N". Filing this issue authorises nothing (A25, A62).
