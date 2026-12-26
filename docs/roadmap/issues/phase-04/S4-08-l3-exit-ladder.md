# [S4-08] L3 kill switch: hold behind exchange stops and alert (ADR-007 amended, O4 = B)

| Field | Value |
|---|---|
| ID | S4-08 |
| Phase | 4: Risk and execution |
| State | REFINED (8 Dec 2026, after A53). READY when the owner names it in the Claude Code prompt (A38), after S4-07b, S4-10 and S4-11 |
| GitHub | #66 |
| Labels | `priority:critical`, `type:feature`, `area:risk`, `area:trading` |
| Depends on | S4-07a, S4-07b, S4-10, S4-11; A53 (O4 = B); A46 (testnet orders authorised for implementation and testing) |
| Requirements | FR-23 (A4), ADR-007 (amended), P9 |

## Ticket control (full standard, EXECUTION_PROTOCOL.md section 6)

Refined by Claude Web on 8 Dec 2026 against `main` at `41c510d` and the owner's O4 decision (17:19 UTC). The file name keeps "ladder" for link stability; the ladder is no longer automatic.

| Item | Value |
|---|---|
| Branch | `feat/66-l3-hold-and-alert` |
| Owner approvals | Before starting: none (A53, A46). Before merging: **critical** (kill switch, order paths): the owner's "merge N". The ADR-007 amendment stays Provisional until the owner approves it |
| Migration | Only what `kill_events` needs, next free revision, with a downgrade |
| New dependencies | None |
| Files (hypotheses) | `risk/src/riskengine/killswitch/{l3,reconcile_step,flatten}.py`, `risk/src/riskengine/killswitch/simulate.py`, engine exchange client from S4-10/S4-11, `api` routes for owner Flatten (step-up), tests, ADR-007 notes |

## Objective
On equity at or below the floor (C0 x 0.90), or when the owner raises L3, protect the account without selling anything automatically: block entries, cancel pending entries where safe, keep every confirmed exchange stop, reconcile, and alert. Testnet or paper only.

## Binding requirements (the owner's ten, A53)
1. Block all new entries immediately (persistent L3 halt, as S4-07a).
2. Cancel pending entry orders where safe and verify each final status from the exchange; a cancel that cannot be verified stays "unknown" and is re-queried.
3. Preserve confirmed exchange-side protective stops. Never cancel a stop as part of L3.
4. Reconcile actual positions and open orders with the exchange before any further action (the S4-10 order-status queries; the full reconciler is S4-12).
5. If a position's protective stop cannot be confirmed: raise a critical alert event (delivery is S6-04) and run bounded retries (fixed maximum attempts and backoff, configurable) of reconcile then re-place the stop with its deterministic client ID, looking the order up before any re-send. When the bound is reached, stay halted, keep alerting, and wait for the owner.
6. A timeout or unknown status is never proof that an order failed or succeeded: look it up by client ID before acting.
7. No automatic market sell and no automatic limit sell. A forced exit happens only through the owner's explicit **Flatten** action (owner role, fresh step-up, typed confirmation), testnet only, one position at a time, sell side only, quantity from the exchange free balance, client ID derived from the kill event and position.
8. Record every action, failure, retry and state transition in `kill_events` and the audit trail (no key material, no account identifiers in test fixtures).
9. Tests (simulated exchange, plus testnet where it can show it): exchange timeouts, rejected stop orders, partial fills, unknown order status, missing protective stops and recovery, duplicate-ID retry (no duplicate order), restart during L3 (halt persists), and a proof that no buy order and no automatic sell can be produced.
10. Testnet or paper only; the production host is refused in code and by a test. Live trading stays disabled.

## Failure modes
| Failure | Behaviour |
|---|---|
| Exchange unreachable | Back off, keep halt, keep alerting; never infer a state |
| Stop rejected on re-place | Counted retry; after the bound, critical alert and wait for the owner |
| Order status unknown after timeout | Look up by client ID; if still unknown, treat as unknown and do not re-send blindly |
| Partial fill of a pending entry | Cancel the remainder, then reconcile the filled part and make sure a stop covers it |
| Owner Flatten refused (no step-up or mismatched phrase) | No order; audited |

## Implementation increments
1. Simulated exchange and the L3 state machine (block, cancel-verify, preserve, reconcile) with tests.
2. Stop confirmation and bounded re-place with lookup-before-resend.
3. Owner Flatten (step-up, testnet only) and the no-buy / no-auto-sell proofs.
4. Testnet runs of the scenarios the testnet supports (owner machine, `TESTNET_ORDERS=1`); anything else is run on the simulated exchange and labelled so.
5. ADR-007 implementation notes, progress register.

## Acceptance criteria
All ten requirements proved by tests; no buy order and no automatic sell is producible; the floor trigger and owner raise both reach L3; every transition is audited; the report states that the floor is a trigger, not a guaranteed maximum loss.

- **Environment unverified (S2-16, #277):** while the environment is `unverified` (`riskengine.environment`), closing and reducing positions, emergency reduction and the owner's L3 actions stay allowed; no confirmed protective stop is cancelled automatically, and a cancel first reads the order's current state and is refused or escalated if it would leave a position without its stop; every action is recorded with the environment and its reasons. Tested.

## Test commands
```sh
uv run ruff check . && uv run ruff format --check . && uv run mypy
uv run pytest -q risk/tests && uv run pytest -q
```
Testnet scenario runs only on the owner's machine; never in CI.

## Out of scope
Alert delivery (S6-04), the full reconciler (S4-12), cloud, any live host.

## Risks and rollback
A stop can gap, fill late or be unavailable; holding behind stops accepts that risk by the owner's decision. Rollback: revert, leaving L2 behaviour.
