# [TD-59] Split the browser check so that its tests run side by side

| Field | Value |
|---|---|
| ID | TD-59 |
| Phase | 2: Backend and owner dashboard |
| State | **READY** by Claude Web, 25 Dec 2026, after #387 in dependency order |
| GitHub | #396 |
| Labels | `priority:high`, `type:feature`, `area:infra` |
| Depends on | #387 (same workflow file) |
| Requirements | NFR-03, A43 |

## Objective
The browser check (`e2e`) finishes well inside its 30-minute limit, with every browser test it has today.

## Business justification
Each pull request waits for this check, one after another. When it is stopped at its limit, the merge waits for a second full run.

## Background
VERIFIED on 25 Dec 2026: on PR #394 (admin view) the `Playwright` step took 16:26 and the job 18:30, on a limit of 30. Most of that time is waiting, not work: a new authenticator code is needed every 30 seconds, and the API allows 20 sign-in requests a minute from one address. The tests must keep both waits, because the limits are security controls.

INFERRED: six more screens bring browser tests with security keys or codes (password, invitations, forgotten password, exchange key, strategy approval, activity log). Those that need keys take two to five minutes each on a developer machine, so the job would reach the limit before all of them are merged.

## Detailed instructions
1. Run the job as parts side by side (a matrix). Each part starts its own stack and its own throwaway users, so each has its own sign-in limit and codes.
2. One simple split is by browser: Chromium without the security-key tests in one part, Firefox in another, and the security-key tests divided by file over further parts (changed on 25 Dec 2026: on PR #395 the job took 25.5 minutes, most of the growth from key tests). The `sign-in` and `logout` projects run in each part that needs them.
3. A test or a script proves that the parts together list exactly the tests of the unsplit run (`playwright test --list`).
4. `governance-checks` (the required check) needs every part, so a failure or a skip in one still blocks the merge.
5. Each part keeps its own report artifact, with its own name.
6. The job keeps the id `e2e`: `automerge_policy.py` looks for that name in the `needs` of `governance-checks`. One failing part does not stop the others (`fail-fast: false`).
7. The proof in step 3 runs in CI on every pull request, so a browser test added later cannot fall between the parts.

## Scope
**In:** `.github/workflows/ci.yml`, `web/playwright.config.ts` and the documents that name the job. **Out:** raising a time limit or a sign-in limit; dropping, skipping or shortening a test; the ruleset; workflow permissions.

## Files or components
`.github/workflows/ci.yml`, `web/playwright.config.ts`, `docs/development/CI_CD_STRATEGY.md`, `docs/development/BROWSER_TESTS.md`.

## Security considerations
No new permission, secret or action. The seed script still refuses to run outside GitHub CI. The API's limits stay as they are.

## Testing requirements
- The combined list of tests before and after is equal.
- The PR's own CI run: the number of tests and the time of each part.

## Acceptance criteria
- [ ] Every browser test of the old job runs in one of the parts, in the same browsers.
- [ ] `governance-checks` fails if any part fails or is skipped.
- [ ] No part needs more than 15 minutes in the PR's run.

## Definition of done
`docs/quality/DEFINITION_OF_DONE.md`.

## Documentation updates
CI_CD_STRATEGY, BROWSER_TESTS, the backlog, the progress register.

## Deliverables
The workflow change with the comparison of the test lists in the PR.

## Pull request requirements
Its own PR. Critical (CI workflow): the owner's "merge N".

## Risks and rollback
More jobs per run, so one may wait in the queue when many pull requests run at once. Rollback: revert.

## Owner approvals
The owner's "merge N".
