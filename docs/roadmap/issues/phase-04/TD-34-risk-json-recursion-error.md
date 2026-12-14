# [TD-34] A parser recursion error in the risk service is a malformed body, not an internal error

| Field | Value |
|---|---|
| ID | TD-34 |
| Phase | 4: Risk and execution (batch 11e fixes, Claude Web review, 14 Dec 2026) |
| State | IN REVIEW (critical: risk service). Waits for its own "merge N" |
| GitHub | #262 (published 14 Dec 2026 with `.github/scripts/publish_phase_issues.sh 4 --apply`) |
| Labels | `priority:medium`, `type:security`, `area:risk` |
| Depends on | TD-18, TD-30 (#246) |
| Requirements | ADR-003 (fail closed), NFR-03 |

## Finding (by class)
Robustness of input parsing. Within the 16 KiB body limit (TD-18), a JSON document nested about 8,000 levels deep exhausts the JSON decoder on CPython builds with a lower C recursion limit (Windows). `RecursionError` is not a `ValueError`, so the approval endpoint's parse did not catch it; the catch-all answered 503 `internal_error` with a refusal. It already failed closed (no approval, nothing recorded), but the answer was an internal error instead of the documented `malformed_body`, and #246's two deepest-body tests failed on Windows.

## Scope
- `POST /v1/approvals`: `except (ValueError, RecursionError)` around `json.loads`, so the body is `invalid_request` + `malformed_body` (200, refusal), as on Linux. The docstring no longer claims the case cannot happen.
- `POST /v1/halt-check` (S4-09, not yet on `main`): the same change on the S4-09 branch, with its own test.
- No change to limits, the pipeline, the halt or what is recorded.

## Acceptance criteria
A test forces `RecursionError` in the parse on every platform and gets 200 `["invalid_request", "malformed_body"]` with the decision never called. #246's two deepest-body tests pass on Windows. Without the change, these three tests fail.

## Rollback
Revert; the case returns to 503 `internal_error` (still a refusal).
