# [S6-06] Watchdog service in the separate account

| Field | Value |
|---|---|
| ID | S6-06 |
| Phase | 6: Paper trading and operational monitoring |
| State | NOT AUTHORISED, SPEC: its phase needs the owner's written approval, and Claude Web refines it to the full ticket standard before it can be READY (docs/EXECUTION_PROTOCOL.md, sections 2 and 6) |
| GitHub | #88 (published 3 Dec 2026 on the owner's instruction, A25; label `status:not-authorised`) |
| Labels | `priority:critical`, `type:feature`, `area:infrastructure`, `type:security` |
| Depends on | S6-01 (watchdog account), S6-02; owner creates a **read-only** testnet key for the watchdog |
| Requirements | NEW-1, ADR-004, P6 |

## Objective
An independent monitor, a scheduled Lambda in the watchdog AWS account, that computes the system's state from the exchange and the engine's public signals, not from our database, and detects anomalies.

## Business justification
The in-stack checks fail together with the stack. The watchdog catches a hung engine, a dead server, or an engine whose picture of equity is wrong.

## Technical requirements
- `watchdog/` package: its own minimal dependencies; Python 3.12; runs every 60 s.
- Inputs:
  - its own read-only exchange key (checked with `tradecore.keycheck`; anything more than read is refused);
  - the engine heartbeat endpoint;
  - the public price feed timestamp;
  - a read-only replica view of `risk_approvals` (or a signed export), for the approval-record check.
- Detections:
  - silent engine (> 2 min);
  - stale prices (> 30 s);
  - loss rate abnormal;
  - equity within x% of the floor or below it;
  - order error burst;
  - an open order with no matching approval record;
  - exchange balance differs from the ledger.
- Findings go to `watchdog_findings` (in the watchdog account, its own store) and drive actions through S6-07.

## Implementation scope
**In:** detectors, inputs, scheduling, Terraform for the watchdog account.
**Out:** actions (S6-07).

## Files or components
`watchdog/**`, `infra/terraform/modules/watchdog-account/` (extended), tests.

## Dependencies
S6-01, S6-02.

## Security considerations
- The watchdog key is read-only (ADR-004). There is no trading code in `watchdog/`, enforced by an import test: no order-creation functions are reachable.
- The watchdog account is separate, so its compromise cannot touch the platform account beyond the narrow stop role.

## Testing requirements
- Detector unit tests on recorded scenarios.
- An import-guard test.
- A keycheck refusal test with a trade-capable key.

## Acceptance criteria
Every detection is tested. The watchdog cannot place orders (structural and permission tests).

## Definition of done
Global definition of done.

## Documentation updates
ADR-004 notes, `docs/operations/WATCHDOG_RUNBOOK.md` (S6-10).

## Pull request expectations
Branch `feat/<issue>-watchdog`; security-critical; the owner merges (it costs money).

## Risks and rollback
A watchdog false positive halts the system, which is the safe failure.
