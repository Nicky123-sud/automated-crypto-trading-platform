# [S1-07] Performance metrics library

Labels: `priority:high`, `type:feature`, `area:trading`. Milestone: Phase 1: Foundation and financial core. Status: **draft, not created**.

## 1. Objective
One metrics library used identically by backtest, paper, live and dashboard.

## 2. Background
Owner addition 5: win rate alone is not acceptable; NEW-3.

## 3. Requirements
- Net P&L after fees, max drawdown and duration, profit factor, Sharpe, Sortino, Calmar, expectancy, exposure, turnover
- Decimal where money is involved

## 4. Files or modules likely affected
- libs/tradecore/metrics.py
- tests/tradecore/test_metrics.py
- tests/fixtures/reference_series.csv

## 5. Dependencies
S1-06

## 6. Security considerations
No production credentials, no live venue, no AWS apply. Testnet keys and public data only. Secrets never enter the repo, logs or CI output.

## 7. Implementation instructions
- Write the reference series and its hand-checked answers before the code
- Follow CLAUDE.md: branch, draft PR with the template, progress-register entry.

## 8. Testing requirements
Known-answer tests against the reference series.

## 9. Acceptance criteria
- Every metric matches the hand-checked reference
- Edge cases: no trades, all wins, all losses

## 10. Required evidence of completion
Known-answer test output. Recorded in docs/progress-register.md. Generated code alone is not evidence.

## 11. Out of scope
Deflated Sharpe (Sprint 3).

## 12. Related requirements and ADRs
FR-08, NEW-3

## 13. Priority and complexity
Priority: high. Complexity: M.
