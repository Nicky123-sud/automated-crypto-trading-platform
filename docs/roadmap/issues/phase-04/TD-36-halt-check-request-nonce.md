# [TD-36] Halt check: per-request nonce so an answer cannot be replayed

| Field | Value |
|---|---|
| ID | TD-36 |
| Phase | 4: Risk and execution (Claude Web critical review of PR #264, S4-09, finding N1, 14 Dec 2026) |
| State | **READY** (Claude Web, 15 Dec 2026, after the spec merged in #269 at `87c7f7f`; batch 14 step 8b; critical: risk service and its caller; own PR, individually reviewed, owner's "merge N"). Must be DONE before the first approved dry-run entry (S4-04 Part B) or with TD-33, whichever comes first |
| GitHub | #267 (published 14 Dec 2026; created through the REST API because `gh issue create` is unavailable in the reviewer's session, same title, body, labels and milestone as `publish_phase_issues.sh 4 --apply`) |
| Labels | `priority:high`, `type:security`, `area:risk` |
| Depends on | S4-09 (#67, PR #264), TD-17, TD-21 |
| Requirements | ADR-003 (fail closed), A1.3 option A (owner, 14 Dec 2026 13:11 UTC), NFR-03 |

## Finding (by class)
Replay within the freshness window. The S4-09 halt-check body is exactly `{"account_id": <uuid>}`, so two checks for the same account in the same second produce the same request signature. A signed "not halted" answer can therefore be replayed to the bot for up to about one second, including just after a halt was raised. Today the service refuses every entry (S4-04 Part B and S4-06 not done) and only one dry-run account exists, so it is not reachable; it must be closed before any approved entry.

## Scope
1. Contract change: the halt-check body becomes exactly `{"account_id": <canonical uuid>, "request_id": <canonical non-nil uuid>}` (TD-30 notations; any other key, a duplicate key or a missing field is `malformed_body`). Update the S4-09 ticket, RISK_ENGINE_ARCHITECTURE and the contract tests.
2. The bot generates a fresh `uuid4` per halt check and refuses an answer whose signed body does not echo the same `request_id` (gives "halt unknown", so no entry).
3. The service echoes `request_id` in the signed answer. It records nothing (option A: no state change, no approval row); no server-side nonce store is needed because the response MAC binds the request signature, which now differs per request.
4. No change to halt semantics, `read_halt`, risk limits or the approvals endpoint.

## Acceptance criteria
- Two halt checks in the same second carry different request signatures (test).
- An answer captured for one halt check is refused by the bot for any other check (test; fails without the change).
- An answer with a missing or different `request_id` gives "halt unknown" and no entry.
- Old body shape `{"account_id"}` alone is `malformed_body`.
- Risk suite and container tests green; CI 11/11; the owner's explicit "merge N".

## Rollback
Revert both sides together (service and client); a mixed deployment fails closed (every entry refused).
