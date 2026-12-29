# [S4-10] Order lifecycle, deterministic IDs, retries, partial fills

| Field | Value |
|---|---|
| ID | S4-10 |
| Phase | 4: Risk and execution |
| State | Code merged (PR #219, `1303026`). One addition **READY** (Claude Web, 29 Dec 2026): the testnet case that forces a partial fill, writing only. **Nobody runs a testnet case before the owner's written word for that run** |
| GitHub | #68 (published 3 Dec 2026 on the owner's instruction, A25; label `status:not-authorised`) |
| Labels | `priority:critical`, `type:feature`, `area:trading` |
| Depends on | S4-01 (DONE), S4-02 (stack on it while unmerged); testnet orders authorised by the owner (A46, Binance Spot Testnet only); the owner's testnet trade key on their machine |
| Requirements | FR-19, NEW-6, NFR-05 |

## Ticket control (full standard, EXECUTION_PROTOCOL.md section 6)

Refined by Claude Web on 8 Dec 2026 against `main` at `29f3afe`, after the owner's decisions of 8 Dec 2026, 03:28 UTC (A42 to A47). **Every PR for this ticket waits for the owner's "merge N" (A47); Claude Code never self-merges.**

| Item | Value |
|---|---|
| Branch | `feat/68-order-lifecycle` |
| Owner approvals | Before starting: none (A46). Before running the testnet integration tests: the owner has put a Binance **Spot Testnet** key (read plus spot trade; testnet has no withdrawal) in their local environment. Before merging: **critical** (order paths, exchange integration, migration with RLS): the owner's "merge N" |
| New dependencies | None: reuse the httpx-based signed client from `engine/keycheck` (no CCXT); the PR records why |
| Migration | Yes, the next free revision: `orders` and `fills` (account_id, RLS, cross-account test, RBAC probes, TD-08) with timestamped state transitions |
| Files (hypotheses) | `engine/execution/{order_ids,client,states,ratelimit,hosts}.py`, `db/migrations/versions/00NN_orders_fills.py`, tests |

### Decisions (refinement)
1. **Testnet only (A46):** the host allowlist holds `testnet.binance.vision` alone. The production host is refused in code, in config validation and by a test; there is no flag to change it.
2. **Keys:** read from the environment on the owner's machine only, checked with keycheck (refuse a key with withdrawal, transfer or margin permission), never logged, never in CI or Actions secrets.
3. Integration tests that create, amend or cancel orders are marked `testnet_orders` and skipped unless `TESTNET_ORDERS=1` and the key are present. CI never runs them.
4. Orders: BTC/USDT, ETH/USDT and BNB/USDT only, spot, no margin or leverage, quantities near the exchange minimum.
5. Evidence goes in the progress register as outcomes and counts; never commit order IDs, account identifiers or balances (public repository).

### Test commands
```sh
uv run pytest -q engine/tests -m "not testnet_orders"
TESTNET_ORDERS=1 uv run pytest -q engine/tests -m testnet_orders   # owner's machine only
```

### Acceptance criteria
As below: duplicate-request and restart tests show exactly one exchange order on testnet; the production host is refused (test).

### Rollback
Revert; the downgrade drops `orders` and `fills`. Cancel any open testnet orders left by a failed run.

### Addition: a partial fill on the testnet (Claude Web, 29 Dec 2026; writing it only)
The testnet requirement names a partial fill, and no case forced one. `test_a_fill_is_read_back_in_full` accepts a split fill but does not need it.
- **The order:** one buy at the best ask, for all that this price offers plus one smallest order. The offer is taken and the rest waits.
- **What it checks:** the order is "partially filled", its trades add up to the filled part, and after the cancel the filled part and its trades are the same.
- **Ceiling:** the whole order is worth at most `CEILING`, three times `NOTIONAL` (36 USDT of testnet money), as in the amend case. If the best ask offers too much for it, nothing is placed. The owner may raise it later.
- **A skip is no evidence.** If the offer is too large, or the order is filled in full or not at all, no partial fill happened. The case skips with the reason and does not try again. The criterion then stays "not run".
- **In CI:** the size, the decision to place nothing and every check run against the mocked exchange (`engine/tests/test_testnet_partial_fill.py`). The host allowlist and both environment guards are unchanged.
- **To run it:** the owner's written word for that run, on the owner's machine, with the owner's testnet key.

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

- **Environment unverified (S2-16, #277):** while the environment is `unverified` (`riskengine.environment`), every new or larger order is refused with `environment_unverified`; closing, reducing and cancelling a resting entry stay allowed, the cancel only after reading the order's current state; every refused and allowed action is recorded with the environment and its reasons. Tested.

## Definition of done
Global definition of done; testnet evidence from the owner's machine.

## Documentation updates
[EXCHANGE_INTEGRATION.md](../../../architecture/EXCHANGE_INTEGRATION.md), tooling inventory.

## Pull request expectations
Branch `feat/<issue>-order-lifecycle`; security-critical.

## Risks and rollback
The testnet can behave differently from production. Noted in the report. Rollback: revert.
