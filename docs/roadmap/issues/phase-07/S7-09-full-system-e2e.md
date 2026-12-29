# [S7-09] Full-system end-to-end test: from signal to dashboard in one run

| Field | Value |
|---|---|
| ID | S7-09 |
| Phase | 7: System validation |
| State | Part A (practice) **DONE** (PR #398, `906f04c`); Part B (orders filled in parts, refusals, recovery, on practice accounts in the cloud) **DONE** (PR #432, `03c466b`); Part C (the owner's Windows computer) **IN REVIEW**, marked READY by Claude Web on 27 Dec 2026; the testnet cases **SPEC**, filed 24 Dec 2026 (owner's completion directive) |
| GitHub | #335 (filed 24 Dec 2026 on the owner's completion directive) |
| Labels | `priority:critical`, `type:testing`, `area:trading`, `area:risk` |
| Depends on | TD-40 (#321), S4-21 (#326), S4-22 (#327), S4-23 (#328), S2-11 (#45). Testnet cases also S4-24 (#329) and S4-11 (#69) |
| Requirements | Owner directive, 24 Dec 2026 (section 5) |

## Objective
One automated run starts every service and proves that a signal becomes a correctly sized, recorded, reconciled and displayed trade, and that unsafe ones are refused.

## Business justification
Each part is tested alone. Nothing proves that they work together.

## Background
At `c2bd319` the CI stack job starts the services and checks health, sign-in, refusals and halts. No test follows a trade through the system.

## Detailed instructions
1. Use recorded prices, a scripted test-only strategy and test-only thresholds that production cannot load.
2. Follow one trade: signal, approval, order, partial and full fill, stop, exit, ledger, dashboard.
3. Refusals: over 0.5% risk, at the 2% daily loss, at the 10% floor, over the exposure caps, stale price, halted, duplicate request.
4. Recovery: stop each service at each step and check that records stay consistent and no order is doubled.
5. Compare every dashboard number with the database and the simulated venue.

## Part C: the whole practice run on the owner's Windows computer (READY, 27 Dec 2026)
The owner starts it with one command and gets a plain result they can hand back.
1. One subcommand of `afrikafx.cmd`, on a throwaway stack with its own names, ports and volumes, so that it can never touch the owner's running AfrikaFX, database or `.env`. It refuses clearly when Docker is off or the disk is too full.
2. It runs the normal run, and with a flag the recovery and refusals runs. No exchange key, no testnet or live host, simulated only.
3. At the end: pass or fail per step, how long it took, and a small result file without personal data, addresses or balances of the owner's, which may be committed as evidence. It removes everything it started, also after a failure or Ctrl+C.
4. Tests on the Windows runner for what does not need Linux containers (paths, arguments, refusals, clean-up decisions), and the real run through the same command on Linux in CI, replacing the direct call so that no job is added.
5. The guide says in a few lines what to type and what to expect. "Seen on Windows" stays NOT VERIFIED until the owner has run it.
6. The programs cannot run on Windows outside a container, so they run inside one and are not ported. It has no network that reaches out, and a check that tries it must fail the run. It runs as a normal user, restricted like the other services, and gets no Docker socket: it may only ask the tool in fixed words to stop, kill or start the bot or the throwaway database, which the tool finds by the id it was given.

## Implementation scope
**In:** the steps above, their tests and documentation.
**Out:** Orders on a real venue in CI, claims about profit. Any live mode, production credential or host, real money, risk-limit change or cloud spend.

## Files or components (hypotheses until refined)
New `tests/e2e/`, `.github/workflows/ci.yml`

## Dependencies
TD-40 (#321), S4-21 (#326), S4-22 (#327), S4-23 (#328), S2-11 (#45). Testnet cases also S4-24 (#329) and S4-11 (#69)

## Security considerations
The test strategy and thresholds must be impossible to load outside the test; a test proves it.

## Testing requirements
- The scenarios above. Each safety check is mutated once to prove that the run fails.

## Acceptance criteria
- [ ] The whole run is green in CI and on the owner's machine from one command.
- [ ] Every scenario has a recorded result.
- [ ] No skipped scenario is reported as passed.

## Definition of done
The general definition of done (`docs/quality/DEFINITION_OF_DONE.md`), with evidence from real runs and a progress register entry.

## Documentation updates
TESTING_STRATEGY.

## Deliverables
Test suite, CI job, evidence report.

## Pull request expectations
One draft PR on its own branch from the template, split if it cannot be reviewed in detail. It waits for the owner's "merge N" (A47).

## Risks and rollback
A slow or flaky run. Split by scenario; never weaken a check.

## Owner approvals
Critical: a draft PR with evidence, individual review and the owner's "merge N". It changes a CI workflow. Filing this issue authorises nothing (A25).
