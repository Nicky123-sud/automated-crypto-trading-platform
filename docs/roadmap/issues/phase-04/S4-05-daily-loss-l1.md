# [S4-05] Daily loss limit and L1 pause

| Field | Value |
|---|---|
| ID | S4-05 |
| Phase | 4: Risk and execution |
| State | NOT AUTHORISED, SPEC: its phase needs the owner's written approval, and Claude Web refines it to the full ticket standard before it can be READY (docs/EXECUTION_PROTOCOL.md, sections 2 and 6) |
| GitHub | #63 (published 3 Dec 2026 on the owner's instruction, A25; label `status:not-authorised`) |
| Labels | `priority:critical`, `type:feature`, `area:risk` |
| Depends on | S4-03, S4-04; O12 |
| Requirements | FR-22 (2%, A5), ADR-007 L1 |

## Objective
When the loss since the start-of-day snapshot reaches 2% of start-of-day equity, pause new entries (L1) until the next reset. Exits continue.

## Business justification
The approved daily loss limit (A5) is a primary capital control.

## Technical requirements
- `daily_loss = (sod_equity − current_equity) / sod_equity`, Decimal. At ≥ `daily_loss_limit` (0.02, ceiling-guarded): write a `risk_events` critical event, set L1 (a pause flag, not the persistent L2 halt), and refuse every entry with reason `daily_loss_limit`.
- Automatic clear at the next reset time (O12; default 00:00 UTC). The clear is logged.
- Unknown equity counts as breached (fail closed).

## Implementation scope
**In:** computation, L1 state, auto-clear, events.
**Out:** alert delivery (S6-04); events are written now.

## Files or components
`risk/src/riskengine/limits/daily_loss.py`, tests.

## Dependencies
S4-03, S4-04.

## Security considerations
The limit is read through the ceiling guard; there is no API to raise it.

## Testing requirements
- Boundary tests at 1.99%, 2.00% and 2.01% (2.00% triggers).
- The reset boundary with a frozen clock.
- Unknown equity triggers the pause.
- An exit request is never refused because of L1.

## Acceptance criteria
The boundary tests pass, and the pause persists across a risk-service restart until the reset.

## Definition of done
Global definition of done.

## Documentation updates
`RISK_ENGINE_ARCHITECTURE.md`.

## Pull request expectations
Branch `feat/<issue>-daily-loss`; security-critical.

## Risks and rollback
Intraday gaps can make a loss exceed 2% before the check; this is documented as a known limitation. Rollback: revert.
