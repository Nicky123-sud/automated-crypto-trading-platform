# [TD-63] Run the pictures and accessibility checks as their own part of the browser check

| Field | Value |
|---|---|
| ID | TD-63 |
| Phase | 2: Backend and owner dashboard |
| State | **IN REVIEW** (asked for by Claude Web on 27 Dec 2026; built, waits for the owner's "merge N") |
| GitHub | #437 |
| Labels | `priority:medium`, `type:feature`, `area:infra` |
| Depends on | TD-59 (#396), done |
| Requirements | NFR-03, A43 |

## Objective
The slowest part of the browser check (`e2e`) stays well inside its 30-minute limit while more screens arrive, with every test it has today.

## Business justification
Each pull request waits for the slowest part. A part that is stopped at its limit costs a second full run.

## Background
VERIFIED on 27 Dec 2026 in the CI run of PR #436 at `9ea0569`. The times are those of the `Playwright` step and what it ran:

| Part | Step | Of which |
|---|---|---|
| `chromium` | 1,163 s | 390 s pictures and accessibility (`matrix`, 127 tests); 704 s ordinary tests; 56 s sign-out |
| `chromium-keys-3-of-3` | 721 s | two files with security keys |
| `firefox` | 706 s | ordinary tests |
| `chromium-keys-2-of-3` | 627 s | |
| `chromium-keys-1-of-3` | 428 s | |

The pictures and accessibility checks grow with each new page. They ask the API nothing, so they do not wait for sign-in codes and share nothing with the other tests. Each part also spends about 2 minutes on its own system and browsers (112 s in the `chromium` part).

## Detailed instructions
1. A sixth part, `matrix`, runs the project of that name. The `chromium` part no longer does.
2. It holds the `sign-in` set-up like every part, so the rule of `check-e2e-parts.mjs` stays the same without an exception.
3. `check-e2e-parts.mjs` reads the part from `ci.yml`, so it covers the new part without a change.

## What it costs and saves
| | Before | After (INFERRED from the times above) |
|---|---|---|
| Slowest `Playwright` step | 1,163 s | about 775 s |
| Runners at the same time | 5 | 6 |
| Total runner time per run | | about 2 minutes more (start of the sixth part) |

Considered: adding these checks to `chromium-keys-1-of-3`, today the shortest part, costs no extra runner. Not chosen: the key files are dealt out by name, so the next one (the emergency stop, #87) moves the two longest files into that part, and it would come close to the limit.

## Scope
**In:** `.github/workflows/ci.yml` (one name in a list), `web/playwright.config.ts`, documents. **Out:** any time limit or sign-in limit; dropping, skipping or shortening a test; the ruleset; workflow permissions; how key files are dealt out.

## Files or components
`.github/workflows/ci.yml`, `web/playwright.config.ts`, `docs/development/CI_CD_STRATEGY.md`, `docs/development/BROWSER_TESTS.md`.

## Security considerations
No new permission, secret or action. The seed still refuses to run outside GitHub CI, and the API's limits stay as they are.

## Testing requirements
- `check-e2e-parts.mjs` lists the same tests in the parts as in the unsplit run, and fails when the new part is missing.
- The pull request's own CI run: the time of each part.

## Acceptance criteria
- [ ] Every browser test runs in exactly one part, in the same browsers as before.
- [ ] `governance-checks` needs the new part like the others.
- [ ] The `chromium` part's `Playwright` step takes less than 15 minutes in the pull request's run.

## Definition of done
`docs/quality/DEFINITION_OF_DONE.md`.

## Documentation updates
CI_CD_STRATEGY, BROWSER_TESTS, the backlog, the progress register.

## Deliverables
The workflow change, with the comparison of the test lists and the measured times in the pull request.

## Pull request requirements
Its own PR. Critical (CI workflow): the owner's "merge N".

## Risks and rollback
A sixth job may wait in the queue when several pull requests run at once. Rollback: revert.

## Owner approvals
The owner's "merge N".
