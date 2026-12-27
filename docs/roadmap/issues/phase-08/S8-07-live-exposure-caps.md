# [S8-07] Exposure caps for a live account

| Field | Value |
|---|---|
| ID | S8-07 |
| Phase | 8: Small-live readiness (separate owner decision) |
| State | **BLOCKED**, filed 27 Dec 2026. Not READY: Claude Web refines it against the code and marks it READY |
| GitHub | #427 (filed 27 Dec 2026 on the owner's instruction to prepare for live trading) |
| Labels | `priority:critical`, `type:governance`, `area:risk`, `needs:owner-decision`, `status:blocked` |
| Depends on | G3 signed (S7-08, #100); S8-03 (#103); O3 (capital) |
| Requirements | ADR-016, A72, A6 |

## Objective
A live account has caps per pair and in total that the owner approved for real money.

## Business justification
ADR-016 gives caps to practice and testnet accounts only. A live account is refused until the owner decides.

## Background
VERIFIED at `2af61a9`: an account that is neither simulated nor testnet gets `exposure_caps_not_configured`. No ticket held the live decision.

## Detailed instructions
1. Report how close practice and testnet came to the 30% and 60% caps.
2. Propose values for live, never above those caps, with the effect at the chosen capital, including Binance's smallest order.
3. Record the owner's decision and an ADR.
4. Apply them to accounts with a valid live approval (S8-03) only.

## Implementation scope
**In:** the steps above, their tests and documentation.
**Out:** Changing the 0.5%, 2% or 10% limits. Any live mode, production credential or host, real money, risk-limit change or cloud spend.

## Files or components (hypotheses until refined)
`config/risk.toml`, `libs/tradecore/src/tradecore/config.py`, `risk/src/riskengine/`, ADR

## Dependencies
G3 signed (S7-08, #100); S8-03 (#103); O3 (capital)

## Security considerations
Any other account stays refused.

## Testing requirements
- Boundaries of both caps.
- A live-labelled account without a valid approval stays refused.

## Acceptance criteria
- [ ] The owner's values are in the decision register.
- [ ] No live entry is possible without them.

## Definition of done
The general definition of done (`docs/quality/DEFINITION_OF_DONE.md`), with evidence from real runs and a progress register entry.

## Documentation updates
Decision register, ADR-016 or its successor, FINANCIAL_SAFETY_SPEC.

## Deliverables
Proposal, ADR, tests.

## Pull request expectations
One draft PR from the template, every section filled. It waits for the owner's "merge N" (A47).

## Risks and rollback
Remove the values: a live account is refused.

## Owner approvals
The owner's decision on the values; critical: the owner's "merge N". Filing this issue authorises nothing (A25).
