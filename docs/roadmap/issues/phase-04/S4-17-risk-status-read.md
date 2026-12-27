# [S4-17] Risk status and stop-verification reads, and the Risk Management page

| Field | Value |
|---|---|
| ID | S4-17 |
| Phase | 4: Risk and execution (Sprint 4) |
| State | **IN REVIEW** (27 Dec 2026, both parts). READY (Claude Web, 26 Dec 2026). Part A: the two backend reads, with a cross-account test. Part B: the page, built on Part A. Practice and testnet accounts only; a stop with no confirming source reads unknown, never confirmed. No risk rule or limit changes. Critical if grants change or the risk service is touched: owner's "merge N" |
| GitHub | #297 (filed 15 Dec 2026 in the phase and issue sync, #275) |
| Labels | `priority:high`, `type:feature`, `area:backend`, `area:frontend`, `area:risk` |
| Depends on | S4-03 and S4-05 (equity, floor, daily loss; DONE), S4-04 (#62) for exposure, S4-11 (#69) and S4-12 (#70) for stop status; S2-15j for the page |
| Requirements | Pack D.1 (Risk Management); approved limits 0.5% / 2% / 10% shown as platform maximums; A40 |

## Objective
Serve, read-only, the account's risk state (the limits in force, equity and start-of-day equity, daily loss used against the 2% limit, the capital floor, open exposure against caps, halt state, recent risk events, and per-position protective-stop status: confirmed on the exchange, missing or unknown) and show it on a Risk Management page.

## Business justification
Users must see how close the account is to each limit and whether every position is protected, without the dashboard computing any of it itself.

## Detailed instructions
1. `GET /api/v1/accounts/{id}/risk`: limits (platform maximums and any stricter user values), equity, daily loss used, floor, exposure, halt, last N risk events; decimal strings.
2. `GET /api/v1/accounts/{id}/stops` (built as the `stop` of each position in `GET /api/v1/accounts/{id}/positions`, so that a position and its stop always come from one read): per open position, stop status from the reconciler (confirmed, missing, unknown) and its last check time.
3. Risk Management page; a missing or unknown stop is shown as a warning, never as protected.
4. Values are labelled testnet or simulated; limits are never described as guarantees.

## Implementation scope
**In:** the steps above, their tests and documentation.
**Out:** anything not listed; any live mode, production credential or host, real-money action, risk-limit change or cloud spend.

## Files or components (hypotheses until refined)
`api/src/tradeapi/risk_read/` (new) or the risk service's read interface (refinement decides), a migration if `api_app` needs grants on `equity_snapshots`, `daily_loss_pauses`, `capital_floor_state` or `risk_events`, `web/src/features/risk/` (new)

## Dependencies
S4-03 and S4-05 (equity, floor, daily loss; DONE), S4-04 (#62) for exposure, S4-11 (#69) and S4-12 (#70) for stop status; S2-15j for the page

## Security considerations
Read-only; the risk engine's decisions are not changed. Grants make the PR critical. Cross-account test. No float anywhere (Decimal strings).

## Testing requirements
- Known-answer tests against fixed snapshots.
- Cross-account probe.
- Unknown stop status never reported as confirmed.
- Page tests for each state.

## Acceptance criteria
- [ ] Every value comes from the backend with source and time.
- [ ] Stop status is three-valued and missing/unknown are prominent.
- [ ] No other account's data (tested).

## Definition of done
The general definition of done (`docs/quality/DEFINITION_OF_DONE.md`): every acceptance criterion met with evidence from real runs, CI green, documentation updated, progress register entry written.

## Documentation updates
`docs/architecture/RISK_ENGINE_ARCHITECTURE.md` read section; API design.

## Deliverables
Two read endpoints and the Risk Management page.

## Pull request expectations
Draft PR on its own branch `<type>/<issue>-<slug>` using `.github/pull_request_template.md`, every section filled, "Known limitations" honest; waits for the owner's "merge N" (A47).

## Risks and rollback
Revert; additive reads.

## Owner approvals
Critical if grants change or the risk service is touched: owner's individual "merge N". Filing this issue authorises nothing (A25, A62).
