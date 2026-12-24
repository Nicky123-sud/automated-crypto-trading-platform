# 2. AfrikaFX functional architecture

**Status: PROPOSAL.** It builds on [SYSTEM_ARCHITECTURE.md](../../architecture/SYSTEM_ARCHITECTURE.md),
[RISK_ENGINE_ARCHITECTURE.md](../../architecture/RISK_ENGINE_ARCHITECTURE.md) and
[FINANCIAL_SAFETY_SPEC.md](../../architecture/FINANCIAL_SAFETY_SPEC.md); it does not replace them. "Built" means
on `main` at `41c58aa`.

## 2.1 Modules and responsibilities

| # | Module | Responsibility | May call the exchange? | Code | Built? |
|---|---|---|---|---|---|
| M1 | Market data | Public prices (WebSocket to Redis), candles 1m/5m/1h/1d, order book and trades recorder, stale flags | Public endpoints only | `engine/marketfeed`, `engine/recorder`, `engine/downloader`, `api/.../market` | Yes |
| M2 | Indicators and regime | Indicators inside strategies; causal regime labels for research | No | `engine/user_data/strategies`, `backtest/regime.py` | Partly (research only; live S5-09 #82) |
| M3 | Strategy engine | Freqtrade strategies on `TradeSignalStrategy`: signal + stop only | No (structural test) | `engine/strategy/base.py` | Yes |
| M4 | Research and validation | Backtest, costs, walk-forward, DSR, Monte Carlo, G1/G2 verdicts, private store | No | `backtest/` | Yes; G1 evaluator in PR #226 |
| M5 | Signal validation and permission gate | Freshness, data quality, duplicate and pending checks, regime fit, edge after cost, "not trading because" | No | planned in `risk/` (S4-06 #64) | No |
| M6 | Risk service | Halt, day, capital, sizing, caps, filters, approval with client order id; persistent halt; refusal reasons | No | `risk/src/riskengine` | Partly (sizing, caps, filters: S4-04 #62) |
| M7 | Execution authority | Places, amends and cancels orders; exchange-side stops | **Yes, the only placer** (ADR-014) | Freqtrade (ADR-001) + S4-09 #67, S4-11 #69 | Dry-run only |
| M8 | Order lifecycle and reconciliation | Order and fill records, lookup before resend, reconcile on start / 60 s / every fill; cancel-only on halt | Read, cancel (ADR-014) | `engine/execution` (PR #219), S4-12 #70 | In review |
| M9 | Position service | Positions, average entry, realised and unrealised P&L from fills | No | S4-12 Part C (#70, proposed Part) | No |
| M10 | Capital and ledger | C0, equity, floor and ratchet, snapshots, ledger postings | No | `risk/.../capital.py`, `equity.py`, `api/.../capital`; ledger S4-13 #71 | Partly |
| M11 | Profit allocation | Policy, realised high-water mark, allocation run, sweep instruction, owner confirmation, eligible trading equity | **Never** | S4-13 #71 refined (+ Part B: eligible trading equity) | No |
| M12 | Kill switch and halts | L1 pause, L2 persistent halt, L3 exit ladder (A53: hold behind stops) | Cancel only, through M8 | `risk/.../halt.py`; S4-07b, S4-08 #66 | Partly |
| M13 | Watchdog | Separate infrastructure, read-only key, halts through our systems (ADR-004) | Read-only | S6-06 to S6-08 #88 to #90 | No |
| M14 | Operations | Health, supervision, restarts, alerts, backups, runbooks | No | S6-02 to S6-05, S6-10 | Local compose only |
| M15 | API and identity | Auth, WebAuthn step-up, RBAC, sessions, audit chain, admin, keys | No | `api/` | Yes |
| M16 | Dashboard | Owner and account views, labelled values (A40), halt controls | No | `web/` | Login and Overview |
| M17 | Analytics and reports | Performance per account, strategy, asset; allocation reports; monthly PDF/CSV | No | `tradecore.metrics` (research); S7-05 #97 (extended) | Research metrics only |
| M18 | ML (Phase 5) | Veto-only filter, regime and volatility forecasts, registry, drift | No | #74 to #82 | No |

## 2.2 Trust and authority rules

1. Only M7 places orders. M8 and M12 may cancel entry orders and read; M13 reads; nobody else touches the venue.
2. Only M6 approves an entry. M5 and M18 can only refuse earlier. Exits are never blocked by M5, M6 or a halt.
3. The exchange is authoritative for fills, orders and balances (ADR-011); our tables record intent and history.
4. M11 never moves funds. Money moves only by the owner's hand on the exchange, then is confirmed in the API.
5. Every account's data stays in its own rows (RLS); no total mixes accounts.

## 2.3 End-to-end flow, startup to report

1. **Startup.** Services start halted (`halt_state` seeded halted). M8 reconciles balances, open orders and fills
   with the exchange; M10 takes an equity snapshot; until both succeed, M6 refuses every entry
   (`capital_unknown`, `equity_unknown`, `start_of_day_unknown`). The owner clears an L2 halt with step-up.
2. **Market monitoring.** M1 streams prices with stale flags; candles close; M5 marks a pair unusable if its data
   is stale, gapped or out of sync (AFX-02).
3. **Signal.** On a closed candle, a strategy in M3 emits entry + stop. No sizing, no order.
4. **Validation.** M5: strategy approved (S3-09) and not in its own pause; data fresh; no open position or pending
   entry for that pair and strategy; regime allowed; edge >= 1.5 x round-trip cost (ADR-008).
5. **Risk approval.** Freqtrade's `confirm_trade_entry` calls M6 (S4-09) with a request id. M6 runs halt, day,
   capital, sizing on **eligible trading equity** (AFX-07), exposure caps, exchange filters, and returns approve
   (quantity, client order id) or refuse (reasons). Timeout 1 s means refuse.
6. **Execution.** M7 re-checks the halt (TD-21), places the entry with the approved quantity and id, then the
   exchange-side `stop_loss_limit` (S4-11). M8 records each transition.
7. **Position management.** M9 updates the position on each fill; stops and take-profit are managed by the
   strategy's exit rules inside Freqtrade; a missing approved stop closes the trade (fail closed, #122).
8. **Exit.** Signal exit, stop, ROI target, or L3. Exits never wait for M6.
9. **Accounting.** Every fill posts `realised_pnl` and `fee` rows to the ledger (S4-13); M8 reconciles.
10. **Allocation.** Weekly (PD-4), M11 computes distributable profit above the realised high-water mark and splits
    it by the approved policy; writes the instruction; the owner sweeps by hand and confirms (05).
11. **Reporting.** M17 builds daily, weekly and monthly views from reconciled rows only; M16 shows each value with
    its source label.
12. **Failure at any step.** Unknown state refuses entries; exits stay possible; unexplained differences raise L2;
    the watchdog can halt independently (06).

## 2.4 Data flows (stores)

| Data | Written by | Read by | Store |
|---|---|---|---|
| Candles, order book, trades | M1 | M3, M4, M5 | TimescaleDB hypertables (0001) |
| Live prices | M1 | M5, M16 | Redis (`prices.*`) |
| Approvals and refusals | M6 | M5, M16, M17 | `risk_approvals` (0011) |
| Halts | M6, M12, M13, owner | M6, M7, M16 | `halt_state` (0001, made persistent in 0013) |
| Equity snapshots, floor | M10 | M6, M11, M16 | `equity_snapshots`, `capital_floor_state` (0015), `daily_loss_pauses` (0016) |
| Orders, transitions, fills | M8 | M9, M10, M17 | `orders`, `order_transitions`, `fills` (0017 in PR #219) |
| Positions | M9 | M6, M16, M17 | new (S4-12 Part C) |
| Ledger | M10, M11 | M11, M16, M17 | `capital_ledger` (0001, append-only) |
| Allocation policy and runs | owner via API, M11 | M6, M16, M17 | new (05, section 9) |
| Audit | every write path | owner | `audit_log` with hash chain (0005) |
