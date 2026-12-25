# [S2-15j] App shell: sidebar, top bar and global halt banner

| Field | Value |
|---|---|
| ID | S2-15j |
| Phase | 2: Backend and owner dashboard (Sprint 2) |
| State | **SPEC**: filed 15 Dec 2026 in the phase and issue sync (A62). Not READY: Claude Web refines it against the code and marks it READY; the owner's approvals below still apply |
| GitHub | #283 (filed 15 Dec 2026 in the phase and issue sync, #275) |
| Labels | `priority:high`, `type:feature`, `area:frontend`, `accessibility` |
| Depends on | S2-15i |
| Requirements | the AfrikaFX design-system proposal pack of 15 Dec 2026 (project files, `proposals/2026-12-15-afrikafx-design-system/`, sections D.1, D.3, G.2 FE-2); owner's 13-item sidebar |

## Objective
One shell for every signed-in page: sidebar with the owner's 13 items (3 live, 10 PLANNED), top bar with environment and bot state (UNVERIFIED until served), freshness and account menu, and a halt banner on every page from `GET /api/v1/halt`.

## Business justification
A halt must be visible wherever the user is, and the user must never be unsure which environment they are looking at.

## Detailed instructions
1. Shell layout for `/`, `/orders`, `/backtests`.
2. Sidebar expanded, collapsed and drawer modes; `<nav aria-label="Main">`, `aria-current`.
3. Top bar shows ENVIRONMENT UNVERIFIED and bot UNVERIFIED until S2-15d and S2-17 serve them.
4. Global halt banner from `GET /api/v1/halt`.

## Implementation scope
**In:** the steps above, their tests and documentation.
**Out:** anything not listed; any live mode, production credential or host, real-money action, risk-limit change or cloud spend.

## Files or components (hypotheses until refined)
`web/src/features/shell/`, `web/src/app/layout.tsx`, route layouts

## Dependencies
S2-15i

## Security considerations
Frontend only: no change to `web/src/proxy.ts`, `web/src/api/client.ts`, session or role logic, or any backend file (a diff check in the PR). No browser storage. No marketing claim, no returns claimed, nothing presented as live that is not confirmed live. Role filtering of Orders unchanged; each page's session, 403 and 404 handling preserved (tests).

## Testing requirements
- Vitest unit tests for every new component or helper; the existing Vitest files, the CSP hash test and the no-browser-storage test pass unchanged.
- `pnpm --dir web lint`, `pnpm --dir web exec tsc --noEmit`, `pnpm --dir web test`.
- Every displayed value carries its label (live, testnet, simulated or unavailable, A40); a test feeds an unavailable response and asserts no number is invented.
- Halt banner shows on every signed-in page when halted.
- No horizontal overflow at 320 px.
- Drawer traps and returns focus.

## Acceptance criteria
- [ ] One shell on all signed-in pages with 13 sidebar items, 10 PLANNED.
- [ ] Halt banner on every page when halted.
- [ ] Diff check: no session, client, proxy or backend change.

## Definition of done
The general definition of done (`docs/quality/DEFINITION_OF_DONE.md`): every acceptance criterion met with evidence from real runs, CI green, documentation updated, progress register entry written.

## Documentation updates
Design-system doc (shell section).

## Deliverables
Shell, sidebar, top bar, halt banner.

## Pull request expectations
Draft PR on its own branch `feat/<issue>-<slug>` using the PR template; before/after screenshots at 375 px and 1440 px in dark and light themes, including halted and unavailable states; empty dependency diff unless the ticket names an approved dependency; waits for the owner's "merge N" (A47).

## Risks and rollback
Revert to the current layout.

## Owner approvals
Non-critical only if no session, auth or role logic changes; owner's "merge N". Filing this issue authorises nothing (A25, A62).
