# [S3-09] Owner-approved strategy configuration with 24-hour delay

| Field | Value |
|---|---|
| ID | S3-09 |
| Phase | 3: Trading research and backtesting |
| State | S3-09a **DONE** (PR #197, `ac77dd7`). S3-09b **IN REVIEW** (25 Dec 2026), see Evidence |
| GitHub | #55 (published 3 Dec 2026 on the owner's instruction, A25; label `status:not-authorised`) |
| Labels | `priority:critical`, `type:feature`, `area:backend`, `area:trading` |
| Depends on | S2-05, S2-06 (DONE), S3-01 (DONE). Split: S3-09a (database, API, engine loader) now; S3-09b (dashboard form) after S2-05b |
| Requirements | FR-11, FR-32 (Must, A15) |

## Ticket control (full standard, EXECUTION_PROTOCOL.md section 6)

Refined by Claude Web on 8 Dec 2026 against `main` at `29f3afe`, after the owner's decisions of 8 Dec 2026, 03:28 UTC (A42 to A47). **Every PR for this ticket waits for the owner's "merge N" (A47); Claude Code never self-merges.**

| Item | Value |
|---|---|
| Branch | `feat/55-strategy-config` (S3-09a) |
| Owner approvals | Before merging: **critical** (configuration that feeds orders, step-up, migration with RLS): the owner's "merge N" |
| New dependencies | None |
| Migration | Yes, the next free revision (the spec's "0004" is taken). `strategy_configs` and `config_approvals` carry `account_id` with RLS and a cross-account test; they join the RBAC probes (TD-08) |
| Files (hypotheses) | `db/migrations/versions/00NN_strategy_config.py`, `api/src/tradeapi/strategies/`, `engine/config_loader.py`, tests |

### Decisions (refinement)
1. **Per account** (ADR-012): a configuration belongs to one account; approving it needs that account's owner (or the platform owner) through `step_up("strategy_config.approve")`, bound to the payload hash.
2. The server computes `risk_increasing`; the client's flag is ignored. Risk-increasing changes take effect 24 hours after approval (UTC); decreases are immediate. Cancelling inside the window stops the change.
3. Pairs outside BTC/USDT, ETH/USDT and BNB/USDT are refused (A30). Risk limits are not editable here.
4. With no effective configuration the loader runs no strategy (cash). Every action is audited (audit row last, TD-06).
5. The form is S3-09b, after S2-05b.

### Test commands
```sh
uv run pytest -q api/tests engine/tests
DATABASE_URL=... REQUIRE_DB=1 uv run pytest -q db/tests
```

### Acceptance criteria
As below, with the cross-account test and the frozen-clock 24-hour test.

### Rollback
Revert; the downgrade drops both tables.

## Objective
Strategy configuration (pairs, parameters, allocation) is versioned. Admin proposes; Owner approves with a hardware key. Changes that increase risk take effect only 24 hours after approval and can be cancelled. The engine runs only approved, effective configurations.

## Business justification
A15 makes Owner approval of live configuration mandatory. The 24-hour delay protects the owner from impulsive or coerced risk increases (blueprint, Owner self-protection rules).

## Technical requirements
- Migration 0004: `strategy_configs` (id, strategy, version, params JSONB with Decimal strings, pairs, allocation, created_by, risk_increasing boolean computed by the server, not trusted from the client) and `config_approvals` (config_id, approved_by, approved_at, effective_at, cancelled_at, webauthn assertion hash).
- Risk-increasing means any of: a new pair, a larger allocation, a wider stop, or any change to risk limits. Risk limits themselves are **not** editable here: they stay in `config/risk.toml` under the approved ceilings.
- `effective_at = approved_at + 24h` if risk-increasing, otherwise immediate.
- The engine loader (`engine/config_loader.py`) fetches the latest effective, non-cancelled configuration. With none, it runs no strategy (cash).
- Endpoints in [PHASE_03](../../phases/PHASE_03_RESEARCH_BACKTESTING.md) section 8.

## Implementation scope
**In:** migration, API, loader, dashboard form (minimal), tests.
**Out:** live mode (Phase 8).

## Files or components
`db/migrations/versions/0004_strategy_config.py`, `api/src/tradeapi/strategies/`, `engine/config_loader.py`, `web/src/app/strategies/`, tests.

## Dependencies
S2-05, S2-06, S3-01.

## Security considerations
- The server computes the risk-increase classification; the client's flag is never trusted.
- An approval is bound to the configuration payload hash (S2-05).
- Every action is audited.
- Pairs outside A13 are refused.

## Testing requirements
- State machine: propose, approve, effective, cancel.
- Risk-increase classification table tests.
- The engine refuses unapproved and not-yet-effective configurations.
- Cancelling inside the window prevents the change.
- Permission matrix: only Owner approves.

## Acceptance criteria
- An unapproved change has no effect (test).
- A risk increase is delayed 24 hours (test with a frozen clock).
- A decrease is immediate.

## Definition of done
Global definition of done.

## Documentation updates
`docs/architecture/DATABASE_ARCHITECTURE.md`, `docs/security/SECURITY_CONTROLS.md`.

## Pull request expectations
Branch `feat/<issue>-config-approval`; security-critical.

## Risks and rollback
The classification may miss a risk-increasing field. Default to "risk-increasing" for any unknown field. Downgrade migration tested.

## Evidence for S3-09b (25 Dec 2026)

The form is `/strategies`. The API is unchanged.

| Criterion | Where |
|---|---|
| An unapproved change has no effect | `api/tests/` and `engine/tests/` (S3-09a); on screen in `web/e2e/strategies.keys.spec.ts`: after a proposal nothing is in force and the bot stays in cash |
| A risk increase is delayed 24 hours | Frozen clock in S3-09a's tests; the screen shows the time the API decided, and the change can be cancelled until then |
| A decrease is immediate | S3-09a's tests; the text is tested in `web/src/features/strategy-approval/Strategies.test.tsx` |
| What is shown is what is approved | The browser computes the configuration's fingerprint again from the values on screen, the candle size included; if it differs from the one the approval binds, nothing can be confirmed (unit and browser test) |
| The one in force can be withdrawn (TD-48) | With its own security-key confirmation, which says what the bot does next, that open positions keep their stops, and which waiting change ends with it (unit and browser test) |

**NOT VERIFIED:** a real strategy's parameters. They are private (A32) and only the owner types them in.
