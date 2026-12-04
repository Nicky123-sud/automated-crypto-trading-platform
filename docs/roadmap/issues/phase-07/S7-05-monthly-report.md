# [S7-05] Monthly PDF/CSV report (FR-30)

| Field | Value |
|---|---|
| ID | S7-05 |
| Phase | 7: System validation |
| State | NOT AUTHORISED, SPEC: its phase needs the owner's written approval, and Claude Web refines it to the full ticket standard before it can be READY (docs/EXECUTION_PROTOCOL.md, sections 2 and 6) |
| GitHub | #97 (published 3 Dec 2026 on the owner's instruction, A25; label `status:not-authorised`) |
| Labels | `priority:medium`, `type:feature`, `area:backend` |
| Depends on | S4-13, S6-09 |
| Requirements | FR-30 |

## Objective
Generate a monthly report (PDF and CSV) of trades, fees, P&L, drawdown, halts and sweeps that matches the ledger to the cent.

## Business justification
The owner's monthly review and, later, tax records (O9) need a document that reconciles exactly.

## Technical requirements
- `GET /api/v1/reports/monthly?month=YYYY-MM&format=csv|pdf` (Admin+).
- Decimal throughout. The totals are computed from `capital_ledger` and cross-checked against the sum of the trade rows; a mismatch means the report fails rather than prints.
- The data source (dry-run, testnet or live) is printed on every page.
- The PDF library is approved in the tooling inventory.

## Implementation scope
**In:** report generator, endpoint, tests.
**Out:** tax computation (O9).

## Files or components
`api/src/tradeapi/reports/monthly.py`, tests.

## Dependencies
S4-13, S6-09.

## Security considerations
Reports may contain balances, so they are never committed. The endpoint is role-checked.

## Testing requirements
Ledger fixtures produce exact totals; the mismatch path fails.

## Acceptance criteria
The report for the first paper month matches the ledger to the cent.

## Definition of done
Global definition of done.

## Documentation updates
`docs/operations/MAINTENANCE_GUIDE.md` (monthly review).

## Pull request expectations
Branch `feat/<issue>-monthly-report`.

## Risks and rollback
Low.
