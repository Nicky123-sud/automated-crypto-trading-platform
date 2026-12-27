# [S7-02] Long-running reliability and chaos suite

| Field | Value |
|---|---|
| ID | S7-02 |
| Phase | 7: System validation |
| State | Part A (local) **APPROVED** by the owner, 24 Dec 2026 (A69, request "D4"), marked READY 27 Dec 2026. The scripts and their safeguards are **IN REVIEW**; C1 and C2 passed a **trial** in the cloud workspace (27 Dec 2026, allowed once by the owner); the run that counts, on the owner's computer, is still **NOT RUN**. The rest is SPEC and waits for Phase 6 |
| GitHub | #94 (published 3 Dec 2026 on the owner's instruction, A25; label `status:not-authorised`) |
| Labels | `priority:critical`, `type:testing`, `area:infrastructure` |
| Depends on | Phase 6 complete |
| Requirements | NFR-01, NFR-05; owner directive (failure simulation, recovery and restart testing) |

## Objective
Inject each failure into the deployed dry-run stack and the local stack, and verify the expected safe outcome and recovery.

## Business justification
The blueprint's compliance table requires stale prices, partial fills and restarts to be tested in a chaos suite.

## Technical requirements
`tests/chaos/`, one scenario per file, each with its expected outcome:

| Scenario | Expected outcome |
|---|---|
| Kill the engine | Watchdog: L2 within 2 min |
| Kill the risk service | Entries refused; exits OK |
| Restart the database | Halt persists; reconciliation clean on resume |
| Redis down | Prices stale; L1 |
| Network partition to the exchange | Backoff; L1; stops remain |
| Clock skew 5 s | NTP alarm; staleness logic correct |
| Disk 95% | Alarm; no data corruption |
| Restart mid-order | Exactly one order after reconciliation |
| Deploy during an open position | Position and stop intact |

A 7-day soak test on the cloud stack reports memory, CPU and error rates.

## Implementation scope
**In:** scenarios, runner, report.
**Out:** none.

## Files or components
`tests/chaos/*.py`, `docs/reports/TEST_REPORTS/phase-07-chaos.md`.

## Dependencies
Phase 6.

## Security considerations
Testnet and dry-run only.

## Testing requirements
This issue is tests.

## Acceptance criteria
Every scenario meets its expected outcome, or is reported as a failure with an issue filed.

## Definition of done
Global definition of done.

## Documentation updates
[TESTING_STRATEGY.md](../../../development/TESTING_STRATEGY.md), runbooks updated with lessons learned.

## Pull request expectations
Branch `test/<issue>-chaos`.

## Risks and rollback
Run destructive scenarios against the cloud stack only in a maintenance window agreed with the owner.

## Part A: local scenarios (approved, A69; tests only)
| # | Scenario | Pass condition |
|---|---|---|
| C1 | Restart PostgreSQL while a platform halt is set | The halt is still set, a signed test approval request is refused for the halt, and nothing cleared it |
| C2 | Stop Redis for 60 seconds, then start it | Prices read unavailable or stale, never an old price as live; auth routes fail closed and recover |

C3 (stop the risk service during a dry-run entry) needs its own approval.

**Safeguards, each tested to refuse:** its own compose project and throwaway volumes, never the owner's normal data; refuses to start if any exchange key variable is set or a host is not local; `dry_run: true` checked before and after; never in CI; asks for a typed "yes" and runs only on the owner's machine. No cloud resource and no cost.

**How it is built:** `tests/chaos/chaos_stack.py` holds the throwaway stack and the safeguards, `c1_database_restart.py` and `c2_redis_outage.py` one scenario each. C1 does a normal restart and a crash, and also waits for a clean comparison of the practice books. Neither scenario places or needs an order. The safeguard tests (`engine/tests/test_chaos_safeguards.py`) run in CI with a fake `docker`, and show that each scenario fails when the platform misbehaves. Results: [phase-07-chaos.md](../../../reports/TEST_REPORTS/phase-07-chaos.md).
