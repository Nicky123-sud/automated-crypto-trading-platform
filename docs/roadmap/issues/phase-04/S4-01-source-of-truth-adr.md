# [S4-01] ADR-011: exchange as source of truth; reconciliation model

| Field | Value |
|---|---|
| ID | S4-01 |
| Phase | 4: Risk and execution |
| State | NOT AUTHORISED, SPEC: its phase needs the owner's written approval, and Claude Web refines it to the full ticket standard before it can be READY (docs/EXECUTION_PROTOCOL.md, sections 2 and 6) |
| GitHub | #59 (published 3 Dec 2026 on the owner's instruction, A25; label `status:not-authorised`) |
| Labels | `priority:critical`, `type:documentation`, `area:risk`, `area:trading` |
| Depends on | Owner approval of Phase 4 |
| Requirements | FR-19, FR-09, NFR-06; Phase 0 report section C1 |

## Objective
Write ADR-011, deciding which of the three records of trading state wins and how the others reconcile to it: the exchange, Freqtrade's trade database, and our `orders`/`fills`/`capital_ledger`.

## Business justification
Three records that disagree cause the worst failures: a ledger showing money that isn't there, or a kill switch selling a balance that doesn't exist. Every Phase 4 component depends on this decision.

## Technical requirements
The ADR states:
- **Exchange authoritative** for balances, open orders and fills.
- Our tables are the system of record for *intent* (signal, approval, client order ID) and are reconciled to the exchange.
- Freqtrade's database is a cache: never used for risk or ledger decisions.
- Reconciliation triggers: on start, every 60 s, on every fill event.
- Classification of differences (explainable: in-flight order or fee rounding; unexplained: anything else). An unexplained difference triggers L2.
- What the kill switch reads: exchange free balance only (ADR-007).

## Implementation scope
**In:** the ADR, its diagram and the decision register row (Provisional).
**Out:** code (S4-12).

## Files or components
`docs/adr/ADR-011-source-of-truth.md`, `docs/adr/README.md`, `docs/decision-register.md`, `docs/architecture/RISK_ENGINE_ARCHITECTURE.md`.

## Dependencies
Phase 4 approval.

## Security considerations
Defines the trigger for the "unexplained balance" L2 halt (ADR-007).

## Testing requirements
None (ADR). Each rule must be testable, and S4-12 cites it.

## Acceptance criteria
The ADR has all six parts (status, context, decision, rationale, alternatives, consequences) and is marked Provisional.

## Definition of done
Merged; the owner informed; Approved only when the owner says so.

## Documentation updates
As listed.

## Pull request expectations
Branch `docs/<issue>-adr-011`.

## Risks and rollback
None. Documentation only.
