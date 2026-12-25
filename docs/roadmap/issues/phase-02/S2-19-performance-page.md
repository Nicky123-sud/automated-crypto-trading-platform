# [S2-19] Performance page from served metrics

| Field | Value |
|---|---|
| ID | S2-19 |
| Phase | 2: Backend and owner dashboard (Sprint 2) |
| State | **SPEC**: filed 15 Dec 2026 in the phase and issue sync (A62). Not READY: Claude Web refines it against the code and marks it READY; the owner's approvals below still apply |
| GitHub | #292 (filed 15 Dec 2026 in the phase and issue sync, #275) |
| Labels | `priority:medium`, `type:feature`, `area:frontend` |
| Depends on | S2-15j; S2-15i |
| Requirements | Pack D.1 (Performance, metrics only); A40; FR-30 later through S7-05 |

## Objective
A Performance page showing the served metrics (net P&L, max drawdown, trades, win rate, profit factor, Sharpe, fees) with their basis and scope, labelled simulated or testnet.

## Business justification
Users need to see how the bot has performed, honestly labelled, before any equity curve or report exists.

## Detailed instructions
1. KPI row from `GET /api/v1/metrics`.
2. Equity curve, daily and per-pair views stay PLANNED until a backend read serves them.

## Implementation scope
**In:** the steps above, their tests and documentation.
**Out:** anything not listed; any live mode, production credential or host, real-money action, risk-limit change or cloud spend.

## Files or components (hypotheses until refined)
`web/src/app/performance/` (new), `web/src/features/performance/` (new)

## Dependencies
S2-15j; S2-15i

## Security considerations
Frontend only: no change to `web/src/proxy.ts`, `web/src/api/client.ts`, session or role logic, or any backend file (a diff check in the PR). No browser storage. No marketing claim, no returns claimed, nothing presented as live that is not confirmed live. Simulated metrics are never presented as real results.

## Testing requirements
- Vitest unit tests for every new component or helper; the existing Vitest files, the CSP hash test and the no-browser-storage test pass unchanged.
- `pnpm --dir web lint`, `pnpm --dir web exec tsc --noEmit`, `pnpm --dir web test`.
- Every displayed value carries its label (live, testnet, simulated or unavailable, A40); a test feeds an unavailable response and asserts no number is invented.

## Acceptance criteria
- [ ] Every metric shows its scope (simulated or testnet) and basis.
- [ ] No chart without a served series.

## Definition of done
The general definition of done (`docs/quality/DEFINITION_OF_DONE.md`): every acceptance criterion met with evidence from real runs, CI green, documentation updated, progress register entry written.

## Documentation updates
None beyond the progress register.

## Deliverables
Performance page.

## Pull request expectations
Draft PR on its own branch `feat/<issue>-<slug>` using the PR template; before/after screenshots at 375 px and 1440 px in dark and light themes, including halted and unavailable states; empty dependency diff unless the ticket names an approved dependency; waits for the owner's "merge N" (A47).

## Risks and rollback
Revert.

## Owner approvals
Non-critical: owner's "merge N". Filing this issue authorises nothing (A25, A62).
