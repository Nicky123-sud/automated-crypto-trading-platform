# [S4-07] Persistent halt, L2, Owner-only clear

| Field | Value |
|---|---|
| ID | S4-07 |
| Phase | 4: Risk and execution |
| State | NOT AUTHORISED, SPEC: its phase needs the owner's written approval, and Claude Web refines it to the full ticket standard before it can be READY (docs/EXECUTION_PROTOCOL.md, sections 2 and 6) |
| GitHub | #65 (published 3 Dec 2026 on the owner's instruction, A25; label `status:not-authorised`) |
| Labels | `priority:critical`, `type:security`, `area:risk`, `area:backend` |
| Depends on | S4-02, S2-05, S2-06 |
| Requirements | NEW-7, FR-29 (persistence), ADR-007 L2 |

## Objective
Implement L2: on any L2 trigger, set the persistent halt (`halt_state`), cancel all open **entry** orders and keep exits and exchange stops. Only the Owner, with hardware-key step-up and an attached incident report, can clear it.

## Business justification
A halt that a restart, redeploy or bug can clear is not a halt. The schema already enforces "the app can set but not clear" (migration 0001); this issue adds the behaviour and the Owner path.

## Technical requirements
- `halt.set(level, reason, actor)` is idempotent and writes `halt_state`, `risk_events` and `audit_log`.
- L2 triggers wired in this issue:
  - API emergency stop (S6-05 adds the UI and Telegram);
  - reconciler "unexplained" difference (S4-12);
  - engine silent for 2 min (heartbeat; S6-04 adds alerting);
  - watchdog call (S6-07).
- On L2: cancel open entry orders via the execution client (S4-10); never cancel exchange stops or exit orders.
- Clear: `POST /api/v1/halt/clear` (Owner step-up) with `incident_report` (text and the ledger reconciliation run ID, which must be clean). It runs as the owner database role, not `trading_app`.
- The engine checks the halt before every entry and on start-up. A halted start-up runs with entries disabled.

## Implementation scope
**In:** halt service, L2 wiring, entry-order cancel, clear path.
**Out:** L3 ladder (S4-08).

## Files or components
`risk/src/riskengine/halt.py`, `api/src/tradeapi/halt/routes.py`, `engine/strategy_base.py` (halt check), tests.

## Dependencies
S4-02, S2-05, S2-06, S4-10 (cancel).

## Security considerations
- The database trigger blocks `trading_app` from clearing.
- The API requires Owner WebAuthn bound to the payload.
- An incident report is required.
- Every action is audited.

## Testing requirements
- The halt survives risk, engine, database and full-stack restarts (CI `stack` job).
- `trading_app` and `risk_app` cannot clear (database test).
- Admin cannot clear (matrix).
- L2 cancels entries but not stops (testnet integration).

## Acceptance criteria
All persistence and permission tests pass. A testnet run shows entry orders cancelled and stops intact.

## Definition of done
Global definition of done.

## Documentation updates
`RISK_ENGINE_ARCHITECTURE.md`, `docs/security/INCIDENT_RESPONSE.md` (clear procedure).

## Pull request expectations
Branch `feat/<issue>-persistent-halt`; security-critical.

## Risks and rollback
The owner is unavailable means the system stays halted, which is the safe state. Rollback: revert (the schema guard remains).
