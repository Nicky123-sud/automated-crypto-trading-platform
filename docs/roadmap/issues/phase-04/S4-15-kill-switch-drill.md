# [S4-15] Kill-switch drill on testnet

| Field | Value |
|---|---|
| ID | S4-15 |
| Phase | 4: Risk and execution |
| State | NOT AUTHORISED, SPEC: its phase needs the owner's written approval, and Claude Web refines it to the full ticket standard before it can be READY (docs/EXECUTION_PROTOCOL.md, sections 2 and 6) |
| GitHub | #73 (published 3 Dec 2026 on the owner's instruction, A25; label `status:not-authorised`) |
| Labels | `priority:critical`, `type:testing`, `area:risk` |
| Depends on | S4-07, S4-08, S4-12; the owner's machine and testnet key; **explicit owner authorisation for the order-generating testnet runs (A21)** |
| Requirements | ADR-007 drill criteria, A7 (watchdog and kill-switch testing) |

## Objective
Run the kill-switch drill on the Binance spot testnet and record whether each pass criterion was met.

## Business justification
This is the phase's exit evidence. A kill switch that has never been fired is an assumption, not a control.

## Technical requirements
- A drill harness `python -m riskengine.drill --scenario {crash_feed,frozen_exchange,partial_fills,unfilled_limits}`:
  - opens small testnet positions through the normal approved path;
  - forces the trigger (simulated floor breach via a test C0);
  - measures timings.
- Each scenario is run 3 times.
- Pass criteria:
  - halt written within 5 s;
  - entry orders cancelled within 10 s;
  - O4 rule applied within 90 s;
  - first alert *event* emitted within 60 s (delivery is Phase 6);
  - halt survives a restart.
- Report `docs/reports/TEST_REPORTS/phase-04-kill-switch-drill.md`: timings per run and pass or fail per criterion, with no account identifiers.

## Implementation scope
**In:** harness, runs, report.
**Out:** alert delivery timing (S6-08 repeats the drill in the cloud).

## Files or components
`risk/src/riskengine/drill.py`, the report.

## Dependencies
S4-07, S4-08, S4-12; the owner runs it, because the testnet is blocked for CI.

## Security considerations
Testnet only; the harness refuses any non-testnet host. A test C0 is labelled as a test value.

## Testing requirements
The drill itself; plus a dry harness test against the simulated exchange in CI.

## Acceptance criteria
- Every criterion passes in all runs, or the failures are reported with their root cause and the issue stays open.
- A "frozen exchange" scenario that the testnet cannot simulate is run against the simulated exchange and labelled as such.

## Definition of done
Global definition of done; the report is reviewed by the owner.

## Documentation updates
The report, the progress register, and the Phase 4 completion report.

## Pull request expectations
Branch `test/<issue>-kill-switch-drill`.

## Risks and rollback
The testnet may be unavailable or behave unlike production. State this in the report.
