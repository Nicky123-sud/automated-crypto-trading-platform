# [S4-27] Smallest and largest allowed stop distance: approved values and where they are read

| Field | Value |
|---|---|
| ID | S4-27 |
| Phase | 4: Risk and execution |
| State | **SPEC**, filed 27 Dec 2026. Not READY: Claude Web refines it against the code and marks it READY |
| GitHub | #425 (filed 27 Dec 2026 on the owner's instruction to prepare for live trading) |
| Labels | `priority:critical`, `type:feature`, `area:risk`, `needs:owner-decision` |
| Depends on | S4-04 (#62, DONE), S3-16 (#424), the G1 and G2 runs |
| Requirements | ADR-003, ADR-016, FR-20 |

## Objective
The risk service knows the nearest and farthest stop it may approve, from values the owner approved.

## Business justification
Without them it refuses every ordinary entry, in practice mode too. No ticket held this decision.

## Background
VERIFIED at `2af61a9`: `riskengine.checks.steps.stop` answers `stop_bounds_not_configured` while `PreTrade.stop_bounds` is unset, and nothing sets it outside tests.

## Detailed instructions
1. After the backtests, propose both values with their evidence. Starting point for the discussion, **not approved**: nearest 1.5% (just above where the 30% cap refuses anyway), farthest 8% (inside the strategy base's 10% backstop).
2. Record the owner's values in the decision register.
3. Read them from versioned configuration. A missing, malformed or unapproved value keeps refusing.
4. Apply the same values in the backtest, so both refuse the same trades.

## Implementation scope
**In:** the steps above, their tests and documentation.
**Out:** The permission gate's thresholds (#64). Any live mode, production credential or host, real money, risk-limit change or cloud spend.

## Files or components (hypotheses until refined)
`config/`, `libs/tradecore/src/tradecore/config.py`, `risk/src/riskengine/`, `engine/strategy/risk_client.py`

## Dependencies
S4-04 (#62, DONE), S3-16 (#424), the G1 and G2 runs

## Security considerations
Fail closed on anything unreadable. Loosening a value later is a risk-increasing change.

## Testing requirements
- Each boundary, one tick inside and outside.
- Missing, malformed and unapproved values refuse.

## Acceptance criteria
- [ ] The owner's values are in the decision register.
- [ ] The service and the backtest give the same answer for the same stop.

## Definition of done
The general definition of done (`docs/quality/DEFINITION_OF_DONE.md`), with evidence from real runs and a progress register entry.

## Documentation updates
Decision register, FINANCIAL_SAFETY_SPEC, RISK_ENGINE_ARCHITECTURE.

## Deliverables
Proposal, configuration, tests.

## Pull request expectations
One draft PR from the template, every section filled. It waits for the owner's "merge N" (A47).

## Risks and rollback
A wide limit admits thinly protected trades; a narrow one stops trading. Remove the values: everything is refused.

## Owner approvals
The owner sets both values. Critical: the owner's "merge N". Filing this issue authorises nothing (A25).
