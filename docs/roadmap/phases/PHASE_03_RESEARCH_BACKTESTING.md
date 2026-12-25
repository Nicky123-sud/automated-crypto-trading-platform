# Phase 3: Trading research and backtesting (Sprint 3)

Milestone: "Phase 3: Trading research and backtesting". Status: **Development authorised (A37, 7 Dec 2026).** Each ticket becomes READY only when Claude Web marks it; S3-07 is DROPPED (A64). Exit gates G1 and G2 need their formal pass/fail assessment.

## 1. Objective
Find out, with pessimistic and reproducible evidence, whether any candidate strategy has an edge on BTC/USDT and ETH/USDT after realistic costs. Build the owner-approval path for strategy configuration. Passing G1 and G2 is the goal; "no strategy passes" is a valid and honest outcome.

## 2. Scope
- Strategy base class (signals only).
- Realism layer: fill rules, cost model, precision.
- Backtest runner and reports, with doubled costs and baselines.
- Walk-forward and out-of-sample evaluation, deflated Sharpe ratio, Monte Carlo.
- Three candidate strategies.
- Owner-approved strategy configuration with a 24-hour delay on risk increases.
- Backtest pages in the dashboard.
- Private results storage.

## 3. Features
- `IStrategy` subclasses that only emit signals and stops. They cannot override `adjust_entry_price` or `adjust_order_price` (ADR-009) and cannot import exchange or network modules.
- Pessimistic fills: trade-through by one tick, one-candle delay, worst-case intra-candle order. Fees from tier tables, half-spread, and slippage as a function of size, volume and ATR, calibrated from recorded books.
- Reports: full `tradecore.metrics`, split by regime and by pair; baselines of holding cash and buy-and-hold BTC; normal and doubled costs.
- Walk-forward over at least 5 windows, with a parameter-stability report, deflated Sharpe ratio and Monte Carlo drawdown.
- Candidates: EMA/RSI trend; range mean-reversion (ADR-006); capped DCA dropped from v1 (A64, ADR-015).

## 4. Technical architecture
`backtest/` is a new package that wraps Freqtrade backtesting output and re-simulates fills on candles plus recorded books. Strategies live in `engine/user_data/strategies/` and inherit `engine/strategy_base.py`. Results go to private storage outside Git (the public-repo rule); only aggregate, non-sensitive summaries may be committed. Configuration versions and approvals go in Postgres.

## 5. Dependencies
- Phase 1 data (candles, order books) and `tradecore.metrics`.
- Phase 2 auth and audit, for owner approvals.
- O16 licence and O15 personal-data position: decided (A32; A36, which supersedes A31).
- O2 final exchange, for fee tiers; until then, Binance public fee tiers are used and labelled Provisional.
- C6 DCA decision: resolved, dropped from v1 (A64).

## 6. Required files and components
`engine/strategy_base.py`, `engine/user_data/strategies/{trend_ema_rsi,range_mean_reversion}.py`, `backtest/{fills,costs,runner,walkforward,montecarlo,report}.py`, `api/strategies/`, `web/app/backtests/`, `db/migrations/versions/0004_strategy_config.py`.

## 7. Database changes
0004 adds:
- `strategy_configs` (versioned; parameters JSONB; `risk_increasing` flag);
- `config_approvals` (Owner approval, `effective_at` = approval + 24 h for risk increases, cancellable);
- `backtest_runs` (metadata and the hash of a privately stored result; no balances).

## 8. API requirements
- `GET /strategies`, `POST /strategies/{id}/configs` (Admin proposes), `POST /configs/{id}/approve` (Owner step-up), `POST /configs/{id}/cancel`, `GET /backtests`.
- The engine reads only approved configurations whose `effective_at` has passed.

## 9. Security requirements
- A strategy cannot reach the network or the exchange: an import-lint test plus code review.
- Unapproved configuration has no effect (test).
- Tuned parameters and results stay out of the public repo.
- The approval endpoint requires Owner WebAuthn, and every approval and cancellation is audited.

## 10. Unit tests
- Fill rules on hand-built candles: touch versus trade-through, delay, worst-case ordering.
- Cost model known answers.
- Precision rounding against exchange filters.
- Walk-forward window boundaries with no overlap leakage.
- Deflated Sharpe ratio known answer.
- Config approval state machine, including the 24-hour delay and cancellation.

## 11. Integration tests
- Freqtrade backtest of each strategy inside the pinned image, then re-simulation through the realism layer.
- Engine refuses an unapproved or not-yet-effective configuration.

## 12. End-to-end tests
Owner proposes a configuration as Admin, approves it as Owner, it becomes effective after the delay, and the dashboard shows the change and the audit entry.

## 13. Failure and recovery tests
- Missing candles (gap report) make the run refuse rather than interpolate.
- A corrupt result artefact is detected by hash.
- A cancelled approval is never applied.

## 14. Acceptance criteria
G1 and G2 in [ACCEPTANCE_CRITERIA.md](../../project/ACCEPTANCE_CRITERIA.md), applied to each candidate. Report every result, including the failures.

## 15. Deliverables
The realism backtester; candidate strategies; a G1/G2 report per strategy; the config approval flow; the Phase 3 completion report.

## 16. Definition of done
All S3 issues closed. Each candidate has a G1/G2 verdict with evidence. The owner has reviewed the reports and approves Phase 4.

## 17. Issues

| ID | Title |
|---|---|
| [S3-01](../issues/phase-03/S3-01-strategy-base.md) | Strategy base class: signals only, ADR-009 guards |
| [S3-02](../issues/phase-03/S3-02-fill-rules.md) | Realism layer: pessimistic fill rules |
| [S3-03](../issues/phase-03/S3-03-cost-model.md) | Realism layer: fee, spread and slippage cost model |
| [S3-04](../issues/phase-03/S3-04-backtest-runner.md) | Backtest runner, baselines and doubled-cost reports |
| [S3-05](../issues/phase-03/S3-05-walk-forward.md) | Walk-forward, deflated Sharpe and Monte Carlo |
| [S3-06](../issues/phase-03/S3-06-trend-strategy.md) | Candidate: EMA/RSI trend |
| [S3-07](../issues/phase-03/S3-07-capped-dca-decision.md) | Capped DCA under ADR-009 (DROPPED, A64) |
| [S3-08](../issues/phase-03/S3-08-range-mean-reversion.md) | Candidate: range mean-reversion |
| [S3-09](../issues/phase-03/S3-09-config-approval.md) | Owner-approved strategy configuration with 24-hour delay |
| [S3-10](../issues/phase-03/S3-10-private-results-storage.md) | Private storage for results and parameters |
| [S3-11](../issues/phase-03/S3-11-backtest-ui-gate-report.md) | Backtest pages and G1/G2 gate report |
| [S3-13](../issues/phase-03/S3-13-phase-3-completion-g1-g2.md) | Phase 3 completion report with the G1 and G2 assessment |

## 18. Risks and unresolved decisions
- Overfitting: mitigated by few parameters, walk-forward, deflated Sharpe and doubled costs.
- The realism model is only as good as its calibration; recorder data from Phase 1 is short at this point.
- O2 (exchange fees), O16 (licence) and the private storage location (S3-10) are all decisions for the owner. C6 (DCA) is resolved (A64).
- A public repo exposes strategy logic; parameters stay private.
