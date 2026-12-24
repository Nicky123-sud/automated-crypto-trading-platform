# [S4-06] Trade-permission gate and "not trading because"

| Field | Value |
|---|---|
| ID | S4-06 |
| Phase | 4: Risk and execution |
| State | Part A **DONE** (PR #311, `0945660`). Part B: the threshold values are **not approved**; the owner decides once the calibration and backtest results exist (A70, 24 Dec 2026) |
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

## Part A (batch 13 step 6; Ticket control)

| Item | Content |
|---|---|
| Requirements | NEW-4, FR-25, ADR-008 (Provisional), P11 |
| Outcome | No entry is sized unless all eight conditions pass; the owner sees why each strategy and pair is idle |
| Scope | The gate before sizing: the eight conditions above, each an independent check returning pass or a fixed reason; any failure or exception refuses. **No threshold value is invented:** every threshold (spread limit, depth k, ATR band, data freshness, the P11 pause values, the 1.5x edge-to-cost ratio) is read from versioned config; a missing or unapproved value refuses with `<check>_not_configured`. ML drift passes only while no model is shipped; regime uses the S5-09 Part A labels with the default rule. Refusals go to `risk_events` with every reason. `GET /api/v1/not-trading-because` (own accounts only) and the dashboard panel. The S4-04 test flag is removed only if the tests prove nothing else depends on it |
| Out of scope | Choosing threshold values (the owner); ML drift input (S5-08); live mode |
| Prerequisites | #264 merged; S4-04 Part A, S3-03, S3-09a, S5-09 Part A merged; the Track A cap |
| Files (hypotheses) | `risk/src/riskengine/gate/`, `risk/src/riskengine/pipeline.py`, a config file under `config/` (keys only, values unset), `api/src/tradeapi/risk/`, `web/src/features/` |
| Contracts | `GET /api/v1/not-trading-because`: per strategy and pair, the current fixed reasons; a migration only if `risk_events` needs a column (next free number, critical) |
| Security and financial | Critical: risk-engine logic. Loosening a threshold is a risk-increasing change (S3-09 delay applies). Cross-account test on the API |
| Failure modes | A check raises: refuse with `<check>_error`. A value missing or unapproved: `<check>_not_configured`. Config unreadable: refuse all |
| Steps | (a) config loader with approval state; (b) the eight checks; (c) wiring before sizing; (d) `risk_events`; (e) the API; (f) the panel |
| Migration | Only if needed; the PR names the revision it follows |
| Tests | One refusal test per condition; an exception in any check refuses; all-pass allows sizing; not-configured refuses; API cross-account test; component tests for the panel (Playwright after #181) |
| Commands | `uv run pytest risk/tests api/tests -q` with the database; `pnpm --filter web test` |
| Acceptance | Each condition refuses independently; reasons visible; no invented value in the code or config; the PR lists the threshold values the owner must approve |
| Evidence | CI run; the list of values for the owner |
| Docs | ADR-008 implementation notes, RISK_ENGINE_ARCHITECTURE, this file, the register |
| Rollback | Revert: the pipeline returns to refusing everything |
| Owner approvals | Before merge: the owner's "merge N" (critical). The threshold values: separate owner decision (ADR-008 Provisional) |
| Definition of done | The general DoD (docs/quality/DEFINITION_OF_DONE.md); CI green on the head commit with `main` merged in; the register entry; #64 closes only after the values are approved |

## Part B notes from the review of PR #311 (Claude Web, 15 Dec 2026; low findings, not blocking Part A)
- L-1: the service writes one `risk_events` row per refused request and `not_trading_because()` scans them all; in Part B, record only on a change of reasons per strategy and pair, or index `risk_events (account_id, event_type, occurred_at DESC)` (a migration, critical).
- L-2: the panel keeps showing the latest refusal after a later approval; in Part B, an approval supersedes the strategy and pair's refusal (record the pass, or clear on approval).
- L-3: `depth_band_fraction` is required configuration but not used by the liquidity check; Part B either uses it (depth measured within that band of mid) or drops the key.
