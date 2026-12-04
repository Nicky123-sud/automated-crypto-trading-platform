# [CO-2] Owner merges the governance PRs

## Ticket control

| Field | Value |
|---|---|
| ID | CO-2 |
| Phase / sprint | Phase 1 / Sprint 1 closeout |
| State | DONE: the owner merged PR #31 and PR #33 on 3 Dec 2026 (PR #28 closed as superseded) |
| GitHub | #30 (PR #31); #27 and #32 (PR #33, which contains PR #28) |
| Owner approvals | The merge is the approval |

## Business outcome
Puts the merge rule (A23), the visibility record (A24), the knowledge base and this execution system on `main`. Claude Code can then work from the repository alone.

## Scope and order
1. Merge **PR #31** (A23, A24). It is small, and its CI is green.
2. Merge the **PR #33**. It already contains everything in PR #28, so close #28 as superseded, unmerged. If the owner prefers to merge #28 first, Claude updates the #32 branch from `main` afterwards; nothing is lost either way.

Claude fixes any conflict in `docs/progress-register.md` after each merge. Claude never merges.

## Acceptance criteria
- `main` contains A23 and A24, `docs/EXECUTION_PROTOCOL.md` and `docs/roadmap/BACKLOG.md`.
- Issues #30, #27 and #32 are closed.

## Rollback
Revert the squash commit through a PR.
