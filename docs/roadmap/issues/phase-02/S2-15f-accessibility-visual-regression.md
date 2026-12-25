# [S2-15f] Accessibility checks and visual-regression screenshots

| Field | Value |
|---|---|
| ID | S2-15f |
| Phase | 2: Backend and owner dashboard (Sprint 2) |
| State | **SPEC**: filed 15 Dec 2026 in the phase and issue sync (A62). Not READY: Claude Web refines it against the code and marks it READY; the owner's approvals below still apply |
| GitHub | #288 (filed 15 Dec 2026 in the phase and issue sync, #275) |
| Labels | `priority:high`, `type:testing`, `area:frontend`, `accessibility` |
| Depends on | S2-11 (#45, PR #181: Playwright in CI), S2-15e, S2-15k |
| Requirements | the AfrikaFX design-system proposal pack of 15 Dec 2026 (project files, `proposals/2026-12-15-afrikafx-design-system/`, sections F, H); D7 (axe yes) |

## Objective
Add the screenshot matrix and accessibility checks of pack section H so every later frontend PR is checked automatically.

## Business justification
Visual and accessibility regressions are invisible to unit tests; an investor-facing product needs both checked on every change.

## Detailed instructions
1. Fixtures under `web/e2e/fixtures/` with `source: "simulated"`; a test proves no application module imports them.
2. Screenshot matrix: login, Overview, Orders, Backtests list and detail × dark/light × 375, 768, 1024, 1440 px × ready, unavailable, stale, halted; baselines from the CI Linux container; max diff 0.1%.
3. axe checks, keyboard walk and 320 px reflow.
4. Manual checklist per batch (NVDA + Firefox, VoiceOver + iOS Safari, 200%/400% zoom, high contrast).

## Implementation scope
**In:** the steps above, their tests and documentation.
**Out:** anything not listed; any live mode, production credential or host, real-money action, risk-limit change or cloud spend.

## Files or components (hypotheses until refined)
`web/e2e/` (new specs and fixtures), Playwright config

## Dependencies
S2-11 (#45, PR #181: Playwright in CI), S2-15e, S2-15k

## Security considerations
Frontend only: no change to `web/src/proxy.ts`, `web/src/api/client.ts`, session or role logic, or any backend file (a diff check in the PR). No browser storage. No marketing claim, no returns claimed, nothing presented as live that is not confirmed live. axe is a dev dependency: tooling-inventory entry and owner approval (D7 approves its use).

## Testing requirements
- The matrix above runs in CI.
- Baseline updates are separate commits listed in the PR.

## Acceptance criteria
- [ ] The matrix and axe checks run in CI and pass.
- [ ] No fixture reachable from application code (test).
- [ ] Manual checklist recorded in the PR.

## Definition of done
The general definition of done (`docs/quality/DEFINITION_OF_DONE.md`): every acceptance criterion met with evidence from real runs, CI green, documentation updated, progress register entry written.

## Documentation updates
`docs/development/TESTING_STRATEGY.md` frontend section.

## Deliverables
E2E specs, fixtures, baselines.

## Pull request expectations
Draft PR on its own branch `feat/<issue>-<slug>` using the PR template; before/after screenshots at 375 px and 1440 px in dark and light themes, including halted and unavailable states; empty dependency diff unless the ticket names an approved dependency; waits for the owner's "merge N" (A47).

## Risks and rollback
Revert; tests only.

## Owner approvals
New dev dependency (axe): critical under the dependency rule; owner's individual "merge N". Filing this issue authorises nothing (A25, A62).
