# [TD-33] Per-account risk-service caller keys (before a second account trades)

| Field | Value |
|---|---|
| ID | TD-33 |
| Phase | 4: Risk and execution (batch 11e fixes, Claude Web review of S4-09, 14 Dec 2026) |
| State | **READY** (batch 13 step 8, Claude Web, 14 Dec 2026; starts when #264 merges and the cap allows), with #264 finding N1 (TD-36 #267). Must be DONE before a second account trades or any deployment |
| GitHub | #261 (published 14 Dec 2026 with `.github/scripts/publish_phase_issues.sh 4 --apply`) |
| Labels | `priority:high`, `type:security`, `area:risk`, `area:infra` |
| Depends on | TD-17, TD-20, S4-09 |
| Requirements | NFR-03, ADR-012 (accounts never reach each other), SECRETS_MANAGEMENT section 6 |

## Finding (by class)
Every caller of the risk service signs with one shared `RISK_SERVICE_KEY` (TD-17). The service trusts the `account_id` in the signed body, so any holder of the key can ask for approvals or halt answers for any account. With one account (the owner's, dry-run) this is acceptable; with a second account, a single bot container that holds the key could act for another account. This is a tenant-isolation gap (broken object-level authorisation between service callers).

## Requirements
1. Each caller (one Freqtrade bot per account) holds its own key. Requests carry an `X-Risk-Key-Id` header next to the TD-17 signature headers; the key id is covered by the signature.
2. The service maps key id to exactly one account id from its own configuration (never from the request) and refuses, with 401 or 403 and a fixed reason and no detail, a request whose body `account_id` differs from the key's account. This applies to `/v1/approvals` and `/v1/halt-check`.
3. Response signatures (`X-Risk-Response-Signature`, S4-09 F1) use the same per-key secret.
4. TD-20 rotation applies per key (current and previous per key id); a leaked key is revoked for its account only.
5. An unknown key id, a missing key id once the feature is on, and a key id mapped to a disabled account are refused.
6. No key material, key id to account mapping, or account identifier is committed (public repository); the mapping is a secret like the keys.

## Acceptance criteria (when READY)
Cross-account tests: key of account A with `account_id` B is refused on both endpoints, and the reverse; rotation per key (previous key of A accepted, previous key of B never accepted for A); a revoked key is refused; the existing single-key mode is removed or refused once per-account keys exist (no silent fallback). Docs: RISK_ENGINE_ARCHITECTURE (contract v1 header), SECRETS_MANAGEMENT section 6, RUNBOOK, ADR-003 notes.

## Out of scope
Implementation now; any change to approval logic or limits.

## Rollback
Revert; the shared-key mode returns, which is only safe while one account trades.

## Batch 13 step 8 (Ticket control)

| Item | Content |
|---|---|
| Requirements | NFR-03, ADR-012, ADR-003; TD-20; #264 finding N1 |
| Outcome | A bot can act only for its own account, and a halt-check answer cannot be replayed |
| Scope | The six requirements above, plus N1: a single-use nonce in the `/v1/halt-check` request body, covered by the signature, refused on reuse within the freshness window (a test of the same-second replay that is accepted today) |
| Out of scope | Any approval or limit change; deployment |
| Prerequisites | #264 merged; the Track A cap |
| Files (hypotheses) | `risk/src/riskengine/auth.py`, `app.py`, `engine/strategy/risk_http.py`, `base.py`, compose, CI stack step, tests, docs |
| Contracts | Request header `X-Risk-Key-Id` (signed); halt-check body `{"account_id", "nonce"}`. Contract v1 change reviewed by Claude Web |
| Security and financial | Critical: keys and the risk service. No key, key id or mapping committed; CI uses throwaway keys |
| Failure modes | Unknown, missing or disabled key id: refused. Mismatching account: refused. Reused nonce: refused. Every refusal of an entry fails closed |
| Steps | (a) key map and header; (b) account binding; (c) per-key rotation; (d) nonce; (e) client and compose; (f) docs |
| Migration | None expected (the mapping is configuration, a secret) |
| Tests | As in the acceptance criteria above, plus the nonce reuse and same-second replay tests; mutation-check each new guard |
| Commands | `uv run pytest risk/tests engine/tests -q` with the database; container tests |
| Acceptance | As above; CI green |
| Evidence | CI run; the mutation results |
| Docs | RISK_ENGINE_ARCHITECTURE, SECRETS_MANAGEMENT section 6, RUNBOOK, ADR-003 notes, the register |
| Rollback | Revert; shared-key mode returns (safe only while one account trades) |
| Owner approvals | Merge: the owner's "merge N" (critical) |
| Definition of done | The general DoD (docs/quality/DEFINITION_OF_DONE.md); CI green on the head commit with `main` merged in; the register entry |
