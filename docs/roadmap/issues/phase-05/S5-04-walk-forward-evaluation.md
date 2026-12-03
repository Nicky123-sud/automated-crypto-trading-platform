# [S5-04] Walk-forward training and filtered-versus-unfiltered evaluation

| Field | Value |
|---|---|
| ID | S5-04 |
| Phase | 5: Machine learning (conditional) |
| State | NOT AUTHORISED, SPEC: its phase needs the owner's written approval, and Claude Web refines it to the full ticket standard before it can be READY (docs/EXECUTION_PROTOCOL.md, sections 2 and 6) |
| GitHub | #77 (published 3 Dec 2026 on the owner's instruction, A25; label `status:not-authorised`) |
| Labels | `priority:critical`, `type:research`, `area:ml` |
| Depends on | S5-02, S5-03, S3-05 |
| Requirements | FR-13 (ship only if it beats the unfiltered strategy out of sample), FR-14 |

## Objective
Train the filter in each of at least 5 walk-forward windows, apply it to the out-of-sample signals, and compare the filtered strategy with the unfiltered one through the realism layer at 1× and 2× costs. The result is a ship-or-drop recommendation.

## Business justification
The SDLC document and the requirements mapping make ML conditional. This issue produces the evidence for that decision.

## Technical requirements
- Reuse `backtest.walkforward` windows (S3-05) and add purge and embargo (S5-03).
- The threshold is chosen in-sample only.
- Metrics: the full `tradecore.metrics` set, the deflated Sharpe ratio (counting the ML variants tried), and the change in drawdown.
- Ship criterion (proposed, owner confirms): net-of-cost improvement in most out-of-sample windows, no worse maximum drawdown, and robust at 2× costs.
- The report goes to private storage; a redacted summary goes to `docs/reports/`.

## Implementation scope
**In:** training loop, evaluation, report, recommendation.
**Out:** registry (S5-05), integration (S5-07).

## Files or components
`ml/src/ml/{train,evaluate}.py`, tests.

## Dependencies
S5-02, S5-03, S3-05.

## Security considerations
No artefacts or results in the repo.

## Testing requirements
A synthetic dataset with a planted signal: the filter must find it. Pure noise: the filter must not "beat" the baseline beyond a statistical tolerance.

## Acceptance criteria
- A report with at least 5 windows.
- The recommendation is stated plainly.
- The owner's decision is recorded in the decision register.

## Definition of done
Global definition of done.

## Documentation updates
`ML_ARCHITECTURE.md`, decision register.

## Pull request expectations
Branch `research/<issue>-ml-walk-forward`.

## Risks and rollback
Overfitting through repeated experiments: the deflated Sharpe ratio counts every variant.
