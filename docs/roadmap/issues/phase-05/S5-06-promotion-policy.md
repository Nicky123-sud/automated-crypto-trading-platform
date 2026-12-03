# [S5-06] Promotion policy and guarded retraining

| Field | Value |
|---|---|
| ID | S5-06 |
| Phase | 5: Machine learning (conditional) |
| State | NOT AUTHORISED, SPEC: its phase needs the owner's written approval, and Claude Web refines it to the full ticket standard before it can be READY (docs/EXECUTION_PROTOCOL.md, sections 2 and 6) |
| GitHub | #79 (published 3 Dec 2026 on the owner's instruction, A25; label `status:not-authorised`) |
| Labels | `priority:high`, `type:feature`, `area:ml` |
| Depends on | S5-05 |
| Requirements | FR-14 |

## Objective
A retraining job produces *candidate* models. A candidate becomes active only if it beats the current active model out of sample under the S5-04 criteria and the Owner approves.

## Business justification
Automatic retraining without a guard silently replaces a good model with a worse one.

## Technical requirements
- `ml.retrain` trains on the latest window, evaluates the candidate and the active model on the same held-out window through the realism layer, and writes the comparison.
- Automatic checks: better on the policy metrics, with no worse drawdown. A failing candidate is retired automatically with its reason.
- A passing candidate waits for Owner approval (step-up). It is never auto-activated.

## Implementation scope
**In:** retraining job (manual trigger now; scheduled in S9-02), comparison, policy.
**Out:** scheduling.

## Files or components
`ml/src/ml/{retrain,policy}.py`, tests.

## Dependencies
S5-05.

## Security considerations
Only Owner activation; every promotion is audited.

## Testing requirements
A **deliberately worse model is refused** (acceptance test from the requirements mapping). A better model waits for approval.

## Acceptance criteria
The deliberately worse model test passes, and nothing becomes active without the Owner.

## Definition of done
Global definition of done.

## Documentation updates
`ML_ARCHITECTURE.md`.

## Pull request expectations
Branch `feat/<issue>-promotion-policy`.

## Risks and rollback
Low. Rollback: revert.
