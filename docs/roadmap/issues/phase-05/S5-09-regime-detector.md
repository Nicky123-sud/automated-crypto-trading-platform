# [S5-09] Regime detector (FR-12)

| Field | Value |
|---|---|
| ID | S5-09 |
| Phase | 5: Machine learning (conditional) |
| State | NOT AUTHORISED, SPEC: its phase needs the owner's written approval, and Claude Web refines it to the full ticket standard before it can be READY (docs/EXECUTION_PROTOCOL.md, sections 2 and 6) |
| GitHub | #82 (published 3 Dec 2026 on the owner's instruction, A25; label `status:not-authorised`) |
| Labels | `priority:high`, `type:feature`, `area:risk`, `area:ml` |
| Depends on | S4-06, S3-04 |
| Requirements | FR-12 (Provisional: raised to Must), ADR-008 |

## Objective
Classify the market regime (trend up, trend down, range, high volatility) from closed candles. Store it as a time series and feed it to the permission gate, replacing the simple Phase 3 and 4 regime rule. This issue ships even if the ML filter is dropped.

## Business justification
The gate allows a strategy only in regimes it was validated in. Backtest reports by regime (S3-04) use the same labels.

## Technical requirements
- A transparent rule-based classifier first (ADX or EMA slope for trend, ATR percentile for volatility, range width). An ML classifier is allowed only if it beats the rules on a documented criterion.
- Point-in-time (S5-02 lookahead test applies).
- `regime_labels` table (0006); `GET /api/v1/regime`.
- Each strategy declares its validated regimes in its approved configuration.

## Implementation scope
**In:** classifier, storage, gate integration, backtest re-split.
**Out:** none.

## Files or components
`ml/src/ml/regime.py`, `risk/src/riskengine/gate/regime.py`, tests.

## Dependencies
S4-06, S3-04.

## Security considerations
An unknown regime means the gate fails.

## Testing requirements
Synthetic series for each regime; lookahead test; a gate test per regime.

## Acceptance criteria
- Labels are reproducible.
- The gate uses them.
- Backtest reports split by the same labels.

## Definition of done
Global definition of done.

## Documentation updates
ADR-008, `ML_ARCHITECTURE.md`.

## Pull request expectations
Branch `feat/<issue>-regime`.

## Risks and rollback
Low. Rollback: revert to the simple rule.

## Batch 10 refinement: Part A, research classifier (Claude Web, 10 Dec 2026; filed in step 0)
This refinement changes no risk limit, gate or scope decision. Part A feeds no strategy, gate or order.

### Ticket control
| Item | Value |
|---|---|
| State | Part A: READY in batch 10 (Track B2), once step 0 is opened. Part B: after S4-06 (the gate integration, `regime_labels`, the API) |
| GitHub | #82 ("Refs #82") |
| Branch | `feat/82-regime-classifier-research` |
| Requirements | FR-12, ADR-008 |
| Prerequisites | S3-12 (DONE, the sideways constant), S3-04 (DONE) |

**Business outcome.** Research can split backtest results by market regime with a classifier that cannot see the future, using the same sideways definition as the G1 evaluator.

**Part A scope.** `backtest/src/backtest/regime.py`: trend, range, sideways or unknown, from closed candles only. S3-12's sideways constants are imported, not copied (one shared definition). Exact arithmetic wherever a threshold is compared. A prefix test: the label at time t is identical whether computed on data up to t or on the full series.

**Out of scope (Part A).** Storage, `GET /api/v1/regime`, the permission gate, any strategy use (Part B, after S4-06); an ML classifier.

**Files likely affected (hypotheses).** `backtest/src/backtest/regime.py` (new), `backtest/tests/test_regime.py`, `docs/development/TESTING_STRATEGY.md`.

**API and data contracts.** A pure function from a candle series to a label series. No table, no migration.

**Security and financial impact.** None: research tooling only; it reaches no order path.

**Failure modes.** Too little history for a label: `unknown`, never a guess. A gap in the candles: `unknown` for the affected window.

**Tests.** Synthetic series per regime; the prefix test; thresholds at, just under and just over; the shared constant really is S3-12's.

**Test commands.** `uv run --locked pytest backtest/tests --cov=backtest/src --cov-branch --cov-fail-under=95`; the no-float check over `backtest/src`.

**Acceptance criteria (Part A).** Labels reproducible; the prefix test passes; the sideways constant imported from S3-12; backtest coverage ≥ 95%; CI green.

**Evidence.** CI run link; the prefix-test name.

**Documentation.** TESTING_STRATEGY; the progress register.

**Rollback.** Revert.

**Owner approvals.** The owner's "merge N" (non-critical). The sideways definition itself is still the owner's decision (#223).

**Definition of done.** The general DoD.
