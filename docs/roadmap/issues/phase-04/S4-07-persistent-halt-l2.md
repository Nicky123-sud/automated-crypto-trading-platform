# [S4-07] Persistent halt, L2, Owner-only clear

| Field | Value |
|---|---|
| ID | S4-07 |
| Phase | 4: Risk and execution |
| State | REFINED (8 Dec 2026). READY when the owner names it in the Claude Code prompt (A38) |
| GitHub | #65 (published 3 Dec 2026 on the owner's instruction, A25; label `status:not-authorised`) |
| Labels | `priority:critical`, `type:security`, `area:risk`, `area:backend` |
| Depends on | S4-02 (stack on it while unmerged), S2-05, S2-06 (DONE). S4-07b (order cancel) also needs S4-10 and the owner's testnet authorisation |
| Requirements | NEW-7, FR-29 (persistence), ADR-007 L2 |

## Ticket control (full standard, EXECUTION_PROTOCOL.md section 6)

Refined by Claude Web on 8 Dec 2026 against `main` at `5836ef0`.

**Split (8 Dec 2026):** this ticket is now **S4-07a: the persistent halt without orders**. Cancelling open entry orders on L2, and the testnet run that proves stops stay intact, move to **S4-07b**, after S4-10, because they create and cancel testnet orders, which need the owner's separate authorisation (O18, A21). S4-07a places, modifies and cancels nothing.

| Item | Value |
|---|---|
| Branch | `feat/65-persistent-halt` |
| Owner approvals | Before starting: none. Before merging: **critical** (kill switch and halt, auth step-up): the owner's "merge N" |
| New dependencies | None |
| Migration | Only if the incident report needs a column or table (then the next free revision, with RLS and a cross-account test) |
| Files (hypotheses) | `risk/src/riskengine/halt.py`, `risk/src/riskengine/pipeline.py` (halt check first), new `api/src/tradeapi/halt/routes.py` (emergency stop, clear), `api/src/tradeapi/owner/stepup.py` (reuse), `db/tests/`, `risk/tests/`, `api/tests/`, CI `stack` job (restart persistence) |

### Scope of S4-07a
- `halt.set(account_id or platform, level, reason, actor)`: idempotent; writes `halt_state`, `risk_events` and `audit_log` in one transaction (audit row last, TD-06).
- L2 trigger wired here: the API emergency stop, `POST /api/v1/halt/stop` (account owner for their account, platform owner for the platform), with step-up. Heartbeat, reconciler and watchdog triggers come with S6-04, S4-12 and S6-07.
- Clear: `POST /api/v1/halt/clear`, platform owner only, step-up bound to the payload, with a written incident report; the clear runs through the role that owns `halt_state`, never `trading_app`, `risk_app` or `api_app`. Until S4-12 exists, the clean reconciliation run ID is recorded as "not available" in the report, and the clear says so.
- The risk pipeline checks the halt first and refuses every entry while halted (account or platform). Exits are never refused by the halt.

### Failure modes
| Failure | Behaviour |
|---|---|
| Halt state unreadable | Treat as halted: refuse entries |
| Clear without step-up or report | 403 or 422, audited, halt unchanged |
| Restart of risk, API, database or the whole stack | Halt still set afterwards (CI `stack` job) |

### Tests
Persistence across restarts (stack job); `trading_app`, `risk_app` and `api_app` cannot clear (database); admin and account owner cannot clear (matrix); emergency stop for account A does not halt account B; the pipeline refuses while halted.

### Acceptance criteria (S4-07a)
All persistence, permission and cross-account tests pass in CI. The testnet criterion moves to S4-07b.

### Rollback
Revert the PR; a set halt stays set (clearing it is the owner's normal clear path).

### S4-07b: cancel open entry orders on halt (refined 8 Dec 2026)
Testnet orders are now authorised (A46, Binance Spot Testnet only). **Every PR waits for the owner's "merge N" (A47).**

| Item | Value |
|---|---|
| GitHub | #235 (created by hand on 11 Dec 2026, batch 10 step 0: the publish script makes one issue per file, and #65 closed with S4-07a) |
| Branch | `feat/235-halt-cancel`, from main after S4-10 (#219) merges; never stacked on #219 (batch 10) |
| Owner approvals | Before merging: **critical** (kill switch, order cancel path): the owner's "merge N" |
| New dependencies | None (S4-10's client) |
| Migration | None expected |

1. On `halt.set` for an account, cancel that account's open **entry** orders through the S4-10 client (lookup before retry, idempotent). Protective exchange stops are never cancelled by L2; exits stay possible.
2. Cancel failures are retried with backoff, raise a critical `risk_events` row and leave the halt in force; the halt never waits for the cancel to finish.
3. Testnet host only; the integration test is marked `testnet_orders` and runs on the owner's machine only.
4. Tests: halt with two open entries and one stop (entries cancelled, stop kept); cancel failure keeps the halt; a second `halt.set` sends no duplicate cancels; another account's orders are untouched.

## Objective
Implement L2: on any L2 trigger, set the persistent halt (`halt_state`), cancel all open **entry** orders and keep exits and exchange stops. Only the Owner, with hardware-key step-up and an attached incident report, can clear it.

## Business justification
A halt that a restart, redeploy or bug can clear is not a halt. The schema already enforces "the app can set but not clear" (migration 0001); this issue adds the behaviour and the Owner path.

## Technical requirements
- `halt.set(level, reason, actor)` is idempotent and writes `halt_state`, `risk_events` and `audit_log`.
- L2 triggers wired in this issue:
  - API emergency stop (S6-05 adds the UI and Telegram);
  - reconciler "unexplained" difference (S4-12);
  - engine silent for 2 min (heartbeat; S6-04 adds alerting);
  - watchdog call (S6-07).
- On L2: cancel open entry orders via the execution client (S4-10); never cancel exchange stops or exit orders.
- Clear: `POST /api/v1/halt/clear` (Owner step-up) with `incident_report` (text and the ledger reconciliation run ID, which must be clean). It runs as the owner database role, not `trading_app`.
- The engine checks the halt before every entry and on start-up. A halted start-up runs with entries disabled.

## Implementation scope
**In:** halt service, L2 wiring, entry-order cancel, clear path.
**Out:** L3 ladder (S4-08).

## Files or components
`risk/src/riskengine/halt.py`, `api/src/tradeapi/halt/routes.py`, `engine/strategy_base.py` (halt check), tests.

## Dependencies
S4-02, S2-05, S2-06, S4-10 (cancel).

## Security considerations
- The database trigger blocks `trading_app` from clearing.
- The API requires Owner WebAuthn bound to the payload.
- An incident report is required.
- Every action is audited.

## Testing requirements
- The halt survives risk, engine, database and full-stack restarts (CI `stack` job).
- `trading_app` and `risk_app` cannot clear (database test).
- Admin cannot clear (matrix).
- L2 cancels entries but not stops (testnet integration).

## Acceptance criteria
All persistence and permission tests pass. A testnet run shows entry orders cancelled and stops intact.

## Definition of done
Global definition of done.

## Documentation updates
`RISK_ENGINE_ARCHITECTURE.md`, `docs/security/INCIDENT_RESPONSE.md` (clear procedure).

## Pull request expectations
Branch `feat/<issue>-persistent-halt`; security-critical.

## Risks and rollback
The owner is unavailable means the system stays halted, which is the safe state. Rollback: revert (the schema guard remains).
