# [TD-77] An old halt banner no longer stays on screen after a page change

| Field | Value |
|---|---|
| ID | TD-77 |
| Phase | 2: Backend and owner dashboard |
| State | **READY** (marked by Claude Web on 29 Dec 2026); built and reviewed, waits for the owner's "merge N" |
| GitHub | #475 |
| Labels | `priority:high`, `type:bug`, `area:frontend` |
| Depends on | S2-15j (#283), done |
| Requirements | FR-01, NFR-03 |

## Objective
The dashboard shows one halt banner, and it always says what the backend says now.

## Business justification
The halt banner tells a person whether the bot may trade. A banner that contradicts the page is read wrongly or no longer believed. The fault also turns the `chromium` browser check red by chance on pull requests that have nothing to do with it.

## Background
VERIFIED on 29 Dec 2026 on a production build of `main` at `2650344`, with made-up answers, and first seen in CI on PR #474 (run 52459645015, `web/e2e/shell.spec.ts:32`).

What a person sees after moving from Overview to another page:
- the halt banner twice, or a banner with "Checking the halt state…" above it. Two banners appeared in 9 of 14 page changes;
- after the halt is lifted, the old "Account: HALTED" banner or the "Checking" line stays, also on the next pages, until the page is reloaded.

In these runs a real halt was always shown, so the fault did not hide one. The halt itself is enforced by the backend and never depends on this banner.

Cause: `ShellClient.tsx` gives the halt banner and the page the same React key (the account), and `Shell.tsx` puts them next to each other in `<main>`. With two equal keys in one list React loses track of one of them, and what it had drawn stays.

## Detailed instructions
1. Give the halt banner and the page a key each. Keep the account in both, so that a switch of account still draws both anew.
2. Add a browser test with made-up answers: exactly one banner while the account is halted, none once the halt is lifted, in both directions, over several page changes.

## Scope
**In:** the two keys, the test, documents. **Out:** what the banner says, how often it is read, the API, the session and the roles, `web/e2e/shell.spec.ts` (it is right as it is).

## Files or components
`web/src/features/shell/ShellClient.tsx`, `web/e2e/matrix/halt-banner.spec.ts`.

## Security considerations
Nothing of one account may stay on screen after a switch to another: both keys keep the account, and `account-switch.spec.ts` checks it. No new request, permission or stored value.

## Testing requirements
- The new test fails without the change and passes with it.
- The seeded browser tests, among them `shell.spec.ts` and `account-switch.spec.ts`, and the page pictures pass in CI.

## Acceptance criteria
- [ ] While the account is halted, every page shows exactly one halt banner.
- [ ] After the halt is lifted, no page shows an old banner or "Checking the halt state…".
- [ ] A switch of account still keeps nothing of the account before.
- [ ] A test fails when the two keys are equal again.

## Definition of done
`docs/quality/DEFINITION_OF_DONE.md`.

## Documentation updates
The backlog and the progress register.

## Deliverables
The change, the test, and the runs before and after it in the pull request.

## Pull request requirements
Its own PR, first in the merge line: until it is in, any pull request can fail by this chance.

## Risks and rollback
Low: two keys in one component. Rollback: revert.

## Owner approvals
The owner's "merge N".
