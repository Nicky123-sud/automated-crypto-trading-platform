# [TD-19] A `request_id_reuse` refusal carries no approval id

| Field | Value |
|---|---|
| ID | TD-19 (F2) |
| Phase | 4: Risk and execution (finding F2 from the review of PRs #193 and #194, 9 Dec 2026) |
| State | FILED (9 Dec 2026, specs only). Refinement and READY by Claude Web and the owner |
| GitHub | #215 (published 10 Dec 2026 with `.github/scripts/publish_phase_issues.sh 4 --apply`, TD-22; no `status:not-authorised` label, A37) |
| Labels | `priority:high`, `type:security`, `area:risk` |
| Depends on | TD-17 (#194) |
| Requirements | ADR-003 |

## Finding
When a `request_id` is reused with a different body, `riskengine.store.record` refuses with `request_id_reuse`. Its answer, however, still carries the **original** decision's `approval_id`. The caller contract (RISK_ENGINE_ARCHITECTURE section 5) says only HTTP 200 with `approve` and a valid `approval_id` counts. A refusal that carries an existing approval's id invites a caller to confuse the two. Once S4-03 can approve, that original id may belong to an approval.

## Requirements
1. A `request_id_reuse` refusal answers `approval_id: null`, with `quantity`, `client_order_id` and `risk_amount` null as today.
2. The original decision row is unchanged, and no new row is written.
3. The log line keeps the original approval id, for the investigation, but the response body does not.
4. The S4-09 contract note states that a refusal never carries an `approval_id` the caller may act on.

## Tests
A reuse with each changed field answers `approval_id` null, with one row in `risk_approvals`. The same body repeated still returns the first decision with its id. The existing TD-17 tests are updated, and riskengine coverage stays at least 80%.

## Acceptance criteria
No refusal response carries an approval id; tests pass; CI green.

## Rollback
Revert the PR.
