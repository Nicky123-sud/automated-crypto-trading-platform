# [TD-28] Deterministic lockout tests: one clock for rows and requests

| Field | Value |
|---|---|
| ID | TD-28 |
| Phase | 2 (test reliability). Batch 10, Track C1 |
| State | READY (batch 10, named by the owner in the prompt refreshed by Claude Web on 10 Dec 2026); filed in step 0 |
| GitHub | #232 (published 11 Dec 2026 with `publish_phase_issues.sh`, batch 10 step 0) |
| Labels | `priority:medium`, `type:testing`, `area:backend` |
| Depends on | S2-03 (DONE, the login throttle), TD-03 (#127, the per-pair delay) |
| Requirements | NFR-03 (security controls verifiably tested), TESTING_STRATEGY (no flaky tests) |

## Business outcome
The tests that prove "no lockout, a growing per-pair delay capped at one hour" pass or fail for a reason, never by chance. A red CI run then always means a real regression in the login throttle.

## Scope
1. `api/tests/auth/test_no_lockout.py` failed once on a docs-only PR (#224, around midnight UTC: `assert 240 <= 60` in `test_the_pair_delay_grows_and_caps_at_one_hour`) and passed on the rerun.
2. **Cause (INFERRED, to verify first):** the test writes its failure rows with the database `now()`, while the requests use the fake clock, advanced 61 s per login. Any offset between the two clocks inflates `Retry-After`.
3. Fix in the tests only: rows written relative to the clock the throttle reads; one attacker address per test, so tests cannot share rows. The bounds stay unchanged (never widen the 60 s bound or the one-hour cap).

## Out of scope
Any change to the throttle code (`api/src/tradeapi/auth/`). If the cause turns out to be in the throttle itself, stop: that is a separate critical PR (auth).

## Prerequisites
None beyond the merged S2-03 and TD-03 code.

## Files likely affected (hypotheses until verified)
`api/tests/auth/test_no_lockout.py`; perhaps a shared clock fixture in `api/tests/conftest.py`; `docs/development/TESTING_STRATEGY.md`.

## API and data contracts
None.

## Security and financial impact
None on behaviour: tests only. It strengthens the evidence for an auth control.

## Failure modes
- The fix hides a real throttle bug: prevented by keeping every bound unchanged and by the 50-run check.
- The clocks still differ under load: rows and requests must read one clock, so no wall-clock offset can enter.

## Implementation steps
1. Reproduce: run the test in a loop and record the failure rate and the offending values.
2. Confirm or refute the inferred cause from the code; record the finding in the PR.
3. Change the test's row writes and addresses; no bound changes.
4. Run the file 50 times in a row locally.

## Migration and backward compatibility
None.

## Tests
The existing assertions, unchanged in meaning; at most a new helper that writes rows at a given fake-clock time.

## Test commands
`uv run --locked pytest api/tests/auth/test_no_lockout.py -q` (with the database, as in CI), repeated 50 times in a loop; the full `api/tests` once.

## Acceptance criteria
- The file passes **50 consecutive runs** locally (the count quoted in the PR).
- No bound is widened; the throttle code is unchanged (diff limited to tests and docs).
- CI green.

## Evidence
The loop's output (50 of 50), the CI run link, and the diff showing tests only.

## Documentation
`docs/development/TESTING_STRATEGY.md` (one clock for time-dependent tests); the progress register.

## Rollback
Revert the PR.

## Owner approvals
Before starting: the batch 10 prompt. Before merging: the owner's "merge N" (non-critical: tests only; critical if the throttle code changes, which this ticket does not allow).

## Definition of done
The general DoD, plus the 50-run count.
