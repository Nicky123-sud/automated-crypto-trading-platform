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
`backtest/src/backtest/paper_compare.py` (new, the comparison; batch 11c correction), `docs/reports/phase-07-calibration.md` (redacted). `backtest/src/backtest/calibrate.py` (S3-03 slippage fit) already exists and is not overwritten or renamed; Part B's re-fit calls it.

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

## Batch 11c refinement: Part A, comparison tool (Claude Web, 11 Dec 2026; filed in step 0, #247)
This refinement changes no risk limit, gate, tolerance or scope decision. Part A produces no verdict: it compares two result sets against tolerances the caller supplies. The G3 decision stays out of scope.

### Ticket control
| Item | Value |
|---|---|
| State | Part A: READY in batch 11c (Track B1), once step 0 (#247) is opened. Part B (the real comparison over the S6-09 window, the re-fit, the report): after S6-09 has run for 4 weeks and O11 is decided |
| GitHub | #93 ("Refs #93"; the issue stays open for Part B) |
| Branch | `feat/93-calibration-compare-a` |
| Requirements | NEW-2, G3, O11 |
| Prerequisites | S3-03 (DONE, the slippage fit), S3-04 (DONE, the runner), `tradecore.metrics` (DONE) |

**Business outcome.** When the paper run exists, the paper-versus-backtest comparison is already tested code, so the S7-01 report measures the run instead of the tool.

**Part A scope.** A new module `backtest/src/backtest/paper_compare.py`: compares a paper result set with a backtest result set over the same window (net return, trade count, per-trade P&L distribution, fees, modelled versus observed slippage) and states, per metric, whether the supplied tolerance is met. The tolerances are **required inputs with no default** (O11 is undecided; the 30% / 2x proposal is not built in). Money metrics in `Decimal`; the metrics come from `tradecore.metrics`, never re-implemented. A metric that cannot be computed is reported as unavailable, never as met.

**Out of scope (Part A).** The re-fit of the S3-03 parameters, re-running G1 and G2, `docs/reports/phase-07-calibration.md`, any real paper data (Part B); the G3 decision.

**Files likely affected (hypotheses).** `backtest/src/backtest/paper_compare.py` (new), `backtest/tests/test_paper_compare.py` (new). **`backtest/src/backtest/calibrate.py` already exists (S3-03 slippage fit) and is not overwritten, renamed or changed.** The "Files or components" line above is corrected accordingly.

**API and data contracts.** A pure function and a small CLI over documented inputs; no table, no migration, no API.

**Security and financial impact.** None on behaviour: research tooling, reaching no order path. Results stay out of the repository (A32): output only to `backtest/.private/`.

**Failure modes.** A missing tolerance: refused with a named error, never defaulted. Mismatched windows: refused. A float input: refused (NEW-6).

**Tests.** Known-answer tests on synthetic results (S7-01's testing requirement); each refusal; tolerance at, just inside and just outside.

**Test commands.** `uv run --locked pytest backtest/tests --cov=backtest/src --cov-branch --cov-fail-under=95`; the no-float check over `backtest/src`.

**Acceptance criteria (Part A).** Every metric states met, not met or unavailable against the supplied tolerance; no default tolerance exists; backtest coverage ≥ 95%; CI green.

**Evidence.** CI run link; the known-answer test names.

**Documentation.** The module docstring; the progress register.

**Rollback.** Revert.

**Owner approvals.** The owner's "merge N" (non-critical). The O11 tolerances remain the owner's decision.

**Definition of done.** The general DoD; the issue stays open for Part B.
