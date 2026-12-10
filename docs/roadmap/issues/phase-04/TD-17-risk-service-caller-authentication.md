# [TD-17] Authenticate callers of the risk service before it can approve anything

| Field | Value |
|---|---|
| ID | TD-17 |
| Phase | 4: Risk and execution (finding from the review of S4-02, PR #190, 9 Dec 2026) |
| State | REFINED (9 Dec 2026). Must be DONE before S4-03 (the first ticket that lets the service approve). READY when the owner names it in the Claude Code prompt (A38) |
| GitHub | #191 |
| Labels | `priority:high`, `type:security`, `area:risk` |
| Depends on | S4-02 (#190) |
| Requirements | ADR-003, ADR-012, NFR-03 |

## Finding
The S4-02 service sets `app.account_id` from the `account_id` in the request body and writes the decision for that account. It is internal-only (no published port) and refuses everything today, so nothing is exposed. Once S4-03 onward can approve, anything that can reach the service on the internal network could create an approval row for any account (row-level security follows the body, not an authenticated identity), and execution trusts approval rows. Network position must not be the only control.

## Ticket control (full standard, EXECUTION_PROTOCOL.md section 6)
| Item | Value |
|---|---|
| Branch | `feat/td-17-risk-caller-auth` (after #190 merges; stack on it if not) |
| Owner approvals | Before merging: **critical** (risk path, auth between services): the owner's "merge N" |
| Migration | None expected; if a table is needed, the next free revision |
| New dependencies | None (stdlib `hmac`, `hashlib`) |
| Files (hypotheses) | `risk/src/riskengine/app.py`, a new `risk/src/riskengine/auth.py`, `engine/strategy/risk_client.py` (the caller, if it exists yet), `infra/compose/.env.example`, `infra/compose/compose.yaml`, `.github/scripts/ci_random_env.sh`, tests, `docs/security/` |

## Requirements
1. Every request to `POST /v1/approvals` carries a request signature: `HMAC-SHA-256` over the method, path, a timestamp and the exact body bytes, keyed by a per-deployment secret `RISK_SERVICE_KEY` (random, from the environment, never in Git, never logged). `/health` and `/ready` stay open.
2. The timestamp must be within 30 seconds of the service's clock (UTC); a replayed signature inside the window finds the first decision through the existing `(account_id, request_id)` uniqueness and is not a new approval.
3. A missing, malformed or wrong signature, or a stale timestamp, is a refusal (HTTP 401 with a `refuse` body and no approval row), counted and logged without the body or the signature. Comparison is constant-time.
4. The key is generated per run in CI (`ci_random_env.sh`) and appears in the "no secret in the logs" check; compose passes it to the service and to the caller; a missing key stops the service from starting (fail closed).
5. The same `request_id` with a different body than the first is refused with `request_id_reuse` and recorded once, so a caller cannot get a different answer by reusing an id.
6. The caller's contract note (S4-09 reads it) says that only HTTP 200 with `approve` and a valid `approval_id` counts; everything else, 401 included, is a refusal.

## Tests
Signature valid and invalid cases (wrong key, altered body, altered path, stale and future timestamps, replay); no approval row on 401; the key never in logs or errors; startup refuses without the key; `request_id` reuse with another body; existing S4-02 tests still pass; riskengine coverage at least 80%.

## Acceptance criteria
No approval can be recorded without a valid signature; all requirement tests pass; CI green; no secret committed.

## Rollback
Revert the PR; the service returns to internal-network-only (acceptable only while it refuses everything).
