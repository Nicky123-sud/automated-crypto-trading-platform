# [TD-58] Split the quality check so that its tests run side by side

| Field | Value |
|---|---|
| ID | TD-58 |
| Phase | 2: Backend and owner dashboard |
| State | **READY** (Claude Web, 25 Dec 2026, in #387) |
| GitHub | #387 |
| Labels | `priority:high`, `type:feature`, `area:infra` |
| Depends on | None |
| Requirements | NFR-03 |

## Objective
The `quality` check finishes well inside its 15-minute limit, with every test and coverage gate it has today.

## Business justification
A pull request must be current with `main`, so merges happen one after another and each waits for this check. When it is stopped at its limit, the merge waits for a second full run.

## Background
The job runs lint, types and five test suites one after another. VERIFIED on 25 Dec 2026: on PR #385 the job needed about 13 and a half minutes (19:08 to 19:21 UTC): general tests 4:15, backtest 1:46, risk service 2:26, ledger 0:06, API 3:59. On PR #368 a slower machine was stopped at 15 minutes with no failed test (reported by the dashboard thread).

## Detailed instructions
1. Move the API suite to a job of its own, with the database and Redis.
2. Move the backtest and risk service suites to a job of their own, with the database.
3. Keep lint, format, types, the float check, the general suite, the ledger suite and the lock-file check in `quality`, with its name unchanged.
4. `governance-checks` (the required check) needs both new jobs, so a failure or a skip in either still blocks the merge.
5. Every command, coverage gate and environment value stays as it is, character for character. The 15-minute limits stay.

## Scope
**In:** `.github/workflows/ci.yml` and the documents that name its jobs. **Out:** raising a limit; changing, dropping or selecting tests; caching; the ruleset; workflow permissions.

## Files or components
`.github/workflows/ci.yml`, `docs/development/CI_CD_STRATEGY.md`, `docs/quality/DEFINITION_OF_DONE.md`.

## Security considerations
No new permission, secret or action. The same pinned images and actions.

## Testing requirements
- Compare the list of test and check commands before and after: equal.
- The PR's own CI run: the test counts of each suite equal those of `main`; the time of each job.

## Acceptance criteria
- [ ] Every command and coverage gate of the old job runs in one of the three jobs, unchanged.
- [ ] `governance-checks` fails if either new job fails or is skipped.
- [ ] No job of the three needs more than 10 minutes in the PR's run.

## Definition of done
`docs/quality/DEFINITION_OF_DONE.md`.

## Documentation updates
CI_CD_STRATEGY, DEFINITION_OF_DONE, the backlog, the progress register.

## Deliverables
The workflow change with the comparison in the PR.

## Pull request requirements
Its own PR. Critical (CI workflow): the owner's "merge N".

## Risks and rollback
Two more jobs per run; if the account's machines are all busy, one may wait in the queue. Rollback: revert.

## Owner approvals
The owner's "merge N".
