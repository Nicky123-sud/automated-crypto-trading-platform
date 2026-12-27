# Phase 7 chaos suite: results

One row per run of a scenario. A run that was refused or could not be prepared is not a result. The rest of [S7-02](../../roadmap/issues/phase-07/S7-02-chaos-suite.md) waits for Phase 6.

| Scenario | Expected outcome | Result | Date, commit and output |
|---|---|---|---|
| C1 database restart while a platform halt is set | Same halt afterwards, entries refused for it, nothing cleared it, the books are compared again and clean | **NOT RUN** | |
| C2 Redis stopped for 60 seconds | No price shown as live, signing in refused, both back without a manual step | **NOT RUN** | |

How to run them: [LOCAL_STACK_RUNBOOK.md](../../operations/LOCAL_STACK_RUNBOOK.md), "Chaos scenarios".
