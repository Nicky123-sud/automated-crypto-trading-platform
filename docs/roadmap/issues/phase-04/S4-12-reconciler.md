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

## Batch 10 refinement: Part A and Part B (Claude Web, 10 Dec 2026; filed in step 0)
This refinement changes no risk limit, gate or scope decision; it keeps fail-closed behaviour (unexplained differences halt; start-up blocks entries until clean). Room is left for batch 12's Part C (positions).

### Ticket control
| Item | Value |
|---|---|
| State | Part A: SPEC, refined; READY only when Claude Web marks it in a batch. Part B: BLOCKED until S4-11 and the owner's authorisation of the testnet run |
| GitHub | #70 (closes with Part B) |
| Requirements | FR-19, FR-09, NFR-06, CLAUDE.md reconciliation rule |
| Prerequisites | S4-10 (#68, PR #219) merged; S4-07a (DONE, `halt.set`). Part B: S4-11 (#69) and the owner's written authorisation of the induced-difference testnet run |

**Business outcome.** Our picture of each account's money and orders is checked against the exchange at start, every minute and on every fill, and any difference we cannot explain halts the account.

**Part A scope.**
1. Balances per asset, open orders by client id, and fills since the last run; on start (before the first entry is allowed), every 60 s and on fill events.
2. `reconciliation_runs` (per account, with the diff) and `v_order_trace` (order → approval → request → strategy config version → model version, nullable).
3. Explainable differences per ADR-011 (in flight; fee-asset rounding within a tolerance) are logged; anything else raises L2 through `halt.set` with a critical `risk_events` row.
4. Start-up blocks entries until the run is clean.
5. New per-account tables join the RBAC probes and the cross-account database test in the same PR (TD-08, #141).
6. Reconcile and submit never race (S4-10's R5 lock, `lifecycle.account_lock`).

**Part B scope (BLOCKED).** Stop-presence classification and the induced-difference testnet run, unrun until the owner authorises it. **Part C (batch 12):** positions.

**Out of scope.** Ledger postings (S4-13); placing orders of any kind.

**Files likely affected (hypotheses).** `risk/src/riskengine/reconciler/*.py` or `engine/execution/` (decided against the code), a new migration (next free number), `db/tests/`, `docs/architecture/RISK_ENGINE_ARCHITECTURE.md`, `DATABASE_ARCHITECTURE.md`.

**API and data contracts.** `reconciliation_runs` and `v_order_trace`, forced RLS, write paths through `SECURITY DEFINER` functions as in 0017. A migration that changes RLS, grants or roles makes the PR critical (it is critical anyway: risk logic).

**Security and financial impact.** Critical. An unknown order is treated as a possible compromise: halt.

**Failure modes.** Exchange unreachable: the run is recorded as incomplete, entries stay blocked at start-up, no L2 on silence alone (S6-04 covers that). Database unavailable: no entry. A difference within tolerance: logged only.

**Implementation steps.** Comparison functions (pure); run records; the trace view; the scheduler hooks; tests; docs.

**Tests.** Fixture scenarios: clean; in flight; fee rounding; unknown order (L2); missing balance (L2); restart mid-order; the trace query's known answer; cross-account and RBAC probes.

**Test commands.** `uv run --locked pytest db/tests risk/tests engine/tests` (CI, with the database).

**Acceptance criteria (Part A).** Each scenario gives the expected classification; start-up blocks entries until clean; the new tables are in the RBAC probes and the cross-account test; CI green; risk coverage ≥ 80%.

**Evidence.** CI run link; the scenario table.

**Documentation.** RISK_ENGINE_ARCHITECTURE, DATABASE_ARCHITECTURE, the progress register.

**Rollback.** Revert; the migration's downgrade drops the new objects only.

**Owner approvals.** Part A: the owner's "merge N" (critical). Part B: written authorisation of the testnet run.

**Definition of done.** The general DoD; #70 closes with Part B.
