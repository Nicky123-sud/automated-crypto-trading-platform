# [S1-06] Decimal money core and position sizing

Labels: `priority:critical`, `type:feature`, `area:risk`. Milestone: Phase 1: Foundation and financial core. Status: **draft, not created**.

## 1. Objective
Provide the Decimal-only money types, exchange rounding and stop-distance position sizing that every risk decision will use.

## 2. Background
Approved A3: 0.5% risk per trade. NEW-6 bans floats in risk, ledger and sizing code.

## 3. Requirements
- Decimal types for price, quantity and money
- Rounding to tick size, step size and minimum notional
- size = equity x risk_fraction / stop_distance, with risk_fraction read from config (0.5%)
- Lint rule that rejects float in libs/tradecore

## 4. Files or modules likely affected
- libs/tradecore/money.py
- libs/tradecore/sizing.py
- tests/tradecore/

## 5. Dependencies
S1-02

## 6. Security considerations
No production credentials, no live venue, no AWS apply. Testnet keys and public data only. Secrets never enter the repo, logs or CI output.

## 7. Implementation instructions
- Rounding always down for quantity, never up
- Reject zero, negative and non-finite inputs explicitly
- Follow CLAUDE.md: branch, draft PR with the template, progress-register entry.

## 8. Testing requirements
Hypothesis property tests for zero, negative, extreme and boundary inputs; known-answer tests.

## 9. Acceptance criteria
- Coverage 95% or more on libs/tradecore money and sizing
- A hard-coded 0.5% fails review; the value comes from config
- Float usage fails lint

## 10. Required evidence of completion
Test and coverage report. Recorded in docs/progress-register.md. Generated code alone is not evidence.

## 11. Out of scope
Risk service API (Sprint 4).

## 12. Related requirements and ADRs
FR-21, A3, NEW-6, NFR-10

## 13. Priority and complexity
Priority: critical. Complexity: M.
