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

## Batch 11c refinement: Part A, weekly paper-report builder (Claude Web, 11 Dec 2026; filed in step 0, #247)
This refinement changes no risk limit, gate or scope decision. Part A runs nothing: it builds a report from a file.

### Ticket control
| Item | Value |
|---|---|
| State | Part A: READY in batch 11c (Track B2), stacked on S7-01 Part A (it calls that comparison). Part B (`engine/paper`, the shared fill model in the engine, the real 4-week run): unchanged, "Depends on: all earlier S6 issues" |
| GitHub | #91 ("Refs #91"; the issue stays open for Part B) |
| Branch | `feat/91-paper-report-a` (stacked on `feat/93-calibration-compare-a`; the PR says so) |
| Requirements | FR-18, NEW-2, A40 |
| Prerequisites | S7-01 Part A (the comparison), `tradecore.metrics` (DONE) |

**Business outcome.** The weekly report the paper run must produce exists and is tested before the run starts, so the first real week is reported by proven code.

**Part A scope.** A new module `backtest/src/backtest/paper_report.py` with a CLI.
- **Input:** a documented paper trade-export file (JSON lines: pair, side, open and close times in UTC, quantity, price and fee as Decimal strings, label `simulated`); the report window; and the count of unhandled errors from the run's log summary. The format is documented in the module and in the research docs. Any other label, a float, a missing field or a time outside the window is refused with a named error, never guessed.
- **Output:** a JSON report and a Markdown summary for the window: metrics from `tradecore.metrics`; the S7-01 Part A comparison against a named backtest run over the same window, with the tolerances as required arguments; the unhandled-error count against the target of zero. Every value is labelled SIMULATED (A40); a metric that cannot be computed reads unavailable. The same inputs give the same bytes (no clock in the output).
- Output goes to `backtest/.private/` only (git-ignored, A32).

**Out of scope (Part A).** Any engine, Freqtrade, database or API change; `engine/paper`; the shared fill model's engine side and its parity test; `api/src/tradeapi/reports/weekly.py`; any real paper data (Part B).

**Files likely affected (hypotheses).** `backtest/src/backtest/paper_report.py` (new), `backtest/tests/test_paper_report.py` (new), a format note in the research docs.

**API and data contracts.** The trade-export format above (versioned in the module docstring); the report's JSON shape.

**Security and financial impact.** None on behaviour: no order path. A32: no result is committed.

**Failure modes.** Each refusal above raises a named error and writes no report. An empty window: metrics unavailable, never zero presented as a result.

**Tests.** A known-answer test on synthetic fixtures (S6-09's testing requirement); each refusal case; byte-for-byte determinism.

**Test commands.** `uv run --locked pytest backtest/tests --cov=backtest/src --cov-branch --cov-fail-under=95`; the no-float check.

**Acceptance criteria (Part A).** The known-answer report matches; every refusal is named; two runs give identical bytes; coverage ≥ 95% for the new module; no new dependency; CI green.

**Evidence.** CI run link; the determinism test name.

**Documentation.** The format note; the progress register.

**Rollback.** Revert.

**Owner approvals.** The owner's "merge N" (non-critical).

**Definition of done.** The general DoD; the issue stays open for Part B. Paper success is never permission for live trading.
