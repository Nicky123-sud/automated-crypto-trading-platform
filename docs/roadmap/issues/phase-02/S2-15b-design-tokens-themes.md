# [S2-15b] Design tokens, dark and light themes, typography scale

| Field | Value |
|---|---|
| ID | S2-15b |
| Phase | 2: Backend and owner dashboard (Sprint 2) |
| State | **SPEC**: filed 15 Dec 2026 in the phase and issue sync (A62). Not READY: Claude Web refines it against the code and marks it READY; the owner's approvals below still apply |
| GitHub | #279 (filed 15 Dec 2026 in the phase and issue sync, #275) |
| Labels | `priority:high`, `type:feature`, `area:frontend` |
| Depends on | S2-15h; PR #228 (TD-23 to TD-26, same Overview files) merged |
| Requirements | the AfrikaFX design-system proposal pack of 15 Dec 2026 (project files, `proposals/2026-12-15-afrikafx-design-system/`, sections C, G.2 FE-1); D4 (dark default, OS light, no saved toggle) |

## Objective
Replace hard-coded colours with one token file so every screen uses the approved palette, dark by default and light through `prefers-color-scheme`.

## Business justification
One source of colour and type makes contrast testable and stops screens drifting from the brand.

## Detailed instructions
1. Add `web/src/app/tokens.css` with the C tokens; `globals.css` uses tokens only.
2. Dark default; light via `prefers-color-scheme`; system font fallback until S2-15b-2.
3. `tabular-nums` on numeric classes; a reduced-motion rule.

## Implementation scope
**In:** the steps above, their tests and documentation.
**Out:** anything not listed; any live mode, production credential or host, real-money action, risk-limit change or cloud spend.

## Files or components (hypotheses until refined)
`web/src/app/tokens.css` (new), `web/src/app/globals.css`, component CSS modules

## Dependencies
S2-15h; PR #228 (TD-23 to TD-26, same Overview files) merged

## Security considerations
Frontend only: no change to `web/src/proxy.ts`, `web/src/api/client.ts`, session or role logic, or any backend file (a diff check in the PR). No browser storage. No marketing claim, no returns claimed, nothing presented as live that is not confirmed live.

## Testing requirements
- Vitest unit tests for every new component or helper; the existing Vitest files, the CSP hash test and the no-browser-storage test pass unchanged.
- `pnpm --dir web lint`, `pnpm --dir web exec tsc --noEmit`, `pnpm --dir web test`.
- Every displayed value carries its label (live, testnet, simulated or unavailable, A40); a test feeds an unavailable response and asserts no number is invented.
- A test fails on any hex colour outside `tokens.css`.
- A contrast test asserts all 108 pairs of pack C.9 and lists the five known failures as decorative-only.

## Acceptance criteria
- [ ] No hex colour outside `tokens.css` (tested).
- [ ] 108 contrast pairs asserted; the five failures used only decoratively.
- [ ] Existing tests pass unchanged; no new dependency; `proxy.ts` untouched.

## Definition of done
The general definition of done (`docs/quality/DEFINITION_OF_DONE.md`): every acceptance criterion met with evidence from real runs, CI green, documentation updated, progress register entry written.

## Documentation updates
`docs/brand/DESIGN_SYSTEM.md` if a token name changes.

## Deliverables
Token file, themed global styles, tests.

## Pull request expectations
Draft PR on its own branch `feat/<issue>-<slug>` using the PR template; before/after screenshots at 375 px and 1440 px in dark and light themes, including halted and unavailable states; empty dependency diff unless the ticket names an approved dependency; waits for the owner's "merge N" (A47).

## Risks and rollback
Revert; styling only.

## Owner approvals
Non-critical: owner's "merge N" (A47). Filing this issue authorises nothing (A25, A62).
