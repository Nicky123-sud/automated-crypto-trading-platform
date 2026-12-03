# [S6-07] Watchdog halt path and escalation

| Field | Value |
|---|---|
| ID | S6-07 |
| Phase | 6: Paper trading and operational monitoring |
| State | NOT AUTHORISED, SPEC: its phase needs the owner's written approval, and Claude Web refines it to the full ticket standard before it can be READY (docs/EXECUTION_PROTOCOL.md, sections 2 and 6) |
| GitHub | #89 (published 3 Dec 2026 on the owner's instruction, A25; label `status:not-authorised`) |
| Labels | `priority:critical`, `type:security`, `area:infrastructure` |
| Depends on | S6-06, S4-07 |
| Requirements | NEW-1, ADR-004 |

## Objective
When the watchdog detects an anomaly it halts the system through our own paths, in order, and alerts the owner on its own channel. It never places or increases a position.

## Business justification
On Binance a cancel-only key is not possible (ADR-004), so the watchdog's authority is the halt, not exchange orders.

## Technical requirements
Escalation order, each step confirmed before the next:
1. `POST /halt` (L2) to the API, authenticated with a dedicated watchdog credential that can *only* set a halt.
2. Engine stop endpoint.
3. As a last resort, the narrowly scoped cross-account role from S1-12, which can only update or describe the engine ECS service (or stop the instance's engine unit), to stop the engine.
4. Independent alerts via SNS in the watchdog account (email and SMS) telling the owner to cancel orders in the exchange app per the runbook.

Every action is recorded in `watchdog_findings`.

## Implementation scope
**In:** halt client, stop role usage, independent alerting.
**Out:** exchange order cancels (not possible on Binance; ADR-004).

## Files or components
`watchdog/actions.py`, `api/src/tradeapi/halt/watchdog_auth.py`, `infra/terraform/modules/*` (role and SNS).

## Dependencies
S6-06, S4-07.

## Security considerations
- The watchdog credential can set a halt but never clear it (matrix and database tests).
- The cross-account role cannot read secrets or data.

## Testing requirements
- The watchdog credential cannot clear a halt or call any other endpoint (matrix).
- IAM simulation of the stop role.
- Integration: an anomaly leads to a halt, then an alert.

## Acceptance criteria
Each escalation step works in isolation, and the full path works end to end (S6-08 drills).

## Definition of done
Global definition of done.

## Documentation updates
ADR-004, the watchdog runbook.

## Pull request expectations
Branch `feat/<issue>-watchdog-actions`; security-critical.

## Risks and rollback
A watchdog false positive halts the system, which is the safe failure.
