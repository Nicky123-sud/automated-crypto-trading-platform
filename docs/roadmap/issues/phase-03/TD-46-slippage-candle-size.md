# [TD-46] Charge the same slippage whatever the candle size

| Field | Value |
|---|---|
| ID | TD-46 |
| Phase | 3: Trading research and backtesting |
| State | **SPEC**, filed 24 Dec 2026 from the independent review of PR #342 (F1). Not READY |
| GitHub | #353 |
| Labels | `priority:high`, `type:bug`, `area:backend` |
| Depends on | S3-14 (#323) for the 15m and 4h candles |
| Requirements | Owner directive, 24 Dec 2026 (realistic fees and slippage); G1, #64 |

## Objective
The same order in the same market is charged the same slippage in a backtest on any timeframe.

## Business justification
Costs that look too low flatter a strategy, and G1 and the permission-gate thresholds (#64) rest on backtest results.

## Background
VERIFIED in the code: slippage is `k * ATR * (size / volume) ^ alpha`. `backtest/calibrate.py` fits `k` and `alpha` on 1-minute volume and ATR. `backtest/fills.py` applies them to the volume and ATR of the backtest's own candle.

The review measured the effect on a synthetic market, as cost relative to 1m candles:

| alpha | 5m | 15m | 1h | 4h | 1d |
|---|---|---|---|---|---|
| 0.5 | 1.15 | 1.22 | 1.27 | 1.26 | 1.25 |
| 0.7 | 0.84 | 0.71 | 0.56 | 0.42 | 0.29 |
| 1.0 | 0.52 | 0.31 | 0.16 | 0.08 | 0.03 |

`alpha` has no calibrated value yet. Near 0.5 the effect is small; above it, longer candles look too cheap.

**Until this is done, no backtest on 15m, 1h, 4h or 1d candles counts as evidence for G1 or #64.** The 5m effect is smaller but real, and must be stated in any 5m result.

## Detailed instructions
1. Take the slippage inputs (volume and ATR) from 1m candles at the fill time, whatever the backtest's timeframe.
2. If 1m candles are missing at a fill, refuse the fill as the code does today for a missing volume. Never charge zero.
3. Record the calibration's timeframe with its values, and refuse a calibration of another timeframe.
4. If step 1 proves impractical, stop and propose an alternative; do not scale the values by a guess.

## Scope
**In:** the slippage inputs, the calibration record, tests, the backtest documents. **Out:** the formula itself, fees, spread, calibrated values.

## Security considerations
Never commit calibrated values or backtest results (A32; the repository is public).

## Testing requirements
- One order at one time costs the same on 5m, 15m, 1h, 4h and 1d candles built from the same 1m data, for alpha 0.3, 0.7 and 1.0.
- Missing 1m data refuses the fill.
- A calibration of another timeframe is refused.
- No value from after the fill time is used.

## Acceptance criteria
- [ ] The tests above pass, and the first fails without the change.
- [ ] Coverage of the financial library stays at 95% or more.

## Definition of done
The general definition of done (`docs/quality/DEFINITION_OF_DONE.md`).

## Documentation updates
The backtest methodology and the progress register.

## Deliverables
The change, its tests and the documents.

## Pull request expectations
Critical (a financial calculation): a draft PR that waits for the owner's "merge N".

## Risks and rollback
A backtest needs 1m candles for its whole period, so more data is loaded. Revert the PR.
