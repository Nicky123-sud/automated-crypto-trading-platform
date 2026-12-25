# [S2-15d] Environment indicator pill in the top bar

| Field | Value |
|---|---|
| ID | S2-15d |
| Phase | 2: Backend and owner dashboard (Sprint 2) |
| State | **SPEC**: filed 15 Dec 2026 in the phase and issue sync (A62). Not READY: Claude Web refines it against the code and marks it READY; the owner's approvals below still apply |
| GitHub | #287 (filed 15 Dec 2026 in the phase and issue sync, #275) |
| Labels | `priority:high`, `type:feature`, `area:frontend` |
| Depends on | S2-16a (`GET /api/v1/environment`), S2-15j |
| Requirements | S2-15 C5 (owner, 10 Dec 2026): the backend is the authoritative source; the AfrikaFX design-system proposal pack of 15 Dec 2026 (project files, `proposals/2026-12-15-afrikafx-design-system/`, sections D.3, G.2 FE-3) |

## Objective
Show LOCAL DRY-RUN, PAPER TRADING, TESTNET or ENVIRONMENT UNVERIFIED from `GET /api/v1/environment` only; LIVE only when the backend confirms it (it cannot today).

## Business justification
Users must never mistake testnet or paper activity for live trading.

## Detailed instructions
1. Read the endpoint through the existing client; refresh at most every 60 s.
2. Any error, timeout or unknown value shows ENVIRONMENT UNVERIFIED.

## Implementation scope
**In:** the steps above, their tests and documentation.
**Out:** anything not listed; any live mode, production credential or host, real-money action, risk-limit change or cloud spend.

## Files or components (hypotheses until refined)
`web/src/features/shell/EnvironmentPill.tsx` (new)

## Dependencies
S2-16a (`GET /api/v1/environment`), S2-15j

## Security considerations
Frontend only: no change to `web/src/proxy.ts`, `web/src/api/client.ts`, session or role logic, or any backend file (a diff check in the PR). No browser storage. No marketing claim, no returns claimed, nothing presented as live that is not confirmed live. The pill can never show a mode the backend did not return.

## Testing requirements
- Vitest unit tests for every new component or helper; the existing Vitest files, the CSP hash test and the no-browser-storage test pass unchanged.
- `pnpm --dir web lint`, `pnpm --dir web exec tsc --noEmit`, `pnpm --dir web test`.
- Every displayed value carries its label (live, testnet, simulated or unavailable, A40); a test feeds an unavailable response and asserts no number is invented.
- Each mode renders its label; error and unknown render UNVERIFIED.

## Acceptance criteria
- [ ] The pill reflects only the backend value.
- [ ] Failure renders UNVERIFIED (tested).

## Definition of done
The general definition of done (`docs/quality/DEFINITION_OF_DONE.md`): every acceptance criterion met with evidence from real runs, CI green, documentation updated, progress register entry written.

## Documentation updates
Design-system doc.

## Deliverables
Environment pill.

## Pull request expectations
Draft PR on its own branch `feat/<issue>-<slug>` using the PR template; before/after screenshots at 375 px and 1440 px in dark and light themes, including halted and unavailable states; empty dependency diff unless the ticket names an approved dependency; waits for the owner's "merge N" (A47).

## Risks and rollback
Revert; UNVERIFIED placeholder returns.

## Owner approvals
Non-critical: owner's "merge N". Filing this issue authorises nothing (A25, A62).
