# [S8-08] The live path for balances, orders, stops and reconciliation, switched off until a signed approval

| Field | Value |
|---|---|
| ID | S8-08 |
| Phase | 8: Small-live readiness (separate owner decision) |
| State | **BLOCKED**, filed 27 Dec 2026. Not READY: Claude Web refines it against the code and marks it READY |
| GitHub | #428 (filed 27 Dec 2026 on the owner's instruction to prepare for live trading) |
| Labels | `priority:critical`, `type:feature`, `area:trading`, `area:risk`, `needs:owner-decision`, `status:blocked` |
| Depends on | S4-24 (#329) and S4-15 (#73) proven on testnet; G3 (#100); S8-03 (#103); O2 (final exchange) |
| Requirements | A15, A46, ADR-011, ADR-014, FR-32 |

## Objective
What was proven on testnet can work against the final exchange, and stays unreachable without the owner's signed, unexpired approval.

## Business justification
S8-03 builds the approval and the guard. No ticket covers the parts behind it, which allow the testnet only.

## Background
VERIFIED at `2af61a9`: `engine/execution/hosts.py` allows `testnet.binance.vision` and nothing else, with no setting that adds a host; the equity and balance feed exists for practice accounts only (S4-21, #326).

## Detailed instructions
1. Write an ADR for the owner: how the live host becomes reachable, and which two independent barriers stop it otherwise.
2. List every component that names a venue or an account label: order client, balance feed, reconciler, watchdog, key check, dashboard labels.
3. Extend each behind the S8-03 record. Reuse the testnet-proven code; write no second version.
4. Compare the exchange's live rules with the testnet's: filters, fee tier, rate limits, stop order types.

## Implementation scope
**In:** the steps above against mocks and the testnet, their tests and documentation.
**Out:** Any request to a production host by Claude or CI; creating an approval. Any live mode, production credential or host, real money, risk-limit change or cloud spend.

## Files or components (hypotheses until refined)
New ADR, `engine/execution/`, `engine/reconcile/`, `risk/src/riskengine/`, `infra/`

## Dependencies
S4-24 (#329) and S4-15 (#73) proven on testnet; G3 (#100); S8-03 (#103); O2 (final exchange)

## Security considerations
Claude never holds, sees or tests a production key. No committed file enables live mode.

## Testing requirements
- Without a valid approval every production host is refused, by each barrier on its own.
- Mutation: remove either barrier and a test fails.
- A revoked or expired approval stops entries at once, and exits still work.

## Acceptance criteria
- [ ] The ADR is approved before any code.
- [ ] The full path passes on testnet with a simulated approval.
- [ ] CI reaches no production host.

## Definition of done
The general definition of done (`docs/quality/DEFINITION_OF_DONE.md`), with evidence from real runs and a progress register entry.

## Documentation updates
ADR, THREAT_MODEL, EXCHANGE_INTEGRATION, RUNBOOK.

## Deliverables
ADR, code behind the approval, tests.

## Pull request expectations
One draft PR from the template, every section filled. It waits for the owner's "merge N" (A47).

## Risks and rollback
The highest risk in the project: a fault here is a real order. Revert: every production host is refused again.

## Owner approvals
The ADR, then the owner merges (critical). Going live stays a separate written decision after G3. Filing this issue authorises nothing (A25).
