# [S4-04] Pre-trade checks: sizing, exposure caps, stop validation

| Field | Value |
|---|---|
| ID | S4-04 |
| Phase | 4: Risk and execution |
| State | NOT AUTHORISED, SPEC: its phase needs the owner's written approval, and Claude Web refines it to the full ticket standard before it can be READY (docs/EXECUTION_PROTOCOL.md, sections 2 and 6) |
| GitHub | #62 (published 3 Dec 2026 on the owner's instruction, A25; label `status:not-authorised`) |
| Labels | `priority:critical`, `type:feature`, `area:risk` |
| Depends on | S4-03 |
| Requirements | FR-21 (0.5%, A3), FR-24, NEW-6 |

## Objective
Replace the refuse-all pipeline with real pre-trade checks: stop validation, position sizing at 0.5% of equity, exposure caps and exchange minimums.

## Business justification
This is the core of "every order independently approved".

## Technical requirements
Pipeline order (each step can only refuse):
1. Halt check: any halt means refuse.
2. Permission gate (S4-06; stubbed to "pass" in this issue only behind a test flag that is impossible in production config, and asserted by a test).
3. Stop validation: present, below entry for a long, distance within [min, max] as a percentage of price.
4. Sizing via `tradecore.sizing` with `risk_per_trade` from `config/risk.toml` (ceiling 0.005).
5. Exposure caps: per-pair and total open notional as a fraction of equity. Values live in `config/risk.toml` as new keys **below** limits the owner approves. Adding the keys requires extending `tradecore.config` with ceilings, through an ADR and owner approval before merge.
6. Exchange filters (tick, step, minimum notional).
7. Deterministic `client_order_id` (S4-10 scheme).

## Implementation scope
**In:** checks 1, 3, 4, 5, 6 and 7, plus the ADR for the exposure-cap keys.
**Out:** the gate itself (S4-06).

## Files or components
`risk/src/riskengine/checks/*.py`, `config/risk.toml` (new keys, owner-approved), `libs/tradecore/src/tradecore/config.py`, `docs/adr/ADR-0xx-exposure-caps.md`, tests.

## Dependencies
S4-03; owner approval of the exposure-cap values.

## Security considerations
Raising risk through config is impossible: ceilings are enforced in code, and changing them needs an ADR plus owner approval. The production config cannot enable the test flag (asserted by a test).

## Testing requirements
- Property tests: approved risk ≤ 0.5% × equity, including fees; exposure ≤ cap after approval.
- Boundary tests at each cap ±1 unit.
- Refusal reasons are exact strings.
- Coverage ≥ 95% on checks.

## Acceptance criteria
- Every refusal path is tested.
- The property tests pass at 10,000 examples.
- The approved limits are unchanged.

## Definition of done
Global definition of done; owner approval of the cap values is recorded.

## Documentation updates
`RISK_ENGINE_ARCHITECTURE.md`, decision register (cap values).

## Pull request expectations
Branch `feat/<issue>-pre-trade-checks`; security-critical; **must not merge without the owner's approval of the cap values**.

## Risks and rollback
Caps that are too tight mean no trades, which is the safe failure. Rollback: revert.
