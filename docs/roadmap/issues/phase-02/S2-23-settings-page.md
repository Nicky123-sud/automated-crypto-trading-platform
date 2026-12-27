# [S2-23] Settings page for the signed-in person

| Field | Value |
|---|---|
| ID | S2-23 |
| Phase | 2: Backend and owner dashboard |
| State | **IN PROGRESS**: asked for by the owner on 25 Dec 2026 ("account settings"), built with TD-31 Part A |
| GitHub | #380 |
| Labels | `priority:medium`, `type:feature`, `area:frontend` |
| Depends on | TD-31 Part A (#254), S2-05b (#221), TD-32 (#255); S2-14b (#111) and S3-09b (#55) for their links |
| Requirements | FR-01, ADR-012 |

## Objective
One page, `/settings`, where a signed-in person finds everything about their own login and account.

## Business justification
The security screens exist one by one. Without one place that lists them, nobody finds them.

## Detailed instructions
1. The change-password form of TD-31 Part A.
2. Links with one line each to the pages that exist: Security keys and Your sessions, then Exchange key and Strategies when their pull requests merge.
3. The sidebar's Settings item (S2-15j) opens the page; it stops reading PLANNED.

## Scope
**In:** the page, its links and their tests. **Out:** risk limits (S4-17, #297), notification settings (S6-04), any new API.

## Security considerations
The page itself decides nothing. Each linked page keeps its own checks.

## Testing requirements
- Every link names a page that exists.
- Browser test: the password form through the real API.

## Acceptance criteria
- [ ] Settings opens from the sidebar in both views.
- [ ] The password can be changed there.
- [ ] No link leads to a page that does not exist.

## Definition of done
`docs/quality/DEFINITION_OF_DONE.md`, with a progress-register entry.

## Risks and rollback
Revert the pull request.

## Owner approvals
It ships with TD-31 Part A, which is critical (auth): the owner's "merge N".
