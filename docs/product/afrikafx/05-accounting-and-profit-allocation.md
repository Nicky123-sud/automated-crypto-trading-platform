# 5. Financial accounting and profit allocation specification

**Status: PROPOSAL, not approved, except the average-cost and realised-P&L formulas in section 5.3 (Approved, A71, 24 Dec 2026).** It extends [FINANCIAL_SAFETY_SPEC.md](../../architecture/FINANCIAL_SAFETY_SPEC.md)
sections 3, 6 and 7 and refines S4-13 (#71). The allocation percentages are **not decided**: the owner's
proposed 50 / 30 / 20 needs the owner's written decision and each account owner's (investor's) approval for their
own account (PD-1). The earlier two-way split (O1, including any 50/50 ratio) also never had written approval and
has no default. Until a policy is approved, **no allocation and no sweep instruction is produced.**

## 5.1 Principles

1. **Accounting only.** An allocation is a record and an instruction. The platform never withdraws or transfers
   funds; no key with withdrawal or transfer permission is accepted (A8, ADR-002). The owner (or each account
   owner) moves money by hand on the exchange and then confirms the amount moved.
2. **Realised only.** Unrealised gains are never allocated.
3. **Losses first.** Profit is distributable only above the realised high-water mark (losses are recovered first).
4. **Core capital first.** Nothing is allocated away while the account, after setting aside outstanding
   allocations, is below its starting capital C0.
5. **Limits are untouched.** Allocation and reinvestment never change the 0.5% / 2% / 10% limits, C0, the base
   floor, or the ratchet (A45). Compounding happens only because sizing is 0.5% of eligible equity (A3).
6. Decimal arithmetic, amounts rounded **down** to 0.01 USDT; idempotent runs; append-only records; per account
   under RLS; no total that mixes accounts.

## 5.2 Equity and balances (per account, quote currency USDT)

| Symbol | Definition | Source |
|---|---|---|
| `E` | Equity: free plus locked balances of every asset, marked at the latest valid price (<= 30 s); **unknown** if any mark is stale or the exchange is unreachable | S4-03 `equity.py` (built) |
| `Q_free` | Free USDT balance on the exchange | exchange, via the reconciler |
| `C0` | Starting capital, set by the owner with step-up | `/capital/starting` (built) |
| `F` | Effective floor `max(C0 x 0.90, stored floor, ratchet floor)` | `capital.py` (built) |
| `O` | Outstanding allocations: reserve and withdrawal amounts instructed but not yet confirmed as moved | allocation tables (new) |
| `E_elig` | **Eligible trading equity** `E - O`; the base for sizing (AFX-07) and for exposure caps | new input to S4-04 |

## 5.3 Fills, fees and positions

- A fill records quantity, price, fee amount, fee asset and the exchange trade id (unique). Source: the exchange
  (ADR-011); PR #219's `fills` table.
- **Fees in USDT** are taken as recorded. **Fees in the base asset** reduce the quantity received. **Fees in BNB**
  are converted at the BNB/USDT mark at the fill time; the rate used is stored on the posting.
- **Average cost** per position (Approved, A71): `avg = (sum of buy quantity x price + buy fees in USDT) / quantity held`. Spot,
  long only, so a position is a positive quantity of the base asset.
- **Realised P&L** of a sell fill (Approved, A71): `qty_sold x price - sell_fee_usdt - qty_sold x avg`.
- **Unrealised P&L**: `qty_held x mark - qty_held x avg`. Shown, never allocated.
- Postings to `capital_ledger` (types already allowed by migration 0001): one `realised_pnl` row per sell fill
  (net of its own sell fee and of the buy fees inside `avg`), one `fee` row per fill for reporting (marked
  `details.included_in_pnl = true` so it is never subtracted twice), `reconciliation_adjustment` for explained
  differences, `reversal` for corrections. Rows are never edited.

## 5.4 Periods

Weekly allocation period ending Monday 00:00 UTC (PD-4), the same UTC clock as the daily reset (A44). Daily,
weekly and monthly performance reports use the same UTC boundaries.

## 5.5 Distributable net profit

- `R(t)`: cumulative realised net P&L since the account's first approved policy: the sum of `realised_pnl` and
  `reconciliation_adjustment` rows, minus `reversal` corrections. Deposits and withdrawals are not P&L.
- `H`: the realised high-water mark: the value of `R` already allocated. Starts at `R` on the policy's effective
  date (profit made before a policy exists is not allocated retroactively).
- `D = max(0, R(t) - H)`. A loss lowers `R` below `H`, so nothing is distributable until it is recovered.
- Caps, in order:
  1. Liquidity: `D1 = min(D, Q_free - O)`.
  2. Core capital first: if `E - O - D1 < C0`, then `D2 = max(0, E - O - C0)` rounded down, else `D2 = D1`.
  3. `D_eff = round_down(max(0, D2), 0.01)`.
- `H_new = H + D_eff`. The part of `D` not allocated because of a cap stays above `H` and is considered next period.

**No run** (the run is recorded as `skipped` with its reason, and `H` is unchanged) when: no approved policy;
any halt (L1, L2 or L3) on the account or platform; `E` or `Q_free` unknown; the last reconciliation is not clean
or older than 24 hours; an earlier instruction is unconfirmed for more than 14 days (proposal); or `D_eff = 0`.

## 5.6 Allocation calculation

With an approved policy `(r, s, w)` in percent, each with two decimals, `r + s + w = 100.00` exactly:

```
reserve     = round_down(D_eff x s / 100, 0.01)
withdrawal  = round_down(D_eff x w / 100, 0.01)
reinvest    = D_eff - reserve - withdrawal        # the rounding remainder stays in the account
```

- **Reinvest**: no movement. The amount stays in the trading sub-account and is tracked as cumulative reinvested
  profit. It is "subject to independent risk approval" because every trade it funds still goes through the risk
  service, sized on `E_elig`. It **never** raises `C0` or the base floor (PD-5); a capital change is S9-01 (#105),
  owner-only.
- **Reserve**: a sweep instruction. Recommended (PD-3): swept by hand to the vault (master account or hardware
  wallet, ADR-002), recorded as reserve. Alternative: left in the sub-account but kept in `O`, so it is never traded.
- **Withdrawal allocation**: a sweep instruction to the vault, marked as available for the owner to withdraw.
  The actual withdrawal from the vault is outside the platform; the owner may record it for the history.

Worked example (illustrative numbers only, not results): policy 50 / 30 / 20, `C0 = 1000.00`.
Week 1: `R = 60.00`, `H = 0`, `Q_free = 500.00`, `E = 1045.00`, `O = 0`: `D_eff = 60.00`; reserve 18.00,
withdrawal 12.00, reinvest 30.00; `H = 60.00`; `O = 30.00` until confirmed. Week 2: realised -40.00, `R = 20.00 < H`:
no allocation. Week 3: realised +70.00, `R = 90.00`, `D = 30.00`: reserve 9.00, withdrawal 6.00, reinvest 15.00.

## 5.7 Effect on risk

`E_elig = E - O` is the equity passed to sizing and exposure caps, so outstanding allocations are never traded.
The daily loss check (S4-05) and the floor check (S4-03) keep using `E`; a confirmed sweep lowers `E`, so the
start-of-day snapshot after a sweep is the new base, and the daily loss rule treats a confirmed sweep (a
`sweep_confirmed` row on that day) as a transfer, not a loss (to specify in S4-13; test T-12).

## 5.8 Approvals and roles

| Action | Who | Control |
|---|---|---|
| Propose a policy | Account owner (platform owner for their own account) | Audited |
| Approve a policy, change one | Account owner with WebAuthn step-up; the platform owner must also approve the platform-wide rules | Step-up, audit; takes effect next period, never retroactively |
| Run the allocation | Scheduled job (`trading_app` role, insert only) | Idempotent |
| Confirm a sweep, record a withdrawal request | Account owner with step-up | Enters the amount actually moved; difference shown |

## 5.9 Records (new tables; `capital_ledger` keeps its CHECK list)

- `allocation_policies`: `account_id`, `version`, `reinvest_pct`, `reserve_pct`, `withdrawal_pct` (NUMERIC(5,2),
  CHECK sum = 100.00, each >= 0), `status` (`proposed`, `approved`, `retired`), `approved_by`, `approved_at`,
  `effective_from`. One approved policy per account at a time.
- `allocation_runs`: `account_id`, `period_end` (UNIQUE with `account_id`: the idempotency key), `policy_version`,
  `R`, `H_prev`, `D`, `Q_free`, `E`, `O`, `C0`, `D_eff`, `H_new`, `status` (`allocated`, `skipped`), `skip_reason`.
- `allocation_lines`: `run_id`, `bucket` (`reinvest`, `reserve`, `withdrawal`), `amount`, `state`
  (`recorded` for reinvest; `instructed`, `confirmed`, `confirmed_with_difference` for sweeps).
- `capital_ledger`: one `sweep_instruction` row per instructed line and one `sweep_confirmed` row per
  confirmation, with `details.bucket` and `details.run_id`.
- All tables: `account_id` NOT NULL, forced RLS, `trading_app` INSERT and SELECT only, writes through
  `SECURITY DEFINER` functions as in 0017, cross-account isolation tests. This is a migration that adds RLS policies,
  so it is a **critical** PR (#125 list).

## 5.10 Reconciliation

- Every minute and on every fill (S4-12): ledger-implied USDT and asset balances against the exchange.
- Weekly before the run: `C0 + deposits - withdrawals + R - confirmed sweeps` against `E` with open positions
  marked; differences beyond fee rounding raise L2 and block the run.
- After a confirmation: the next reconciliation must see `Q_free` fall by the confirmed amount; otherwise L2.

## 5.11 Idempotency

`(account_id, period_end)` is unique; a rerun returns the stored run. Sweep confirmations carry a request id; a
repeat is a no-op. `H` is derived from stored runs, never from a mutable counter.

## 5.12 Audit events

`allocation_policy_proposed`, `allocation_policy_approved`, `allocation_policy_retired`, `allocation_run_allocated`,
`allocation_run_skipped` (with reason), `sweep_instructed`, `sweep_confirmed`, `sweep_difference`,
`withdrawal_request_recorded`; each in `audit_log` with the hash chain (S2-06).

## 5.13 Tests (known answers; financial coverage >= 95%)

T-01 sum not 100.00 refused (99.99, 100.01). T-02 unrealised gain never allocated. T-03 loss after allocation blocks
the next until recovered (worked example). T-04 liquidity cap; the remainder carried. T-05 core-capital-first cap.
T-06 halted, unknown equity, unclean reconciliation each skip with the right reason. T-07 rerun of a period is a
no-op. T-08 rounding: three lines sum exactly to `D_eff`, all rounded down. T-09 BNB fee conversion and base-asset
fee. T-10 `E_elig` sizing is never larger than with `E`. T-11 allocation never changes `C0`, floor or limits.
T-12 a confirmed sweep does not trigger the daily loss pause. T-13 confirmation by a non-owner refused; step-up
required. T-14 another account's rows unreadable and unwritable (RLS).

## 5.14 Superseded and open items

- O1 (two-way "profit split ratio") is **superseded in scope** by the three-way policy if the owner accepts PD-1; the
  O1 row stays in the register as history. FR-26 and FR-27 remain; FR-26 is reworded to "allocation policy".
- Open: PD-1 percentages and structure; PD-3 reserve location; PD-4 period; PD-5 C0 never changed by
  reinvestment; PD-6 skip conditions; the 14-day unconfirmed-instruction rule.
