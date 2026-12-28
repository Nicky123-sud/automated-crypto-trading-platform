# Financial safety specification

Status: a consolidated specification (issue #32, 3 Dec 2026). It restates approved decisions and existing code exactly, and marks every parameter as **Approved**, **Provisional** or **Open**. It introduces no new limit. Changing any value needs a written ADR and the owner's approval (CLAUDE.md).

Related documents:
- [RISK_ENGINE_ARCHITECTURE.md](RISK_ENGINE_ARCHITECTURE.md) (service design);
- ADR-002 (vault), ADR-003 (risk service), ADR-007 (kill switch), ADR-008 (permission gate) and ADR-009 (Freqtrade entry paths).

> **No control here guarantees a maximum loss.** Gaps, exchange outages, limit stops that do not fill, thin liquidity or exchange insolvency can cause losses beyond every limit below. The dashboard and every report must say so.

## 1. Parameters

| Parameter | Value | Status | Where enforced | Built? |
|---|---|---|---|---|
| Risk per trade | 0.5% of current equity, as a ceiling, never a target | **Approved (A3)** | `config/risk.toml`; `tradecore.config` refuses higher values; `tradecore.sizing`; an account's own stricter value (TD-67) | Built (S1-06) |
| Maximum drawdown | 10%; floor F = C0 × 0.90 | **Approved (A4)** | `config/risk.toml`, refused above the ceiling; `riskengine.capital` refuses an entry at or below the floor; an account's own stricter value (TD-67) | Built (S4-03). It refuses new entries; the automatic exit of ADR-007 (L3) is **not built** |
| Daily loss limit | 2% of start-of-day equity | **Approved (A5)** | `config/risk.toml`, refused above the ceiling; `riskengine.daily_loss` pauses new entries until 00:00 UTC; an account's own stricter value (TD-67) | Built (S4-05) |
| Daily reset time | 00:00 UTC proposed; 00:00 Nairobi is the alternative | **Open (O12)** | S4-05 | Not built |
| Starting capital C0 | Undecided by design | **Open (O3, A6)** | Risk service refuses everything while C0 is unset | Not built |
| Floor ratchet | None, on new highs, or on owner instruction | **Open (O10)** | S4-03 | Not built |
| Exposure caps (per pair, total) | 30% of equity in one pair, 60% in total; practice and testnet accounts only | **Approved (A72, ADR-016)** | `config/risk.toml`; `tradecore.config` refuses higher values; the risk service refuses the entry | Built (S4-04 Part B) |
| Profit split ratio | No default | **Open (O1)** | S4-13. With no ratio, no sweep instruction is produced | Not built |
| Exit rule when protected exits fail | A: market-sell remainder; B: hold behind stops | **Open (O4)**; A is the testnet default | S4-08 | Not built |
| Permission-gate edge threshold | Edge ≥ 1.5 × round-trip cost | Provisional (P11, ADR-008) | S4-06 | Not built |
| Strategy pause | After a 2% strategy loss or 5 straight losses | Provisional (P11) | S4-06 | Not built |
| Stale-data threshold | 30 s | Provisional (ADR-007) | S4-06, watchdog | Not built |
| Risk-service timeout | 1 s, then refuse | Provisional (ADR-003, ADR-009) | S4-09 | Not built |
| Pairs | BTC/USDT, ETH/USDT, BNB/USDT | **Approved (A13, A30)** | Guard, recorder, downloader | Built |
| Market | Spot only; no leverage, margin or futures | **Approved (A8, A17)** | Guard; key checker | Built |
| Key permissions | Read and spot trade only. Refuse withdrawal, transfer, margin, futures and options | **Approved (A8)** | `tradecore.keycheck` | Built (mocked; testnet run CO-3) |

The SDLC document's example values (1% per trade, 3% daily loss) are **not** in force.

## 2. Arithmetic rules
- Money, prices and quantities are `decimal.Decimal`, created from strings or integers only. `tradecore.money.to_decimal` refuses `float`, `bool`, NaN and infinity. The database uses `NUMERIC`, never float types.
- Quantities round **down** to the exchange step size. Prices round to the tick size. Below the minimum notional means rejection, never rounding up.
- The no-float AST check runs in pre-commit and CI over `libs/tradecore/src`. Phase 4 extends it to `risk/`.
- Fees are included in every risk calculation.

## 3. Formulas

| Quantity | Definition | Status |
|---|---|---|
| Equity E | Exchange free plus locked balances of the trading sub-account, marked at the latest valid price (≤ 30 s old). If the mark is stale or the exchange is unreachable, E is **unknown** | Provisional (S4-03, ADR-011) |
| Risk budget | E × risk_per_trade (≤ 0.005) | Built |
| Per-unit loss | (entry − stop) + fee_rate × (entry + stop) | Built (`tradecore.sizing`) |
| Quantity | round_down(min(budget ÷ per-unit loss, E ÷ (entry × (1 + fee_rate)))). Rejected if zero or below the exchange minimum | Built |
| Start-of-day equity E_sod | E snapshotted at the reset time (O12) and stored append-only (`equity_snapshots`) | Planned (S4-03) |
| Daily loss | (E_sod − E) ÷ E_sod. L1 pause when ≥ 0.02. **Unknown E counts as breached** | Planned (S4-05) |
| Floor F | C0 × 0.90, unless an O10 ratchet is approved. L3 when E ≤ F | Planned (S4-03, S4-08) |
| Exposure | Notional of open positions plus pending entry orders, per pair and in total, against the caps (≤ 0.30 × E and ≤ 0.60 × E) | Check built (S4-04) |
| Realised P&L | Fills net of fees, from exchange fill records, written to `capital_ledger` | Planned (S4-13) |

The boundary tests are required: 1.99%, 2.00% and 2.01% daily loss; E just above, at and below F; every exposure cap at its boundary (ACCEPTANCE_CRITERIA.md, Phase 4).

## 4. Order path and fail-closed rules
1. A strategy only emits a signal with a stop. It never calls the exchange (structural test, S3-01).
2. ML can only veto, before the request. It never authorises or sizes (S5-07).
3. The risk service runs halt → gate → stop check → sizing → caps → filters → client order ID, and records an approval or refusal with reasons.
4. Freqtrade's `confirm_trade_entry` returns True only on an explicit approval. Any exception, timeout or malformed reply returns False (S4-09). This answers ADR-009's finding that Freqtrade fails open by default.
5. The three ADR-009 bypass paths stay closed:
   - `position_adjustment_enable` is false (guard, built);
   - `force_entry_enable` is false (guard, built);
   - entry-order replacement is forbidden (S4-09).
6. **Exits are never blocked** by a halt, a risk-service outage or a gate failure. Exchange-side `stop_loss_limit` orders rest for every entry (ADR-010, S4-11).
7. Orders carry deterministic client order IDs. A retry looks the order up before re-sending (S4-10).

## 5. Halts and kill switch (ADR-007)
- L1 is a pause on daily loss, stale data, exchange errors or a gate failure. It clears automatically.
- L2 is a persistent halt, raised by the emergency stop, the watchdog, a silent engine or an unexplained balance. It is cleared only by the Owner with step-up, after an incident report.
- L3 is a halt plus the exit ladder, raised when the floor is hit or the Owner flattens. The O4 rule follows.
- `halt_state` is seeded halted. The `trading_app` role can set it but never clear it (built, tested in CI).

## 6. Capital, vault and profit split (ADR-002)
- The vault is outside the trading sub-account. The bot's key cannot see or move it (FR-27, tested in S4-13).
- The split instruction is computed only from realised, free USDT. With no O1 ratio, no instruction is produced. The sweep itself is manual, by the owner.
- `capital_ledger` is append-only:
  - corrections are `reversal` or `reconciliation_adjustment` rows;
  - UPDATE and DELETE are denied by grants (built, tested in CI).
- Capital never increases automatically (CLAUDE.md, S9-01).

## 7. Reconciliation (ADR-011, S4-12)
- The exchange is authoritative for balances, open orders and fills. Our tables record intent (signal, approval, client ID). Freqtrade's database is a cache.
- Reconciliation runs on start, every 60 s and on every fill.
- An explainable difference is an in-flight order or fee rounding. An unexplained difference raises **L2**.

## 8. Required evidence before any real capital
- Phase 4 boundary, fault-injection and adversarial suites green, with risk coverage of at least 80% (95% on financial calculations).
- The kill-switch drill passed on testnet.
- The watchdog drills passed.
- G3 signed by the owner, with A7 complete: external review, pen test, legal opinion and watchdog tests.

Paper-trading success is never permission for live trading.
