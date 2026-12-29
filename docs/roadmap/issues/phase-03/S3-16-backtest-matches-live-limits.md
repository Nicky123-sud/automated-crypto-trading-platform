# [S3-16] The backtest refuses what the risk engine refuses, and the candidates run on 1h and 4h candles

| Field | Value |
|---|---|
| ID | S3-16 |
| Phase | 3: Trading research and backtesting |
| State | Part A **DONE** (PR #429, `68ff08a`). Part B: **READY** by Claude Web, 27 Dec 2026 (after the merge of Part A); its code is **DONE** (PR #440), the four judged runs are open and belong to the owner's laptop |
| GitHub | #424 (filed 27 Dec 2026 on the owner's instruction to prepare for live trading) |
| Labels | `priority:critical`, `type:feature`, `area:trading`, `area:risk` |
| Depends on | S3-04 (#50, DONE), S4-04 Part B (#62, DONE), S3-06 (#52), S3-08 (#54), S3-14 (#323) |
| Requirements | ADR-005, ADR-016, A72, FR-16, FR-17 |

## Objective
A G1 or G2 verdict describes trades the platform would really take: the same size, the same exposure cap and a candle size whose stops fit both.

## Business justification
A strategy that passes on trades the bot later refuses proves nothing. This has to be right before the first real backtest is judged.

## Background
VERIFIED at `2af61a9`: the backtest sizes at 0.5% risk (`BacktestRiskClient`) but does not apply the 30% cap per pair that the risk service applies. With fees of 0.1% a side, a stop closer than about 1.47% of the price needs more than 30% of equity and is refused.

Measured on Binance's public monthly candles for November 2025, May 2026 and November 2026: the share of candles where a stop of two average true ranges is at least 1.47% away.

| Candle | BTC/USDT | ETH/USDT | BNB/USDT |
|---|---|---|---|
| 5m | 0% | 1% | 0% |
| 15m | 2% | 11% | 5% |
| 1h | 38% | 61% | 44% |
| 4h | 99% | 99% | 99% |

Both candidates are written for 5m candles, so on 5m the bot would refuse nearly every entry. These are three sample months, all candles and not only signal candles; they say nothing about profit.

## Detailed instructions
1. **Part A.** `BacktestRiskClient` refuses an entry above `max_pair_exposure`, with the risk service's own reason. It never shrinks it (ADR-016).
2. **Part A.** A test compares its answer with the risk service's check over a range of stops, and keeps `max_open_trades` full positions within the total cap.
3. **Part B.** Before any result is seen, record privately which strategies, candle sizes (1h and 4h), parameter grids and periods will run. Every run counts as a try.
4. **Part B.** Review the trend strategy's fixed 4% target: on 4h candles it is about the size of the stop. Propose a target that scales with the stop, or none.
5. **Part B.** Record in the report how many entries each limit refused, and state that the 2% daily pause is not simulated, or simulate it.

**Part B, what was built.** The target is gone: a trend strategy earns from its few long moves, and a target that scales with the stop would be a fourth value to choose. The report of every backtest now counts refused entries by reason (`entries_refused`) and lists what is not simulated (`not_simulated`): the daily pause, the halt at the drawdown floor and the permission gate. Each of those can only stop entries, but a stopped entry can make room for a later one, so practice may trade differently and not only less. Since TD-71 (#451) the daily pause is simulated. The count is of tries: a signal that lasts is tried again on every candle.

**The exchange's order rules (28 Dec 2026).** Binance changed BNB/USDT's price step from 0.01 to 0.1 after the snapshot of 9 Dec 2026. The judged runs use the snapshot of 28 Dec (`backtest/markets/`), taken before any of them, because they should answer whether a strategy works under the rules it would trade with now. The whole period uses it, so past BNB prices are rounded more coarsely than they were; the difference weighs more where BNB was cheap. Every report names its snapshot and each pair's price step.

**The hour Binance never traded (29 Dec 2026, #463).** Both 1h runs cross 24 March 2023, when Binance halted trading and has no 1h candle for 13:00 UTC. By the owner's choice of 29 Dec the 4h runs go first, and the runner now passes over exactly that hour, named in `backtest.halts`. The declared periods, grids and strategies did not change. Known limit, on 1h and 4h: a market order due at 12:00 UTC that day meets a minute without volume and is `no_data`. Rule, set before any result: such a run has no verdict, the cause is fixed, and the same run is made again.

**What the report holds for the permission gate (29 Dec 2026, #426).** Added before any judged run, so that none has to be made again: a verdict per pair (ADR-013 asks for one, the runner gave only the verdict of all pairs together), every out-of-sample trade with its result before costs, and one hash of the code that was tested. No criterion, grid, period or strategy changed, and the verdict of the whole run is computed as before. **The owner's rule (A84, 29 Dec 2026, chosen before any judged result):** a pair passes only if its own trades meet every criterion and the whole run passes. The G1 and G2 reports show a pair's own verdict beside that one, and name each criterion it did not meet.

## Implementation scope
**In:** the steps above, their tests and documentation.
**Out:** Tuning a strategy until it passes; any change to a limit or to a gate's criteria. Any live mode, production credential or host, real money, risk-limit change or cloud spend.

## Files or components (hypotheses until refined)
`engine/strategy/risk_client.py`, `engine/tests/test_strategy_risk_client.py`; Part B: `engine/user_data/strategies/trend_ema_rsi.py`, `backtest/src/backtest/report.py`

## Dependencies
S3-04 (#50, DONE), S4-04 Part B (#62, DONE), S3-06 (#52), S3-08 (#54), S3-14 (#323)

## Security considerations
Results, grids and tuned values stay out of the public repository (A32).

## Testing requirements
- The cap at its boundary: exactly at it is allowed, just above is refused.
- The same answer as `riskengine.checks.steps.exposure` for stops from 0.01% to 3%.
- The container tests in the pinned Freqtrade still pass.

## Acceptance criteria
- [x] Part A: a backtest holds no position above 30% of equity at entry.
- [ ] Part B: the declared list exists before the first judged run.
- [ ] Part B: each candidate has a G1 and G2 verdict on 1h and 4h, reported plainly even if it fails.

## Definition of done
The general definition of done (`docs/quality/DEFINITION_OF_DONE.md`), with evidence from real runs and a progress register entry.

## Documentation updates
RISK_ENGINE_ARCHITECTURE, this ticket.

## Deliverables
The cap in the backtest, the declared list (private), the verdicts.

## Pull request expectations
One draft PR from the template, every section filled. It waits for the owner's "merge N" (A47).

## Risks and rollback
Fewer trades may miss G1's 100-trade minimum; that is then the honest result. Revert the PR.

## Owner approvals
Critical: it decides which trades feed the gates. The owner's "merge N" for each part. Filing this issue authorises nothing (A25).
