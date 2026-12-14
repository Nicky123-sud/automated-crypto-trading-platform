# [TD-20] Rotation procedure for `RISK_SERVICE_KEY` (before S4-09)

| Field | Value |
|---|---|
| ID | TD-20 (F3) |
| Phase | 4: Risk and execution (finding F3 from the review of PRs #193 and #194, 9 Dec 2026) |
| State | FILED (9 Dec 2026, specs only). Must be DONE before S4-09 (the first real caller). Refinement and READY by Claude Web and the owner |
| GitHub | #216 (published 10 Dec 2026 with `.github/scripts/publish_phase_issues.sh 4 --apply`, TD-22; no `status:not-authorised` label, A37) |
| Labels | `priority:high`, `type:security`, `area:risk`, `area:infra` |
| Depends on | TD-17 (#194) |
| Requirements | NFR-03, SECRETS_MANAGEMENT section 6 (rotation) |

## Finding
TD-17 introduced a shared key, `RISK_SERVICE_KEY`, that the risk service and its callers both hold. There is no documented or supported way to rotate it without a moment where callers and the service disagree. Today the only outcome of a mismatch is a refusal, which fails safe, but a rotation would stop all entries. There is also no response if the key leaks.

## Requirements
1. The service accepts a **current** and an optional **previous** key (`RISK_SERVICE_KEY`, `RISK_SERVICE_KEY_PREVIOUS`) for a bounded overlap. Callers always sign with the current key. A request signed with the previous key is accepted and logged as `previous_key`, with no key material.
2. A documented procedure in SECRETS_MANAGEMENT section 6 and the RUNBOOK:
   1. Generate a new key.
   2. Deploy the service with the new key as current and the old one as previous.
   3. Deploy the callers with the new key.
   4. Remove the previous key.
   The procedure also covers the timing, how to verify each step (no `bad_signature` count, no `previous_key` count left), and what to do when a key leaks: rotate at once, with no overlap, and accept the refusals.
3. The previous key must differ from the current one and meet the same length rule. The service refuses to start otherwise.
4. Rotation never weakens TD-17: the timestamp window, replay handling and `request_id_reuse` apply to both keys.

## Tests
Signatures from the current and from the previous key are accepted, and one from neither key is refused. Without a previous key, only the current key is accepted. The service refuses to start when the previous key equals the current one or is too short. Neither key ever appears in logs or errors. riskengine coverage stays at least 80%.

## Acceptance criteria
The procedure is written and tested end to end in the local stack (rotate without a refused signed request); tests pass; CI green; S4-09 is not started before this is DONE.

## Rollback
Revert the PR. A single key remains supported.
