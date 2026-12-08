# [S4-10] Order lifecycle, deterministic IDs, retries, partial fills

| Field | Value |
|---|---|
| ID | S4-10 |
| Phase | 4: Risk and execution |
| State | NOT AUTHORISED, SPEC: its phase needs the owner's written approval, and Claude Web refines it to the full ticket standard before it can be READY (docs/EXECUTION_PROTOCOL.md, sections 2 and 6) |
| GitHub | #68 (published 3 Dec 2026 on the owner's instruction, A25; label `status:not-authorised`) |
| Labels | `priority:critical`, `type:feature`, `area:trading` |
| Depends on | S4-01, S4-02; owner's testnet trade key (read plus spot trade), held outside Git and CI; **explicit owner authorisation for the order-generating testnet runs (A21)** |
| Requirements | FR-19, NEW-6, NFR-05 |

## Objective
Model every order our own code places (kill-switch ladder, cancels) and every order Freqtrade places (observed), with deterministic client order IDs, lookup-before-retry, partial-fill handling, rate-limit backoff and a complete state history.

## Business justification
Duplicate or lost orders are the classic automated-trading disaster. Idempotency is an approved engineering rule (CLAUDE.md).

## Technical requirements
- `client_order_id = base32(sha256(namespace | source_id | attempt_scope))[:32]`, deterministic and Binance-compatible (≤ 36 characters, allowed characters).
- Before any retry: look the order up by client ID (`GET /api/v3/order?origClientOrderId=`), and re-send only if it is confirmed absent.
- States: `new → submitted → partially_filled → filled | cancelled | rejected | expired`, held in `orders` and `fills` (0005) with every transition timestamped.
- Rate limits: honour `Retry-After` and weight headers; exponential backoff with jitter; a circuit breaker after N failures that emits an L1 "exchange errors" event.
- Testnet host only. The production host is refused by config validation.
- Uses CCXT, pinned and approved in the tooling inventory, or the existing httpx-based signed client from `engine/keycheck`. Decide in the PR with a short rationale.

## Implementation scope
**In:** execution client, ID scheme, states, retries, rate limits, testnet integration.
**Out:** Freqtrade's own order code (observed and reconciled, not replaced).

## Files or components
`engine/execution/{order_ids,client,states,ratelimit}.py`, `db/migrations/versions/0005_risk.py` (orders and fills tables, or a 0006), tests.

## Dependencies
S4-01, S4-02; the owner's testnet key.

## Security considerations
- The testnet key is read from the environment on the owner's machine only; never logged, never in CI.
- The production host is refused.
- Keycheck runs before any use.

## Testing requirements
- Unit tests: ID determinism and format, state machine, backoff.
- Mocked exchange: timeout after send leads to a lookup, which finds the order, so no resend.
- Testnet integration (owner's machine): partial fill, duplicate request (exactly one order), restart mid-order (reconciles to one).

## Acceptance criteria
- The new per-account tables join the RBAC probes and the cross-account database test in this PR (TD-08, #141).
Duplicate-request and restart tests show exactly one exchange order. Testnet evidence is recorded in the progress register.

## Definition of done
Global definition of done; testnet evidence from the owner's machine.

## Documentation updates
[EXCHANGE_INTEGRATION.md](../../../architecture/EXCHANGE_INTEGRATION.md), tooling inventory.

## Pull request expectations
Branch `feat/<issue>-order-lifecycle`; security-critical.

## Risks and rollback
The testnet can behave differently from production. Noted in the report. Rollback: revert.
