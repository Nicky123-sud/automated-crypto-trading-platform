# [S3-11] Backtest pages and G1/G2 gate report

| Field | Value |
|---|---|
| ID | S3-11 |
| Phase | 3: Trading research and backtesting |
| State | NOT AUTHORISED, SPEC: its phase needs the owner's written approval, and Claude Web refines it to the full ticket standard before it can be READY (docs/EXECUTION_PROTOCOL.md, sections 2 and 6) |
| GitHub | #57 (published 3 Dec 2026 on the owner's instruction, A25; label `status:not-authorised`) |
| Labels | `priority:medium`, `type:feature`, `area:frontend`, `area:backend` |
| Depends on | S3-04, S3-05, S3-10 |
| Requirements | FR-16 (reports in the UI), FR-17 |

## Objective
Show backtest and walk-forward reports in the dashboard (equity curve, drawdown, full metrics, cost levels, baselines, G1/G2 verdict), and produce the Phase 3 gate report.

## Business justification
The owner decides which strategies proceed. The evidence must be readable without running code.

## Technical requirements
- `GET /api/v1/backtests` and `GET /api/v1/backtests/{hash}` read the private store server-side (Admin+). No raw parameters are exposed to the Viewer role.
- Pages:
  - list;
  - detail: equity curve versus baselines, drawdown chart, metrics table at 1× and 2× costs, per-window walk-forward table, verdict badge.
- `docs/reports/phase-03-gate-report.md`: a redacted summary per candidate (verdict and reasons, no parameters or balances).

## Implementation scope
**In:** API, pages, gate report.
**Out:** strategy editing (S3-09 covers configuration).

## Files or components
`api/src/tradeapi/backtests/`, `web/src/app/backtests/`, `docs/reports/phase-03-gate-report.md`.

## Dependencies
S3-04, S3-05, S3-10.

## Security considerations
- No fabricated or demonstration values presented as live account data (owner rule, 7 Dec 2026; see Acceptance criteria).
Role checks: parameters are visible to Admin and Owner only.

## Testing requirements
API contract and matrix tests; Playwright on a fixture report.

## Acceptance criteria
- **Owner rule (7 Dec 2026, 15:22 UTC): real data only.** Every metric, balance, price and status shown comes from an actual backend interface. No fabricated or demonstration value is ever shown as live account data. Where no data exists the screen shows an explicit empty or "no data" state; sample data, only where unavoidable, is visibly labelled as sample and never styled or worded as live. Every value carries its source label (live, testnet, simulated/dry-run, unavailable). A test proves that with the backend returning nothing, no number appears.
- Each candidate's verdict is visible in the UI and in the gate report.
- Win rate is never displayed alone.

## Definition of done
Global definition of done; the owner reviews the gate report.

## Documentation updates
Phase 3 completion report.

## Pull request expectations
Branch `feat/<issue>-backtest-ui`.

## Risks and rollback
Low. Rollback: revert.
