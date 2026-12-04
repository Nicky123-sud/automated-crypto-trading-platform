# [S7-01] Paper-versus-backtest calibration report

| Field | Value |
|---|---|
| ID | S7-01 |
| Phase | 7: System validation |
| State | NOT AUTHORISED, SPEC: its phase needs the owner's written approval, and Claude Web refines it to the full ticket standard before it can be READY (docs/EXECUTION_PROTOCOL.md, sections 2 and 6) |
| GitHub | #93 (published 3 Dec 2026 on the owner's instruction, A25; label `status:not-authorised`) |
| Labels | `priority:critical`, `type:research`, `area:trading` |
| Depends on | S6-09 running for at least 4 weeks; O11 tolerances decided |
| Requirements | NEW-2, G3, O11 |

## Objective
Quantify how far paper results and recorded-market slippage deviate from the backtest model, and re-fit the cost model if needed.

## Business justification
G3 fails if paper results are outside tolerance. Calibration is also the honest check on whether the backtests were too optimistic.

## Technical requirements
- Re-run the backtest over exactly the paper window with the same configuration.
- Compare net return, trade count, per-trade P&L distribution and fees.
- Compare modelled slippage with slippage implied by the recorded order books at signal times.
- Re-fit the S3-03 parameters on the longer recorder history, then re-run G1 and G2 with the new parameters and report any verdict change.
- Report the result against O11 (proposal: net return within 30%, slippage within 2× the model).

## Implementation scope
**In:** analysis, re-fit, report.
**Out:** the G3 decision.

## Files or components
`backtest/src/backtest/calibrate.py`, `docs/reports/phase-07-calibration.md` (redacted).

## Dependencies
S6-09; O11.

## Security considerations
Redacted public summary only.

## Testing requirements
The comparison code has known-answer tests.

## Acceptance criteria
The report states plainly whether each tolerance is met.

## Definition of done
Global definition of done.

## Documentation updates
ADR-005 consequences.

## Pull request expectations
Branch `research/<issue>-calibration`.

## Risks and rollback
Outside tolerance means G3 fails. That moves the dates, not the standard.
