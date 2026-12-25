# [S2-20] Strategies page: configuration versions and state (read-only)

| Field | Value |
|---|---|
| ID | S2-20 |
| Phase | 2: Backend and owner dashboard (Sprint 2) |
| State | **SPEC**: filed 15 Dec 2026 in the phase and issue sync (A62). Not READY: Claude Web refines it against the code and marks it READY; the owner's approvals below still apply |
| GitHub | #293 (filed 15 Dec 2026 in the phase and issue sync, #275) |
| Labels | `priority:medium`, `type:feature`, `area:frontend` |
| Depends on | S2-15j; S3-09 (strategy configs, DONE on main); S4-06 (#64) for "not trading because" |
| Requirements | Pack D.1 (Strategies); A40 (Research, Backtesting, Simulation, Dry-run, Testnet labels kept apart) |

## Objective
Show each strategy's configuration versions, state, pairs, approval and effective times, and (once S4-06 serves it) why it is not trading.

## Business justification
Owners must see exactly which configuration is in force and why the bot is or is not trading.

## Detailed instructions
1. List and detail from the existing strategy-config reads.
2. Approve and cancel stay owner actions behind their existing step-up; this ticket adds no new write.
3. Research & backtests becomes a child item.

## Implementation scope
**In:** the steps above, their tests and documentation.
**Out:** anything not listed; any live mode, production credential or host, real-money action, risk-limit change or cloud spend.

## Files or components (hypotheses until refined)
`web/src/app/strategies/` (new), `web/src/features/strategies/` (new)

## Dependencies
S2-15j; S3-09 (strategy configs, DONE on main); S4-06 (#64) for "not trading because"

## Security considerations
Frontend only: no change to `web/src/proxy.ts`, `web/src/api/client.ts`, session or role logic, or any backend file (a diff check in the PR). No browser storage. No marketing claim, no returns claimed, nothing presented as live that is not confirmed live. Strategy parameters shown only to roles the API already allows; nothing tuned is committed (A32).

## Testing requirements
- Vitest unit tests for every new component or helper; the existing Vitest files, the CSP hash test and the no-browser-storage test pass unchanged.
- `pnpm --dir web lint`, `pnpm --dir web exec tsc --noEmit`, `pnpm --dir web test`.
- Every displayed value carries its label (live, testnet, simulated or unavailable, A40); a test feeds an unavailable response and asserts no number is invented.
- Role tests: a viewer sees what the API returns and no action buttons it cannot use.

## Acceptance criteria
- [ ] Versions, state and times shown from the API only.
- [ ] No new write path.

## Definition of done
The general definition of done (`docs/quality/DEFINITION_OF_DONE.md`): every acceptance criterion met with evidence from real runs, CI green, documentation updated, progress register entry written.

## Documentation updates
None beyond the progress register.

## Deliverables
Strategies page.

## Pull request expectations
Draft PR on its own branch `feat/<issue>-<slug>` using the PR template; before/after screenshots at 375 px and 1440 px in dark and light themes, including halted and unavailable states; empty dependency diff unless the ticket names an approved dependency; waits for the owner's "merge N" (A47).

## Risks and rollback
Revert.

## Owner approvals
Non-critical: owner's "merge N". Filing this issue authorises nothing (A25, A62).
