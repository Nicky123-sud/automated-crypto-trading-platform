# Glossary

| Term | Meaning in this project |
|---|---|
| Approval record | Row written by the risk service for every entry it approves, keyed by the deterministic client order ID. The watchdog flags any exchange order without one (ADR-003). |
| Approved / Provisional / Open | Decision labels (A9). Approved: the owner said so in writing. Provisional: a working assumption, never to be described as approved. Open: no value may be assumed. |
| C0 | Starting capital. Open until Sprint 8 (O3). Testnet runs use a stated test value. |
| Capital floor | C0 × (1 − max drawdown) = C0 × 0.90 (A4). Breaching it triggers L3. It is a trigger, not a guaranteed maximum loss. |
| Client order ID | Deterministic order identifier derived from the signal or kill event, the position and the attempt, so a retry looks the order up instead of duplicating it. |
| Cost doubling | Stress test in which fees, spread and slippage are doubled; a strategy must stay profitable (ADR-005). |
| Daily loss limit | 2% of start-of-day equity (A5). Breaching it triggers L1 until the reset (O12). |
| Deflated Sharpe ratio | Sharpe ratio adjusted for the number of strategy variants tried; controls selection bias (FR-17). |
| Dry-run | Freqtrade mode that places no real orders. Mandatory in every environment until the owner separately approves otherwise. |
| Exchange-side stop | `stop_loss_limit` order resting on Binance spot, so protection survives our own outage (FR-20, ADR-010). |
| Exposure cap | Limit on total and per-pair position value as a share of equity (FR-24). Values are set in Phase 4. |
| Fail closed | When a check cannot be done (timeout, error, missing data), the answer is "no new entry". Exits are never blocked. |
| Gate G1–G4 | Strategy and release gates; see [ACCEPTANCE_CRITERIA.md](ACCEPTANCE_CRITERIA.md). |
| Halt (persistent) | A `halt_state` row, seeded halted: one per account plus one platform row (migration 0002, ADR-012). Application roles can set a halt but only the table owner can clear one. Survives restarts and redeploys. |
| L1 / L2 / L3 | Kill-switch levels (ADR-007). L1 pauses entries; L2 persistent halt and cancel entries; L3 persistent halt and exit ladder. |
| Ledger | Append-only `capital_ledger` table. It reconciles to the exchange, which is authoritative. |
| Platform owner / Platform admin / Account owner / Viewer | Roles under A27 and ADR-012. The platform owner invites users and can halt every account. The platform admin runs operations without seeing any account's money or keys. An account owner manages their own account, with a hardware key for step-up actions. A viewer has read-only access to one account. |
| Account | The tenancy unit: one user's exchange connection, key, ledger, risk settings and halt. Data never crosses accounts. |
| Paper trading | Dry-run on live public prices using the backtest fill model (FR-18). It is not testnet trading and never permission for live trading. |
| Realism layer | Pessimistic fills, cost model and exact exchange precision wrapped around Freqtrade's backtester (ADR-005). |
| Reconciliation | Comparing exchange balances and orders with our database on start, every minute and on every fill; an unexplained difference triggers L2. |
| Sub-account | Exchange account the bot trades from. Its key cannot transfer or withdraw, so the vault is unreachable (ADR-002). |
| Sweep | Owner-executed transfer of realised, free USDT profit from the trading sub-account to the vault. Manual in v1; the split ratio is Open (O1). |
| Testnet | Binance spot testnet: exchange-like API with valueless funds. Keys are created and held by the owner; they never go into CI secrets. |
| Trade-permission gate | Pre-sizing check that the strategy, regime, volatility, spread, depth, data, exchange health, ML drift and edge (≥ 1.5× round-trip cost) all allow a trade. Cash is the default state (ADR-008). |
| tradecore | `libs/tradecore`: pure Python shared library for money, sizing, configuration ceilings, metrics and key checks. |
| Vault | Protected profits held outside the trading sub-account: the master account or a hardware wallet (ADR-002). |
| Watchdog | Independent monitor in a separate AWS account with a read-only exchange key. It may halt through our systems, never trade (ADR-004). |
