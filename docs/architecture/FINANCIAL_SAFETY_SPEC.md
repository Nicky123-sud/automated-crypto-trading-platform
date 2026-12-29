# Financial safety specification

Status: a consolidated specification (issue #32, 3 Dec 2026). It restates approved decisions and existing code exactly, and marks every parameter as **Approved**, **Provisional** or **Open**. It introduces no new limit. The "Built?" column was checked against the code on 28 Dec 2026 (TD-73); it speaks of practice accounts unless it says otherwise. Changing any value needs a written ADR and the owner's approval (CLAUDE.md).

Related documents:
- [RISK_ENGINE_ARCHITECTURE.md](RISK_ENGINE_ARCHITECTURE.md) (service design);
- ADR-002 (vault), ADR-003 (risk service), ADR-007 (kill switch), ADR-008 (permission gate) and ADR-009 (Freqtrade entry paths).

> **No control here guarantees a maximum loss.** Gaps, exchange outages, limit stops that do not fill, thin liquidity or exchange insolvency can cause losses beyond every limit below. The dashboard and every report must say so.

## 1. Parameters

| Parameter | Value | Status | Where enforced | Built? |
|---|---|---|---|---|
| Risk per trade | 0.5% of current equity, as a ceiling, never a target | **Approved (A3)** | `config/risk.toml`; `tradecore.config` refuses higher values; `tradecore.sizing`; an account's own stricter value (TD-67) | Built (S1-06) |
| Maximum drawdown | 10%; floor F = C0 × 0.90 | **Approved (A4)** | Ceiling at load; `riskengine.capital` and the pipeline refuse every entry at or below F (`capital_floor_breached`) | Built (S4-03: `risk/tests/test_equity_capital.py`, `db/tests/test_equity_capital.py`). The L3 alert and hold is **not built** (S4-08). The service reads the value from `config/risk.toml`; an account's own stricter one applies when it is lower (TD-67: `risk/tests/test_account_limits.py`) |
| Daily loss limit | 2% of start-of-day equity | **Approved (A5)** | Ceiling at load; `riskengine.daily_loss` and the pipeline pause entries until 00:00 UTC | Built (S4-05: `risk/tests/test_daily_loss.py`, `db/tests/test_daily_loss.py`). The service reads the value from `config/risk.toml`; an account's own stricter one applies when it is lower (TD-67: `risk/tests/test_account_limits.py`) |
| Daily reset time | 00:00 UTC | **Approved (A44, was O12)** | `riskengine.daily_loss` | Built (S4-05) |
| Starting capital C0 | Real capital: undecided by design. A practice account's simulated balance is set by its owner | **Open for real capital (O3, A6)** | The risk service refuses every entry while C0 is unset (`no_starting_capital`) | Built (S4-03; the practice balance screen, TD-57) |
| Floor ratchet | Upward only, off until the owner configures it | **Approved with conditions (A45, was O10)** | `riskengine.capital`, `capital_observe` in the database | Built (S4-03) |
| Exposure caps (per pair, total) | 30% of equity in one pair, 60% in total; practice and testnet accounts only | **Approved (A72, ADR-016)** | `config/risk.toml`; `tradecore.config` refuses higher values; the risk service refuses the entry | Built (S4-04 Part B) |
| Profit split ratio | No default | **Open (O1)** | `engine/ledger/sweep.py`: with no ratio, no sweep instruction is produced | The refusal is built (S4-13 Part A: `engine/tests/test_ledger.py`); no ratio exists |
| Exit rule when protected exits fail | B: hold behind the exchange's stops and alert; no forced market sale | **Approved (A53, was O4)** | S4-08 | Not built |
| Permission-gate edge threshold | Edge ≥ 1.5 × round-trip cost | Provisional (P11, ADR-008) | `riskengine.gate` | The check is built (S4-06 Part A) and refuses: no threshold is approved (#64) and no source of the edge is wired (ADR-019) |
| Strategy pause | After a 2% strategy loss or 5 straight losses | Provisional (P11) | `riskengine.gate` | The check is built (S4-06 Part A) and refuses: no threshold is approved and no source is wired |
| Stale-data threshold | 30 s | Provisional (ADR-007) | `riskengine.equity` (prices), `riskengine.market` (order book); watchdog | Built in the risk service (`risk/tests/test_market_inputs_db.py`); watchdog **not built** |
| Risk-service timeout | 1 s, then refuse | Provisional (ADR-003, ADR-009) | `engine/strategy/risk_http.py` | Built (S4-09: `engine/tests/test_risk_http.py`) |
| Pairs | BTC/USDT, ETH/USDT, BNB/USDT | **Approved (A13, A30)** | Guard, recorder, downloader | Built |
| Market | Spot only; no leverage, margin or futures | **Approved (A8, A17)** | Guard; key checker | Built |
| Key permissions | Read and spot trade only. Refuse withdrawal, transfer, margin, futures and options | **Approved (A8)** | `tradecore.keycheck` | Built (mocked; testnet run CO-3) |

The SDLC document's example values (1% per trade, 3% daily loss) are **not** in force.

## 2. Arithmetic rules
- Money, prices and quantities are `decimal.Decimal`, created from strings or integers only. `tradecore.money.to_decimal` refuses `float`, `bool`, NaN and infinity. The database uses `NUMERIC`, never float types.
- Quantities round **down** to the exchange step size. Prices round to the tick size. Below the minimum notional means rejection, never rounding up.
- The no-float AST check runs in pre-commit and CI over the financial code: `libs/tradecore`, `risk`, `backtest`, and the parts of `engine` and `api` that handle money. The list is in `ci.yml`.
- Fees are included in every risk calculation.

## 3. Formulas

| Quantity | Definition | Status |
|---|---|---|
| Equity E | A practice account: its own books (starting balance plus recorded simulated fills, ADR-017) at the newest best bid, at most 30 s old. A testnet account: exchange balances (ADR-011). If a price is stale or missing, E is **unknown** | Practice built (S4-21); testnet planned (#326) |
| Risk budget | E × risk_per_trade (≤ 0.005) | Built |
| Per-unit loss | (entry − stop) + fee_rate × (entry + stop) | Built (`tradecore.sizing`) |
| Quantity | round_down(min(budget ÷ per-unit loss, E ÷ (entry × (1 + fee_rate)))). Rejected if zero or below the exchange minimum | Built |
| Start-of-day equity E_sod | E snapshotted at the reset time (O12) and stored append-only (`equity_snapshots`) | Built (S4-03, S4-21) |
| Daily loss | (E_sod − E) ÷ E_sod. L1 pause when ≥ 0.02. **Unknown E counts as breached** | Built (S4-05) |
| Floor F | C0 × 0.90, or higher with the A45 ratchet; it never falls. Entries are refused when E ≤ F | Built (S4-03). L3: planned (S4-08) |
| Exposure | Notional of open positions plus pending entry orders, per pair and in total, against the caps (≤ 0.30 × E and ≤ 0.60 × E) | Built for practice accounts (S4-04 Part B, S4-20). A testnet account has no exposure source yet and is refused |
| Realised P&L | Fills net of fees at average cost (A71), written to `capital_ledger` | Built (S4-13 Part A, `engine/ledger`); nothing schedules it yet |

The boundary tests are required: 1.99%, 2.00% and 2.01% daily loss; E just above, at and below F; every exposure cap at its boundary (ACCEPTANCE_CRITERIA.md, Phase 4).

## 4. Order path and fail-closed rules
1. A strategy only emits a signal with a stop. It never calls the exchange (structural test, S3-01).
2. ML can only veto, before the request. It never authorises or sizes (S5-07, not built).
3. The risk service runs halt → gate → stop check → the exchange's order rules are still ours (TD-69) → sizing → caps → filters → client order ID, and records an approval or refusal with reasons.
4. Freqtrade's `confirm_trade_entry` returns True only on an explicit approval. Any exception, timeout or malformed reply returns False (built, S4-09). This answers ADR-009's finding that Freqtrade fails open by default.
5. The three ADR-009 bypass paths stay closed:
   - `position_adjustment_enable` is false (guard, built);
   - `force_entry_enable` is false (guard, built);
   - entry-order replacement is forbidden (`engine/strategy/guards.py`, built).
6. **Exits are never blocked** by a halt, a risk-service outage or a gate failure. The practice bot places a simulated stop for every entry, and a missing one raises an alert (S6-16). A real `stop_loss_limit` order on the exchange for every entry is planned (ADR-010, S4-11).
7. Orders carry deterministic client order IDs. A retry looks the order up before re-sending (built in `engine/execution`, S4-10; no testnet order was sent yet).

## 5. Halts and kill switch (ADR-007)
- L1 is a pause on daily loss, stale data, exchange errors or a gate failure. It clears automatically. Built for the daily loss (S4-05).
- L2 is a persistent halt. Built: the dashboard's stop (S4-07a, S6-05 Part A), a silent bot (S6-16) and an unexplained balance (S4-12). Planned: the watchdog (S6-07). It is cleared only by the Owner with step-up, after an incident report.
- L3 is planned (S4-08): on the floor, hold behind the exchange's stops and alert (A53). Until then the floor refuses every entry and sells nothing.
- `halt_state` is seeded halted. The `trading_app` role can set it but never clear it (built, tested in CI).

## 6. Capital, vault and profit split (ADR-002)
- The vault is outside the trading sub-account. The bot's key cannot see or move it (FR-27; to be shown with a real key).
- The split instruction is computed only from realised, free USDT. With no O1 ratio, no instruction is produced. The sweep itself is manual, by the owner.
- `capital_ledger` is append-only:
  - corrections are `reversal` or `reconciliation_adjustment` rows;
  - UPDATE and DELETE are denied by grants (built, tested in CI).
- Capital never increases automatically (CLAUDE.md, S9-01).

## 7. Reconciliation (ADR-011, S4-12)
- The exchange is authoritative for balances, open orders and fills. Our tables record intent (signal, approval, client ID). Freqtrade's database is a cache.
- Reconciliation runs on start, every 60 s and on every fill. Built for practice accounts against their own books (S4-21, S4-22); the comparison with the exchange is built in `engine/reconcile` and is not running for a testnet account yet (#327).
- An explainable difference is an in-flight order or fee rounding. An unexplained difference raises **L2**.

## 8. Required evidence before any real capital
- Phase 4 boundary, fault-injection and adversarial suites green, with risk coverage of at least 80% (95% on financial calculations).
- The kill-switch drill passed on testnet.
- The watchdog drills passed.
- G3 signed by the owner, with A7 complete: external review, pen test, legal opinion and watchdog tests.

Paper-trading success is never permission for live trading.
