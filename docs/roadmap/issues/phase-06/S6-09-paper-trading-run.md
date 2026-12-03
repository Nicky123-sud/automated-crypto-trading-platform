# [S6-09] Paper trading run and calibration capture

| Field | Value |
|---|---|
| ID | S6-09 |
| Phase | 6: Paper trading and operational monitoring |
| State | NOT AUTHORISED, SPEC: its phase needs the owner's written approval, and Claude Web refines it to the full ticket standard before it can be READY (docs/EXECUTION_PROTOCOL.md, sections 2 and 6) |
| GitHub | #91 (published 3 Dec 2026 on the owner's instruction, A25; label `status:not-authorised`) |
| Labels | `priority:high`, `type:feature`, `area:trading` |
| Depends on | S6-02..S6-08; at least one G2-passing strategy with an approved configuration |
| Requirements | FR-18, NEW-2 |

## Objective
Start the 4-week (minimum) paper run in dry-run on live public prices, using the same fill and cost model as the backtest, and capture everything needed for calibration (S7-01).

## Business justification
G3 compares paper with backtest. The comparison is valid only if both use the same model and the run is clean.

## Technical requirements
- Dry-run with the realism layer's fill model applied to simulated fills (shared code with `backtest/`).
- The recorder keeps capturing order books and trades for calibration.
- A weekly automated report: metrics, the paper-versus-backtest comparison over the same window, and every unhandled error (the target is zero).
- No real orders, and no testnet orders in the paper run itself.

## Implementation scope
**In:** paper configuration, shared fill model, weekly report.
**Out:** the G3 decision.

## Files or components
`engine/paper/`, `backtest/src/backtest/fills.py` (shared), `api/src/tradeapi/reports/weekly.py`.

## Dependencies
All earlier S6 issues.

## Security considerations
The guard ensures dry-run. The dashboard labels everything `DRY-RUN`.

## Testing requirements
- The fill model in paper and in backtest gives identical output for identical inputs (test).
- A weekly report known-answer test.

## Acceptance criteria
The run starts, and the first weekly report is produced and reviewed by the owner.

## Definition of done
Global definition of done; the run continues into Phase 7.

## Documentation updates
Progress register (start date), weekly reports in private storage plus redacted summaries.

## Pull request expectations
Branch `feat/<issue>-paper-run`.

## Risks and rollback
Paper success is never permission for live trading (CLAUDE.md).
