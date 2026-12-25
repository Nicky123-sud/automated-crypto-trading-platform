# [S2-18] Markets page (BTC, ETH and BNB prices and charts)

| Field | Value |
|---|---|
| ID | S2-18 |
| Phase | 2: Backend and owner dashboard (Sprint 2) |
| State | **SPEC**: filed 15 Dec 2026 in the phase and issue sync (A62). Not READY: Claude Web refines it against the code and marks it READY; the owner's approvals below still apply |
| GitHub | #291 (filed 15 Dec 2026 in the phase and issue sync, #275) |
| Labels | `priority:medium`, `type:feature`, `area:frontend` |
| Depends on | S2-15j |
| Requirements | Pack D.1 (Markets, no backend change); A30 pairs; A40 |

## Objective
A Markets page with the approved pairs, last, bid and ask, exchange time, freshness and a chart per timeframe, from the existing price and candle reads.

## Business justification
It is the cheapest planned screen (no backend work) and shows the live public data the platform already serves.

## Detailed instructions
1. Pair table and chart from `GET /api/v1/prices` and `GET /api/v1/candles`.
2. 24 h change and volume shown as UNAVAILABLE until served (not computed in the browser from partial data).

## Implementation scope
**In:** the steps above, their tests and documentation.
**Out:** anything not listed; any live mode, production credential or host, real-money action, risk-limit change or cloud spend.

## Files or components (hypotheses until refined)
`web/src/app/markets/` (new), `web/src/features/markets/` (new)

## Dependencies
S2-15j

## Security considerations
Frontend only: no change to `web/src/proxy.ts`, `web/src/api/client.ts`, session or role logic, or any backend file (a diff check in the PR). No browser storage. No marketing claim, no returns claimed, nothing presented as live that is not confirmed live.

## Testing requirements
- Vitest unit tests for every new component or helper; the existing Vitest files, the CSP hash test and the no-browser-storage test pass unchanged.
- `pnpm --dir web lint`, `pnpm --dir web exec tsc --noEmit`, `pnpm --dir web test`.
- Every displayed value carries its label (live, testnet, simulated or unavailable, A40); a test feeds an unavailable response and asserts no number is invented.
- Stale prices (> 30 s) show the stale state.

## Acceptance criteria
- [ ] Only BTC/USDT, ETH/USDT and BNB/USDT.
- [ ] Every value labelled with source and time; stale and unavailable shown.

## Definition of done
The general definition of done (`docs/quality/DEFINITION_OF_DONE.md`): every acceptance criterion met with evidence from real runs, CI green, documentation updated, progress register entry written.

## Documentation updates
None beyond the progress register.

## Deliverables
Markets page; sidebar item becomes live.

## Pull request expectations
Draft PR on its own branch `feat/<issue>-<slug>` using the PR template; before/after screenshots at 375 px and 1440 px in dark and light themes, including halted and unavailable states; empty dependency diff unless the ticket names an approved dependency; waits for the owner's "merge N" (A47).

## Risks and rollback
Revert; the item returns to PLANNED.

## Owner approvals
Non-critical: owner's "merge N". Filing this issue authorises nothing (A25, A62).
