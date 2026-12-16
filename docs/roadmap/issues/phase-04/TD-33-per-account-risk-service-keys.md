# [TD-33] Per-account risk-service caller keys (before a second account trades)

| Field | Value |
|---|---|
| ID | TD-33 |
| Phase | 4: Risk and execution (batch 11e fixes, Claude Web review of S4-09, 14 Dec 2026) |
| State | **BUILT, PR HELD** (Phase 4 run 3, Claude Code, 16 Dec 2026): implemented and tested on `fix/261-per-account-risk-keys`, stacked on TD-36 (`fix/267-halt-check-request-id`, same files); its PR opens after TD-36's, when a backend slot is free (A59). Must be DONE before a second account trades or any deployment |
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
