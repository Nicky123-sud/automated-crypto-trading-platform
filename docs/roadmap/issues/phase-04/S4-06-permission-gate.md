# [S4-06] Trade-permission gate and "not trading because"

| Field | Value |
|---|---|
| ID | S4-06 |
| Phase | 4: Risk and execution |
| State | NOT AUTHORISED, SPEC: its phase needs the owner's written approval, and Claude Web refines it to the full ticket standard before it can be READY (docs/EXECUTION_PROTOCOL.md, sections 2 and 6) |
| GitHub | #64 (published 3 Dec 2026 on the owner's instruction, A25; label `status:not-authorised`) |
| Labels | `priority:critical`, `type:feature`, `area:risk`, `area:frontend` |
| Depends on | S4-04, S3-03 (cost model), S3-09 (approved configs) |
| Requirements | NEW-4, FR-25, ADR-008, P11 |

## Objective
Implement the gate that must pass before sizing, so that cash is the default state, and show the owner why the bot is idle.

## Business justification
ADR-008: most losses come from trading when conditions don't suit the strategy. Refusing by default, with a logged reason, makes inactivity deliberate and visible.

## Technical requirements
Each condition is an independent check that returns pass, or fail with a reason. Any failure, or an error in a check, refuses the entry:
1. The strategy has a G2-pass record and an approved, effective config (S3-09).
2. The strategy is not in its own pause (loss ≥ 2% of allocation, or 5 consecutive losses; P11).
3. The regime is one the strategy was validated in (simple regime until S5-09).
4. Volatility (ATR %) is inside the validated band.
5. Spread ≤ limit; book depth within ±0.5% ≥ k × order size.
6. Data is fresh (≤ 30 s) and the exchange is healthy (no error burst, no maintenance).
7. No ML drift (always passes when ML is not shipped).
8. Expected edge ≥ 1.5 × round-trip cost (S3-03).

Refusals go to `risk_events` (info) with every failing reason. `GET /api/v1/not-trading-because` returns the current reasons per strategy and pair, and a dashboard panel shows them.

## Implementation scope
**In:** gate, reasons API, dashboard panel.
**Out:** ML drift input (S5-08) and the regime detector (S5-09), which plug in later.

## Files or components
`risk/src/riskengine/gate/*.py`, `api/src/tradeapi/risk/routes.py`, `web/src/components/NotTradingBecause.tsx`, tests.

## Dependencies
S4-04, S3-03, S3-09.

## Security considerations
Thresholds live in versioned config. Loosening one is a risk-increasing change (S3-09 delay applies).

## Testing requirements
One refusal test per condition; a test that an exception in any check refuses; a test that all-pass allows sizing; API and Playwright tests for the panel.

## Acceptance criteria
- Each of the 8 conditions refuses independently.
- Reasons are visible in the dashboard.
- The test flag from S4-04 is removed.

## Definition of done
Global definition of done.

## Documentation updates
ADR-008 implementation notes, `RISK_ENGINE_ARCHITECTURE.md`.

## Pull request expectations
Branch `feat/<issue>-permission-gate`; security-critical.

## Risks and rollback
A gate that is too strict means no trades, which is the intended safe failure. Rollback: revert, which returns the pipeline to refusing everything.

## Part B notes from the review of PR #311 (Claude Web, 15 Dec 2026; low findings, not blocking Part A)
- L-1: the service writes one `risk_events` row per refused request and `not_trading_because()` scans them all; in Part B, record only on a change of reasons per strategy and pair, or index `risk_events (account_id, event_type, occurred_at DESC)` (a migration, critical).
- L-2: the panel keeps showing the latest refusal after a later approval; in Part B, an approval supersedes the strategy and pair's refusal (record the pass, or clear on approval).
- L-3: `depth_band_fraction` is required configuration but not used by the liquidity check; Part B either uses it (depth measured within that band of mid) or drops the key.

