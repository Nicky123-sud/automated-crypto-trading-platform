# [S2-15c] Sign-in, sign-out and product naming

| Field | Value |
|---|---|
| ID | S2-15c |
| Phase | 2: Backend and owner dashboard (Sprint 2) |
| State | **SPEC**: filed 15 Dec 2026 in the phase and issue sync (A62). Not READY: Claude Web refines it against the code and marks it READY; the owner's approvals below still apply |
| GitHub | #284 (filed 15 Dec 2026 in the phase and issue sync, #275) |
| Labels | `priority:medium`, `type:feature`, `area:frontend` |
| Depends on | S2-15b (S2-15a for the stacked logo; text wordmark until then) |
| Requirements | the AfrikaFX design-system proposal pack of 15 Dec 2026 (project files, `proposals/2026-12-15-afrikafx-design-system/`, sections B.1, G.2 FE-2) |

## Objective
Apply the AfrikaFX name, product line and tagline to metadata titles ("Page · AfrikaFX") and the sign-in and sign-out screens, with no change to auth behaviour.

## Business justification
The product should carry its name consistently, without touching the security-sensitive login flow.

## Detailed instructions
1. Add `lib/brand.ts` (name, product line, tagline).
2. Metadata titles per page.
3. Login shows the stacked logo once S2-15a lands.

## Implementation scope
**In:** the steps above, their tests and documentation.
**Out:** anything not listed; any live mode, production credential or host, real-money action, risk-limit change or cloud spend.

## Files or components (hypotheses until refined)
`web/src/lib/brand.ts` (new), `web/src/app/login/`, `web/src/app/logout/`, page metadata

## Dependencies
S2-15b (S2-15a for the stacked logo; text wordmark until then)

## Security considerations
Frontend only: no change to `web/src/proxy.ts`, `web/src/api/client.ts`, session or role logic, or any backend file (a diff check in the PR). No browser storage. No marketing claim, no returns claimed, nothing presented as live that is not confirmed live. Auth flows, messages and autocomplete attributes unchanged (tests).

## Testing requirements
- Vitest unit tests for every new component or helper; the existing Vitest files, the CSP hash test and the no-browser-storage test pass unchanged.
- `pnpm --dir web lint`, `pnpm --dir web exec tsc --noEmit`, `pnpm --dir web test`.
- Every displayed value carries its label (live, testnet, simulated or unavailable, A40); a test feeds an unavailable response and asserts no number is invented.
- Existing login and logout tests pass unchanged.

## Acceptance criteria
- [ ] Titles read "Page · AfrikaFX".
- [ ] Auth behaviour and messages unchanged (tests).
- [ ] No claim from pack B.1's forbidden list.

## Definition of done
The general definition of done (`docs/quality/DEFINITION_OF_DONE.md`): every acceptance criterion met with evidence from real runs, CI green, documentation updated, progress register entry written.

## Documentation updates
None beyond the progress register.

## Deliverables
Branded sign-in and titles.

## Pull request expectations
Draft PR on its own branch `feat/<issue>-<slug>` using the PR template; before/after screenshots at 375 px and 1440 px in dark and light themes, including halted and unavailable states; empty dependency diff unless the ticket names an approved dependency; waits for the owner's "merge N" (A47).

## Risks and rollback
Revert.

## Owner approvals
Non-critical: owner's "merge N". Filing this issue authorises nothing (A25, A62).
