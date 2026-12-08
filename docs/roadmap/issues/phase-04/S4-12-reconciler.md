# [S4-12] Reconciler and order trace

| Field | Value |
|---|---|
| ID | S4-12 |
| Phase | 4: Risk and execution |
| State | NOT AUTHORISED, SPEC: its phase needs the owner's written approval, and Claude Web refines it to the full ticket standard before it can be READY (docs/EXECUTION_PROTOCOL.md, sections 2 and 6) |
| GitHub | #70 (published 3 Dec 2026 on the owner's instruction, A25; label `status:not-authorised`) |
| Labels | `priority:critical`, `type:feature`, `area:risk`, `area:trading` |
| Depends on | S4-01 (ADR-011), S4-10, S4-11 |
| Requirements | FR-19 (reconcile), FR-09, NFR-06, CLAUDE.md reconciliation rule |

## Objective
Reconcile exchange balances, open orders and fills with our tables on start, every minute and on every fill. Explain or escalate every difference. Provide a query that traces any order back to its signal, approval and configuration.

## Business justification
CLAUDE.md requires reconciliation at these three moments. Unexplained differences are an L2 trigger (ADR-007), because they mean our picture of the money is wrong.

## Technical requirements
- Runs on start (before the first entry is allowed), on a 60 s timer, and on fill events.
- Compares: balances (per asset), open orders (by client ID), and fills since the last run.
- Explainable differences per ADR-011 (in-flight, fee-asset rounding within a tolerance): logged. Anything else: `reconciliation_runs` row with the diff, critical `risk_events`, and L2 via S4-07.
- Orders on the exchange with no `risk_approvals` match are unexplained, which means L2. The watchdog repeats this check independently in S6-06.
- Trace view `v_order_trace`: order → approval → request (signal) → strategy config version → model version (nullable).

## Implementation scope
**In:** reconciler, run records, trace view.
**Out:** ledger postings (S4-13).

## Files or components
`risk/src/riskengine/reconciler/*.py`, `db/migrations/versions/0005_risk.py` or a later migration (`reconciliation_runs`, `v_order_trace`), tests.

## Dependencies
S4-01, S4-10, S4-11.

## Security considerations
An unknown order is treated as a possible compromise, so the system halts.

## Testing requirements
- Fixture scenarios: clean; in-flight; fee rounding; unknown order (L2); missing balance (L2); restart mid-order.
- Trace query known answer.
- Testnet run with induced differences.

## Acceptance criteria
- The new per-account tables join the RBAC probes and the cross-account database test in this PR (TD-08, #141).
- Each scenario produces the expected classification.
- The start-up reconciliation blocks entries until it is clean.

## Definition of done
Global definition of done.

## Documentation updates
`RISK_ENGINE_ARCHITECTURE.md`, `DATABASE_ARCHITECTURE.md`.

## Pull request expectations
Branch `feat/<issue>-reconciler`; security-critical.

## Risks and rollback
False positives halt trading, which is the safe failure; tune the tolerance only via ADR. Rollback: revert.
