# 4. Capability and implementation matrix

**Status: PROPOSAL.** Every row was checked against `main` at `41c58aa` or the named open PR on 10 Dec 2026.
Status values: **Done** (merged, green CI), **In review** (open PR), **Partial**, **Spec** (ticket exists, no code),
**Gap** (no ticket), **Excluded** (v1 scope). Priority: P0 safety before any testnet trading; P1 before the paper
run (G3 clock); P2 before real money; P3 later. "Part" marks proposed Parts of existing issues (see [08](08-roadmap.md); no new issue is proposed).

Columns: Requirement · Existing implementation and evidence · Status · Missing · Risk · Priority · Dependencies ·
Acceptance criteria · Next action (existing ticket).

## A. Market intelligence

| Requirement | Implementation, evidence | Status | Missing | Risk | Pri | Deps | Acceptance | Next action |
|---|---|---|---|---|---|---|---|---|
| Real-time prices | `engine/marketfeed` to Redis, `api/.../market/ws.py` relay | Done | Live 24 h relay run | Low | P1 | owner | 24 h run report | #41 owner run |
| Historical OHLCV 3+ years | `engine/downloader` | Partial | Local candle table has 0 rows (demo plan) | Medium: no G1 | P0 | none | 2022+ candles for 3 pairs | batch 9 B (backfill) |
| Volume, spread, order book | `engine/recorder` (depth, agg trades, `orderbook_snapshots`) | Done | Spread metrics in gate | Low | P1 | S4-06 | Spread in gate inputs | #64 |
| Stale-data detection | `stale` flag in ws relay (31 s); feed marks silence stale | Partial | Entry gate on stale data (30 s, ADR-007) | High | P0 | S4-06 | Stale refuses `market_data_stale` | #64 |
| Connectivity monitoring | Feed reconnect with backoff | Partial | L1 on exchange errors; breaker event to `risk_events` | Medium | P1 | #219, S4-08 | Breaker opens L1 | #68, #66 |
| Storage and replay | TimescaleDB hypertables; private research store (S3-10) | Done | S3 bucket not created (spend) | Low | P2 | P12 | — | S6-01 #83 |

## B. Technical and quantitative analysis

| Requirement | Implementation, evidence | Status | Missing | Risk | Pri | Deps | Acceptance | Next action |
|---|---|---|---|---|---|---|---|---|
| SMA, EMA, RSI, ATR | `trend_ema_rsi.py` (`ema`, `rsi`, `atr`); SMA in `backtest/regime.py` | Done | — | Low | — | — | Causal tests exist | — |
| Donchian range | `range_mean_reversion.py` | In review | merge | Low | P1 | — | PR #227 tests | #54 |
| MACD, Bollinger, VWAP, ADX, momentum, volume analysis | None | Gap | Only if a candidate needs them | Low (research choice) | P3 | candidate | Causal (no look-ahead) tests per indicator | add inside the strategy ticket that uses them; no standalone ticket |
| Multi-timeframe | None (5m only) | Gap | Informative pairs | Low | P3 | candidate | Look-ahead test | same |
| Support and resistance | None | Gap | Justify first | Low | P3 | — | — | none until justified |
| Regime classification | Research labels `backtest/regime.py` | Partial | Live causal detector | Medium | P1 | — | FR-12 | S5-09 #82 (Part A in batch 10) |

## C. Strategy engine

| Requirement | Implementation, evidence | Status | Missing | Risk | Pri | Deps | Acceptance | Next action |
|---|---|---|---|---|---|---|---|---|
| Strategy base, signal + stop only | `engine/strategy/base.py`; structural test | Done | — | — | — | — | — | — |
| Trend / momentum candidate | `TrendEmaRsi` (S3-06) | Done (code), no verdict | G1/G2 run | High: may fail | P0 | data, calibration, #226 | G1 then G2 pass | #52 stays open |
| Mean reversion / breakout | `RangeMeanReversion` (breakout lock-out) | In review | G1/G2 | High | P0 | as above | same | #54 |
| Volatility strategy | None | Gap | A third candidate if both fail | Medium | P2 | G1 results | — | propose only if needed |
| Configuration, versioning, activation | S3-09a approval API + engine loader | Done (Part a) | 24 h delay, UI | Medium | P1 | — | FR-32 | #55 |
| Regime-aware selection, conflict resolution | None | Spec | Gate rule | Medium | P1 | S5-09 | One position per pair across strategies | #64, #82 |
| Rejection explanations | Risk refusal reason codes (`pipeline.py`) | Partial | Human text, UI panel | Medium | P1 | S4-06 | Every code has text | #64 |

## D. Research and ML

| Requirement | Implementation, evidence | Status | Missing | Risk | Pri | Deps | Acceptance | Next action |
|---|---|---|---|---|---|---|---|---|
| Backtesting with fees and slippage | `backtest/run.py`, `costs.py`, `fills.py` | Done | Calibration file (private) | Medium | P0 | owner | Doubled-cost report | — |
| Walk-forward, OOS, DSR, Monte Carlo | `walkforward.py`, `dsr.py`, `montecarlo.py` | Done | DSR threshold (reported only) | Low | P1 | owner | G2 table | — |
| Look-ahead and overfitting controls | Warm-up rule, causal indicators, DSR | Partial | Leakage tests for ML | Medium | P2 | — | — | #75 |
| G1 evaluator | PR #226 | In review | merge | Low | P0 | — | Recorded verdict | #223 |
| ML stack, labels, registry, drift, veto | None | Spec | All | Medium | P2 | S5-01 | Veto only | #74 to #81 |
| Volatility forecasting | None | Gap | — | Low | P3 | S5-01 | — | fold into S5-09 #82 |
| Reproducibility | Catalog rows with inputs; private store | Done | — | — | — | — | — | — |

## E. Signal validation

| Requirement | Implementation, evidence | Status | Missing | Risk | Pri | Deps | Acceptance | Next action |
|---|---|---|---|---|---|---|---|---|
| Freshness, data quality | None in risk path | Spec | Gate | High | P0 | — | Stale refuses | #64 |
| Strategy validity | S3-09a config approval | Partial | Gate reads approval | High | P0 | — | Unapproved refuses | #64 |
| Liquidity, risk/reward, edge after cost | None | Spec | ADR-008 thresholds | Medium | P1 | — | Edge >= 1.5 x cost | #64 |
| Duplicate signal, existing position, pending order | Request id reuse refusal (S4-02, TD-19); Freqtrade one trade per pair | Partial | Pending-entry check | High | P0 | #219 | Duplicate refused | #62, #215 |
| Regime compatibility | None | Spec | — | Medium | P1 | #82 | — | #64 |

## F. Independent risk management

| Requirement | Implementation, evidence | Status | Missing | Risk | Pri | Deps | Acceptance | Next action |
|---|---|---|---|---|---|---|---|---|
| Separate service, caller auth | `risk/`, TD-17 | Done | Key rotation | Medium | P0 | — | — | #216 in PR #225 |
| Risk per trade 0.5%, sizing | `tradecore/sizing.py`; not in service | Partial | Pipeline sizing | **High** | P0 | — | Boundary tests | #62 Part A |
| Daily loss 2%, L1, 00:00 UTC | `daily_loss.py`, migration 0016 (S4-05) | Done | — | — | — | — | — | — |
| Max drawdown, floor, ratchet | `capital.py`, 0015 (S4-03, A45) | Done | L3 action | High | P0 | — | — | #66 |
| Exposure, concentration, strategy exposure | None | Spec | Cap values (PD-7) | High | P0 | owner | Part A refuses `exposure_caps_not_configured` | #62 |
| Daily equity snapshots | `snapshots.py`, `equity.py` | Done | Snapshot job near midnight | Medium | P1 | — | Job every 1 to 2 min around 00:00 | #62 or #70 |
| Persistent halt, safe recovery | `halt.py`, 0013 | Done | Cancel entries on halt | High | P0 | #219 | — | S4-07b (batch 10) |
| Eligible trading equity (allocations excluded) | None | Gap | New | Medium | P1 | 05 | Sizing never larger | #71 Part B (proposed Part) |

## G. Execution

| Requirement | Implementation, evidence | Status | Missing | Risk | Pri | Deps | Acceptance | Next action |
|---|---|---|---|---|---|---|---|---|
| Single execution authority | ADR-001; PR #219 adds a second placer | **Needs decision** | ADR-014 | **High** | P0 | owner | Import-boundary test | PD-2, then #219 |
| Freqtrade risk callback fail-closed, stake from approval | Base class refuses non-approvals; no service client | Spec | S4-09 | **High** | P0 | #62, #225 | Timeout refuses; stake = approved quantity | #67, #217 |
| Filters, precision, min notional | `tradecore.money` rounding down | Partial | Live filters from exchange info | High | P0 | — | Below min notional refused | #62 |
| Order lifecycle, ids, partial fills, timeouts, rate limits | PR #219 | In review (changes required) | R1 to R4 | High | P0 | ADR-014 | PR #219 tests | #68 |
| Market and limit orders | Freqtrade config | Partial | Authorised types list | Medium | P1 | — | — | #67 |
| Execution quality analytics | Slippage model in research | Gap | Live slippage vs model | Medium | P1 | #70 | Calibration report | S7-01 #93 |

## H. Positions

| Requirement | Implementation, evidence | Status | Missing | Risk | Pri | Deps | Acceptance | Next action |
|---|---|---|---|---|---|---|---|---|
| Position tracking, average entry, quantity, unrealised P&L | Freqtrade's own DB only (a cache, ADR-011) | Gap | Position read model from fills | High | P1 | #68 | Known answers; reconciles | #70 Part C (proposed Part) |
| Stop-loss | Strategy stop; fail-closed missing stop (#122) | Partial | Exchange-side stop | **High** | P0 | M19 | Stop rests on exchange | #69, #12 |
| Take-profit, trailing, partial exits | None: both strategies leave on their exit signal or stop (S3-16) | Partial | Trailing only if validated | Low | P3 | G2 | — | strategy tickets |
| Protective order confirmation | None | Spec | — | High | P0 | #69 | Unconfirmed stop alerts | #69 |
| Position reconciliation | None | Spec | — | High | P0 | #68 | Every 60 s and on fill | #70 |

## I. Capital and portfolio

| Requirement | Implementation, evidence | Status | Missing | Risk | Pri | Deps | Acceptance | Next action |
|---|---|---|---|---|---|---|---|---|
| Initial capital C0 | `/capital/starting` (owner, step-up) | Done | O3 value (real money only) | — | — | — | — | — |
| Equity, available, locked | `equity.py` snapshot | Partial | Locked vs free split shown | Medium | P1 | #70 | — | #70 |
| Realised, unrealised P&L, fees | None | Spec / Gap | Postings | High | P1 | #68 | 05 tests | #71, #70 Part C |
| Reserve, withdrawal, reinvestment accounting | None | Gap | Policy | Medium | P1 | PD-1 | 05 tests | #71 refined |

## J. Profit allocation and compounding

| Requirement | Implementation, evidence | Status | Missing | Risk | Pri | Deps | Acceptance | Next action |
|---|---|---|---|---|---|---|---|---|
| Configurable % totalling 100 | None; O1 single ratio, no default | Gap | Three-way policy | Medium | P1 | PD-1 | Sum exactly 100.00 | #71 refined |
| Realised net, previous losses, no unrealised | S4-13 outline (no carry-forward) | Spec (defect C-4) | HWM rule | Medium | P1 | — | T-01 to T-14 in 05 | #71 |
| Separate accounting; idempotent runs; history | None | Gap | Tables | Medium | P1 | — | Rerun gives same result | #71 |
| Reinvestment risk-approved, no auto withdrawal | ADR-002 manual sweep | Spec | Eligible equity | Medium | P1 | — | No transfer path exists | #71 |
| Reconciliation with balances | S4-13 weekly reconcile | Spec | — | Medium | P1 | #70 | Difference raises L2 | #71, #70 |

## K. Autonomous operations

| Requirement | Implementation, evidence | Status | Missing | Risk | Pri | Deps | Acceptance | Next action |
|---|---|---|---|---|---|---|---|---|
| Health checks, compose stack | CI `stack` job | Partial | Hosted supervision | Medium | P1 | P12 | — | #84 |
| Watchdog, halt path, drills | None | Spec | All | **High** before money | P1 | P12 | Drills pass | #88 to #90 |
| Restart, state restoration, reconcile before resuming | Halt seeded halted; #219 reconcile at start | Partial | Full reconciler | High | P0 | #68 | Restart test | #70 |
| Exchange or DB outage | Breaker (#219); unknown refuses | Partial | DB outage drill | High | P1 | — | Chaos suite | #94 |
| Alerts, incident history | `risk_events` table | Partial | Telegram, email | Medium | P1 | — | — | #86 |

## L. Performance analytics

| Requirement | Implementation, evidence | Status | Missing | Risk | Pri | Deps | Acceptance | Next action |
|---|---|---|---|---|---|---|---|---|
| Win rate, PF, Sharpe, Sortino, CAGR, drawdown | `tradecore/metrics.py` (research) | Partial | Live, per period | Low | P1 | #70 Part C | Matches ledger | extend #97 (proposed) |
| Daily, weekly, monthly, by strategy and asset, allocation reports | None | Gap | — | Low | P2 | #70 Part C, #71 | Never mixes accounts | extend #97 |
| Fees, slippage | Research only | Partial | Live | Medium | P1 | #70 | — | #93 |

## M. Security and administration

| Requirement | Implementation, evidence | Status | Missing | Risk | Pri | Deps | Acceptance | Next action |
|---|---|---|---|---|---|---|---|---|
| Auth, TOTP, sessions, lockout | S2-03, S2-04 | Done | Proxy IP rate limit | Medium | P1 | — | — | #127 |
| WebAuthn step-up | 0006, `webauthn==3.0.1` | Partial | Screens, E2E | Medium | P1 | #181 | — | #221 |
| RBAC, audit chain | S2-02, S2-06 | Done | Tamper tests | — | P2 | — | — | #96 |
| Key protection, keycheck | S2-14a, TD-07, keycheck | Done (API) | Screens; CO-3 run | Medium | P1 | owner | — | #111, #11 |
| Scanning | CI security job, CodeQL | Done | Bandit scope | Low | P1 | — | — | #222 (PR #229) |
| Backup, recovery, infra security | None | Spec | — | High | P1 | P12 | Restore drill | #85, #95 |
| Emergency controls | Halt API | Partial | Web and Telegram stop | High | P1 | — | — | #87 |

## N. Owner dashboard

| Requirement | Implementation, evidence | Status | Missing | Risk | Pri | Deps | Acceptance | Next action |
|---|---|---|---|---|---|---|---|---|
| Prices, chart, labelled values | Overview (S2-10) | Done | TD-23 to TD-26 | Low | P1 | — | — | PR #228 |
| Equity, floor, C0, daily, halt | API exists; screens partial | Partial | Capital and halt panels | Medium | P1 | — | Backend-verified values only | #64 panel, batch 11 C |
| Positions, orders, fills | None | Spec | Orders view | Medium | P1 | #219 | — | S4-16 (batch 10/11) |
| Profit allocation, reserve, withdrawal | None | Gap | — | Low | P2 | #71 | — | #71 Part B screens, then #97 |
| Strategy activity, "not trading because" | None | Spec | — | Medium | P1 | #64 | — | #64 |
| Notifications, audit history | None | Spec | — | Low | P2 | #86 | — | #86 |
