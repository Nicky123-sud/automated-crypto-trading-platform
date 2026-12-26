# [S4-15] Kill-switch drill on testnet

| Field | Value |
|---|---|
| ID | S4-15 |
| Phase | 4: Risk and execution |
| State | REFINED (8 Dec 2026, after A53). READY when the owner names it in the Claude Code prompt (A38), after S4-08; it runs on the owner's machine |
| GitHub | #73 (published 3 Dec 2026 on the owner's instruction, A25; label `status:not-authorised`) |
| Labels | `priority:critical`, `type:testing`, `area:risk` |
| Depends on | S4-07b, S4-08, S4-10, S4-11; S4-12 where merged (otherwise S4-08's reconcile step); the owner's machine and testnet key; A46 covers the testnet orders, and the owner starts each run |
| Requirements | ADR-007 drill criteria, A7 (watchdog and kill-switch testing) |

## Objective
Run the kill-switch drill on the Binance spot testnet and record whether each pass criterion was met.

## Business justification
This is the phase's exit evidence. A kill switch that has never been fired is an assumption, not a control.

## Ticket control (full standard, EXECUTION_PROTOCOL.md section 6)

Refined by Claude Web on 8 Dec 2026 after A53 (O4 = B). Branch `test/73-kill-switch-drill`. Critical (kill switch): the owner's "merge N". No migration, no new dependency. Files: `risk/src/riskengine/drill.py`, `risk/tests/`, `docs/reports/TEST_REPORTS/phase-04-kill-switch-drill.md`. Testnet only; the harness refuses any other host; never in CI; the owner supplies and holds the testnet key.

**Pass criteria changed by A53** (replace the criteria below where they differ): halt written within 5 s; entry orders cancelled and their final status verified within 10 s; every confirmed exchange stop still present after the drill (none cancelled by the kill switch); a deliberately removed stop is detected, alerted (first alert event within 60 s) and re-placed within the retry bound; **no market or limit sell is produced automatically** (a drill assertion); unknown-status and timeout scenarios end reconciled with no duplicate order; halt survives a restart. "O4 rule applied within 90 s" becomes "hold-and-alert state reached within 90 s". Scenarios: `crash_feed`, `frozen_exchange` (simulated exchange, labelled), `partial_fills`, `rejected_stop`, `missing_stop`, each three times. The owner-initiated Flatten is drilled once on testnet, with step-up.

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
- **Environment unverified (S2-16, #277):** while the environment is `unverified` (`riskengine.environment`), the drill includes one run in this state: entries are refused with `environment_unverified`, the exits and stops of the drill still work, no confirmed stop is cancelled automatically, and each action is recorded with the environment.

## Definition of done
Global definition of done; the report is reviewed by the owner.

## Documentation updates
The report, the progress register, and the Phase 4 completion report.

## Pull request expectations
Branch `test/<issue>-kill-switch-drill`.

## Risks and rollback
The testnet may be unavailable or behave unlike production. State this in the report.
