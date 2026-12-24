# [TD-18] Refuse an oversized request body before reading it

| Field | Value |
|---|---|
| ID | TD-18 (F1) |
| Phase | 4: Risk and execution (finding F1 from the review of PRs #193 and #194, 9 Dec 2026) |
| State | **DONE** (PR #225, `8a66874`). The owner accepted the wording on 24 Dec 2026 (A65) |
| GitHub | #214 (published 10 Dec 2026 with `.github/scripts/publish_phase_issues.sh 4 --apply`, TD-22; no `status:not-authorised` label, A37) |
| Labels | `priority:medium`, `type:security`, `area:risk` |
| Depends on | S4-02 (#190), TD-17 (#194) |
| Requirements | ADR-003, NFR-03 |

## Finding
`POST /v1/approvals` reads the whole body (`await request.body()`) before it checks `MAX_BODY_BYTES` (16 KiB) and before it verifies the signature. A caller on the internal network can make the service buffer an arbitrarily large body in memory. The request is still refused and records nothing, so this is a resource issue, not an approval bypass.

## Requirements
1. Refuse a body over `MAX_BODY_BYTES` **before** reading it: check `Content-Length` when present, and read the stream in chunks, stopping at the limit when it is absent or wrong (chunked encoding).
2. The answer is HTTP 413 with a `refuse` body (`body_too_large`) and no approval row. It is counted and logged without the body or the signature.
3. The limit applies before the TD-17 signature check, so an unauthenticated caller cannot make the service buffer more than the limit.
4. Optionally (to decide at refinement), the uvicorn or proxy layer also caps the request size.

## Tests
A body of `MAX_BODY_BYTES + 1` with a correct `Content-Length`, a false `Content-Length` and chunked encoding: each is 413 with no row and a bounded read. The limit itself (exactly `MAX_BODY_BYTES`) is still decided normally. The existing S4-02 and TD-17 tests still pass, and riskengine coverage stays at least 80%.

## Acceptance criteria
No request can make the service keep more than `MAX_BODY_BYTES` of body. A declared oversized body is refused unread; otherwise at most one further transport chunk (up to 64 KiB) is received before the refusal (wording accepted by the owner, A65). All tests pass; CI green.

## Rollback
Revert the PR. The current behaviour is a refusal after reading.
