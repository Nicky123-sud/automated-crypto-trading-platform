# Phase 7 chaos suite: results

One row per run of a scenario. A run that was refused or could not be prepared is not a result. The rest of [S7-02](../../roadmap/issues/phase-07/S7-02-chaos-suite.md) waits for Phase 6.

| Scenario | Expected outcome | Result | Date, commit and output |
|---|---|---|---|
| C1 database restart while a platform halt is set | Same halt afterwards, entries refused for it, nothing cleared it, the books are compared again and clean | **NOT RUN** | |
| C2 Redis stopped for 60 seconds | No price shown as live, signing in refused, both back without a manual step | **NOT RUN** | |

How to run them: [LOCAL_STACK_RUNBOOK.md](../../operations/LOCAL_STACK_RUNBOOK.md), "Chaos scenarios".

## Trial in the cloud workspace, 27 Dec 2026

**This is a trial, not the result.** The owner allowed it once for these two scenarios (27 Dec 2026, 19:36 UTC, card: "Yes, as a trial run"; "The run that counts stays on your computer"). The rows above therefore stay NOT RUN. Scripts at `9ba5de8`, unchanged; throwaway stack, simulated money, no exchange key. Both ended with `PASSED` on the first try, and the stack was removed.

| | C1 | C2 |
|---|---|---|
| Time (UTC) | 19:38:57 to 19:41:30 | 19:41:40 to 19:43:19 |
| What was cut | PostgreSQL: stopped once, killed once | Redis: stopped for 60 seconds |
| What stopped | Entries: the request made while the database was away was not approved, both times | Sign-in answered 503 and no price was live, in all 19 looks |
| When it came back | Database about 6 seconds after each stop. The books were compared again, clean, 52 and 57 seconds after that | Sign-in within a second of Redis, live prices from Binance 4 seconds later |
| Halts and records | The halt was the same row after both, nothing cleared it, and entries were refused for it. Without the halt the refusal no longer named it | Not part of C2 |
| Unexpected | Nothing | The price feed writes one warning for every price it cannot store, several within a hundredth of a second. The log is limited to 50 MB, so this is noise and no risk |

What was different from the owner's computer:
- `CLAUDE_CODE_REMOTE` was unset for the two commands. The refusal in the code was not changed. A small program typed the "yes" at a terminal, on the owner's permission.
- The four images were built beforehand from the same Dockerfiles, with this workspace's network certificate added, and the script's own build step was skipped.
- The bot could not reach Binance from here. So `dry_run: true` was read from the running container's settings, before and after, and not from the bot's own answer.
