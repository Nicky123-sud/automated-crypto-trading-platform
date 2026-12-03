# [S3-09] Owner-approved strategy configuration with 24-hour delay

| Field | Value |
|---|---|
| ID | S3-09 |
| Phase | 3: Trading research and backtesting |
| State | NOT AUTHORISED, SPEC: its phase needs the owner's written approval, and Claude Web refines it to the full ticket standard before it can be READY (docs/EXECUTION_PROTOCOL.md, sections 2 and 6) |
| GitHub | #55 (published 3 Dec 2026 on the owner's instruction, A25; label `status:not-authorised`) |
| Labels | `priority:critical`, `type:feature`, `area:backend`, `area:trading` |
| Depends on | S2-05 (Owner step-up), S2-06 (audit) |
| Requirements | FR-11, FR-32 (Must, A15) |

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
