# 1. AfrikaFX product requirements document

**Status: PROPOSAL.** It restates and extends [requirements-mapping.md](../../requirements-mapping.md) (FR-01 to
FR-34, NFR-01 to NFR-10, NEW-1 to NEW-8), which keeps its IDs. New requirements here are numbered **AFX-xx** and
each names the FR it extends. The decision register wins on any conflict.

## 1.1 Product

AfrikaFX is a private, invite-only platform on which each user runs automated spot-trading strategies on **their
own** exchange account, with an independent risk engine, full reconciliation and accounting, and an owner
dashboard. The platform never holds, pools or moves anyone's funds (A27, ADR-012).

**The investor's question**, "trade, track crypto performance without losing the core capital and plough profits
to the account 24/7", is translated as:

> Monitor the approved markets continuously; enter only trades that a validated strategy proposes and the
> independent risk engine approves; protect every position with an exchange-side stop; stop new entries before
> the daily-loss limit or the capital floor is crossed; reconcile every order, fill and balance with the
> exchange; account for realised profit; and allocate realised net profit by an owner-approved policy, without
> ever moving money automatically.

"Without losing the core capital" means **capital-floor and drawdown controls**: no new entries when equity is
at or below the floor (C0 x 0.90, raised by the optional upward ratchet, A45), a 2% daily pause, 0.5% risk per
trade. It is **not** a guarantee. Gaps, failed limit stops, exchange outages or venue failure can cause losses
beyond these levels (see [06](06-risk-and-failure-register.md)).

## 1.2 Business objectives (in priority order, the owner's list)

1. Capital protection and risk management. 2. Accurate financial accounting. 3. Reliable execution and position
management. 4. Evidence-based strategies (G1, G2, G3). 5. Responsible profit allocation and compounding.
6. Autonomous operation and recovery. 7. Transparent reporting. 8. Owner control and security.

## 1.3 Users and roles (ADR-012)

| Role | Who | Can |
|---|---|---|
| Platform owner | The owner (only authority for live trading and emergency recovery) | Everything below; platform-wide halt; approves strategy configurations, allocation policies, capital changes |
| Platform admin | Invited by the owner | User administration; never another account's keys or money |
| Account owner | An invited user | Their own key, their stricter limits, their halt, their allocation policy (within platform rules), their withdrawals done by hand on the exchange |
| Viewer | Read-only | Their account's dashboards |

## 1.4 Use cases

UC-1 Owner connects a testnet key; the key check refuses withdrawal, transfer or margin permission.
UC-2 A strategy signals; the risk engine approves or refuses with a reason; an approved entry is placed with an
exchange-side stop. UC-3 A fill arrives; the position, P&L and ledger update; reconciliation confirms.
UC-4 The day loses 2%; entries pause until 00:00 UTC; exits continue. UC-5 Equity reaches the floor; L3 blocks
entries, cancels pending entries, keeps protective stops, never market-sells automatically (A53).
UC-6 Weekly allocation computes reinvest / reserve / withdrawal amounts from realised net profit; the owner sweeps
by hand and confirms the amount moved. UC-7 The owner asks "why did nothing trade today?" and sees each refusal
reason. UC-8 The service restarts; it reconciles before allowing any entry. UC-9 Monthly report.

## 1.5 Functional requirements (by the owner's domains A to N)

Domains A to N are listed with status in [04](04-capability-matrix.md). The requirements below are the ones that
are new or sharpened by this directive; everything else is already in FR/NFR/NEW.

| ID | Requirement | Extends | Acceptance (summary) |
|---|---|---|---|
| AFX-01 | Exactly one component submits orders to a venue for a given account (ADR-014) | FR-19, ADR-001 | A test proves the platform client has no place path reachable from strategy, risk or API code |
| AFX-02 | Market data quality gate: stale, gapped or out-of-sync data blocks new entries for that pair | FR-25 | Stale > 2 candle intervals refuses with `market_data_stale` |
| AFX-03 | Every refusal has a machine reason and a human sentence ("not trading because") | NEW-4, S4-06 | Every reason code maps to text; UI shows the latest per strategy and pair |
| AFX-04 | Position service: quantity, average entry (fees included), realised and unrealised P&L per position, from fills | FR-08, FR-19 | Known-answer tests; reconciles to exchange balances |
| AFX-05 | Allocation policy per account: reinvest, reserve and withdrawal percentages totalling exactly 100%, versioned, owner-approved with step-up | FR-26 | Policies not summing to 100.00% are refused; every change audited |
| AFX-06 | Allocation computed only from realised, net-of-fee profit above the realised high-water mark, capped by free quote balance | FR-26, FR-27 | See [05](05-accounting-and-profit-allocation.md) tests T-01 to T-14 |
| AFX-07 | Eligible trading equity excludes unswept reserve and withdrawal allocations; sizing uses it | FR-21, FR-23 | Sizing with an allocation outstanding is smaller, never larger |
| AFX-08 | Reinvestment never raises C0, the floor base or any limit automatically | CLAUDE.md, S9-01 | Test: allocation leaves C0 and floor unchanged |
| AFX-09 | No automatic withdrawal or transfer anywhere; no key with those permissions accepted | ADR-002, A8 | Keycheck tests; no transfer endpoint exists |
| AFX-10 | Performance analytics daily, weekly, monthly per account, strategy and asset, from reconciled data only | FR-08, NEW-3, FR-30 | Values match the ledger; never a total across accounts |
| AFX-11 | Every displayed value labelled live market data, testnet, simulated or unavailable; nothing fabricated | A40, TD-26 | UI tests |
| AFX-12 | Recovery: on start, after any outage, reconcile before any entry; entries stay blocked until clean | NFR-01, S4-12 | Restart test with an order in flight |

## 1.6 Non-functional requirements

Keep NFR-01 to NFR-10 and the approved constraints: Python 3.12, Decimal for money, idempotent orders,
reconciliation on start, every minute and every fill, RLS on every per-account table, risk coverage >= 80%
(financial >= 95%), signal to order < 2 s, 99.5% monthly uptime target once hosted, all timestamps UTC.

## 1.7 Exclusions (v1)

Live trading, real money, production keys or infrastructure (each needs separate written approval); futures,
margin, leverage, DEX, grid (ADR-006), third-party or pooled funds, withdrawals and transfers by the platform,
automatic capital increases, ML authorising trades, TradingView webhooks (FR-33) and a second exchange (FR-34)
until scoped.

## 1.8 Product acceptance

The product is "ready for a real-money pilot" only when G1, G2 and G3 have formal pass assessments signed by the
owner, the external code review (O7) and pen test (O8) findings are fixed, the legal opinion (O5, O22) exists and
the owner gives separate written approval (S8-03). Until then AfrikaFX is testnet and paper only.
