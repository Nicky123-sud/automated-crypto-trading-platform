# [S4-18] Positions page from the reconciled positions read

| Field | Value |
|---|---|
| ID | S4-18 |
| Phase | 4: Risk and execution (Sprint 4) |
| State | **IN REVIEW** (27 Dec 2026, in the pull request of #297). READY after #297 Part A (Claude Web, 26 Dec 2026). Any missing positions read is added in the backend first; a value without a trusted source reads unavailable. Owner's "merge N" |
| GitHub | #298 (filed 15 Dec 2026 in the phase and issue sync, #275) |
| Labels | `priority:medium`, `type:feature`, `area:frontend` |
| Depends on | S4-12 Part C (#70, positions read model); S4-17 for stop status; S2-15j |
| Requirements | Pack D.1 (Positions); ADR-011 (exchange is the source of truth); A40 |

## Objective
A Positions page: pair, size, average entry, current price, unrealised P&L and %, status and stop status, from the reconciled positions read only.

## Business justification
Open positions and their protection are what a user most needs to see while the bot trades.

## Detailed instructions
1. Table on the shared DataTable from the S4-12 Part C read.
2. Unrealised P&L from the backend; the browser never computes P&L.

## Implementation scope
**In:** the steps above, their tests and documentation.
**Out:** anything not listed; any live mode, production credential or host, real-money action, risk-limit change or cloud spend.

## Files or components (hypotheses until refined)
`web/src/app/positions/` (new), `web/src/features/positions/` (new)

## Dependencies
S4-12 Part C (#70, positions read model); S4-17 for stop status; S2-15j

## Security considerations
Frontend only: no change to `web/src/proxy.ts`, `web/src/api/client.ts`, session or role logic, or any backend file (a diff check in the PR). No browser storage. No marketing claim, no returns claimed, nothing presented as live that is not confirmed live.

## Testing requirements
- Vitest unit tests for every new component or helper; the existing Vitest files, the CSP hash test and the no-browser-storage test pass unchanged.
- `pnpm --dir web lint`, `pnpm --dir web exec tsc --noEmit`, `pnpm --dir web test`.
- Every displayed value carries its label (live, testnet, simulated or unavailable, A40); a test feeds an unavailable response and asserts no number is invented.

## Acceptance criteria
- [ ] Values only from the backend, labelled testnet or simulated.
- [ ] Unprotected positions highlighted.

## Definition of done
The general definition of done (`docs/quality/DEFINITION_OF_DONE.md`): every acceptance criterion met with evidence from real runs, CI green, documentation updated, progress register entry written.

## Documentation updates
None beyond the progress register.

## Deliverables
Positions page.

## Pull request expectations
Draft PR on its own branch `feat/<issue>-<slug>` using the PR template; before/after screenshots at 375 px and 1440 px in dark and light themes, including halted and unavailable states; empty dependency diff unless the ticket names an approved dependency; waits for the owner's "merge N" (A47).

## Risks and rollback
Revert.

## Owner approvals
Non-critical: owner's "merge N". Filing this issue authorises nothing (A25, A62).
