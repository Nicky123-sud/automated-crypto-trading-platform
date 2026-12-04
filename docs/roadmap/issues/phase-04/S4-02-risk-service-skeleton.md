# [S4-02] Risk service skeleton and approval contract (fail closed)

| Field | Value |
|---|---|
| ID | S4-02 |
| Phase | 4: Risk and execution |
| State | NOT AUTHORISED, SPEC: its phase needs the owner's written approval, and Claude Web refines it to the full ticket standard before it can be READY (docs/EXECUTION_PROTOCOL.md, sections 2 and 6) |
| GitHub | #60 (published 3 Dec 2026 on the owner's instruction, A25; label `status:not-authorised`) |
| Labels | `priority:critical`, `type:feature`, `area:risk` |
| Depends on | S4-01; S2-01 patterns |
| Requirements | ADR-003 (P5), FR-21, NFR-02, NFR-06 |

## Objective
Create the separate `risk/` service with its own database role, a versioned approval contract and persisted approval records. Any internal error answers "refuse".

## Business justification
ADR-003: a separate service cannot be changed by editing a strategy, can be tested in isolation, and turns its own outage into "no new trades" rather than "unchecked trades".

## Technical requirements
- `risk/` is a uv workspace member (package `riskengine`), FastAPI, internal network only (compose network; no host port in production).
- Contract `riskengine.contracts.v1`:
  - `ApprovalRequest{request_id, strategy, config_version, symbol, side:"buy", entry_price, stop_price, signal_ts}`;
  - `ApprovalResponse{decision:"approve"|"refuse", quantity?, client_order_id?, reasons[], risk_amount?, approval_id}`.
  - Decimal strings throughout.
- `POST /v1/approvals`: in this issue the decision is computed by a placeholder pipeline that **refuses everything** with reason `not_implemented`. The real checks arrive in S4-03..S4-06; this issue proves the plumbing and the fail-closed path.
- Every request and decision is persisted to `risk_approvals` (migration 0005, first part).
- The `risk_app` role: INSERT and SELECT on `risk_approvals` and `risk_events`; set-only on `halt_state`.
- A latency histogram is logged; p99 must stay well under 1 s locally.

## Implementation scope
**In:** service, contract, persistence, refuse-all pipeline, Dockerfile, compose.
**Out:** checks (later issues), Freqtrade client (S4-09).

## Files or components
`risk/pyproject.toml`, `risk/src/riskengine/{app,contracts,pipeline,store}.py`, `db/migrations/versions/0005_risk.py`, `risk/tests/`, `infra/compose/compose.yaml`.

## Dependencies
S4-01.

## Security considerations
No exchange key of any kind in this service at this stage. An input validation failure is a refusal, never an exception that could be misread upstream.

## Testing requirements
- Contract validation (malformed, float values, unknown symbol, sell side are all refused).
- Persistence.
- Pipeline exception leads to a refusal.
- Coverage ≥ 80%, with a 95% target on calculations.

## Acceptance criteria
- Every request gets a persisted decision.
- Every error path refuses.
- The service is healthy in the stack.

## Definition of done
Global definition of done.

## Documentation updates
[RISK_ENGINE_ARCHITECTURE.md](../../../architecture/RISK_ENGINE_ARCHITECTURE.md), `DATABASE_ARCHITECTURE.md`.

## Pull request expectations
Branch `feat/<issue>-risk-service`; security-critical.

## Risks and rollback
Low, because it refuses everything by design. Rollback: revert, with a tested migration downgrade.
