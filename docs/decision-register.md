# Decision register

Mirror of the Decision register tab in the planning blueprint (https://claude.ai/artifact/TTQWXFfixsuyBnsVKPe7zo). Last synced 2 Dec 2026.
**Approved** = stated in writing by the owner. **Provisional** = working assumption, not approved; never describe it as approved. **Open** = nobody may assume a value.

| ID | Decision | Status | Value or position | Needed by |
|---|---|---|---|---|
| A1 | Blueprint is the planning basis | Approved | Approved with eight amendments | Done |
| A2 | Authorised scope now | Approved | Planning and repository preparation only; no real money, production credentials, live deployment or financial transactions | Done |
| A3 | Risk per trade | Approved | 0.5% of equity | Done |
| A4 | Maximum drawdown | Approved | 10%; floor = starting capital x 0.90 | Done |
| A5 | Daily loss limit | Approved | 2% of start-of-day equity | Done |
| A6 | Starting and small-live capital | Approved | Deliberately undecided until Sprint 8 | Sprint 8 |
| A7 | Conditions before real capital | Approved | Independent security verification, legal review, watchdog testing, external penetration test | Before Gate G3 |
| A8 | Hard safety rules | Approved | Spot only, no leverage, no withdrawal permission, testnet/public data only in development | Done |
| A9 | Documentation labelling | Approved | Approved / Provisional / Open on every decision | Done |
| A10 | Roles and ownership | Approved | Nickson Onsombi holds every role; personal use, own funds; no third-party capital | Done |
| A11 | Code repository | Approved | Private GitHub repository under Nicky123-sud; owner controls collaborators | Done |
| P1 | Exchange for development | Provisional | Binance spot testnet; Kraken evaluated (ADR-004) | Sprint 1 |
| P2 | Trading pairs | Provisional | BTC/USDT, ETH/USDT | Sprint 3 |
| P3 | Execution engine | Provisional | Freqtrade, pinned, dry-run only (ADR-001) | Sprint 1 |
| P4 | Vault separation | Provisional | Trading sub-account; manual sweep by owner (ADR-002) | Sprint 4 |
| P5 | Risk engine independence | Provisional | Separate fail-closed service (ADR-003) | Sprint 4 |
| P6 | Watchdog authority | Provisional | Read-only exchange key; halt via our systems (ADR-004) | Sprint 6 |
| P7 | Backtest realism layer | Provisional | Pessimistic fills, cost model, cost-doubling stress (ADR-005) | Sprint 3 |
| P8 | Grid strategy | Provisional | Dropped from v1 (ADR-006) | Sprint 3 |
| P9 | Kill-switch ladder parameters | Provisional | See ADR-007 | Sprint 4 |
| P10 | Daily-loss reset | Provisional | 00:00 UTC | Sprint 4 |
| P11 | Trade-permission gate thresholds | Provisional | Edge >= 1.5x round-trip cost; strategy pause after 2% or 5 straight losses (ADR-008) | Sprint 4 |
| O1 | Profit split ratio | Open | No default; owner's explicit written approval required | Sprint 4 |
| O2 | Final exchange | Open | Must serve Kenya, sub-accounts, IP-locked keys; cancel-only preferred | Sprint 3 |
| O3 | Starting and small-live capital | Open | Undecided by design | Sprint 8 |
| O4 | Kill-switch rule when protected exits fail | Open | Market-sell remainder, or hold behind exchange stops | Sprint 4 |
| O5 | Written legal opinion | Open | Kenya VASP Regulations 2026; personal-use reading to confirm | Before Gate G3 |
| O7 | External independent code reviewer | Open | Must be external | Sprint 2 |
| O8 | Penetration-test provider and budget | Open | Not named | Sprint 7 |
| O9 | Tax treatment | Open | Not assessed | Sprint 8 |
| O10 | Floor ratchet | Open | Not decided | Sprint 4 |
| O11 | Hosting budget and Gate G3 tolerances | Open | Proposals: $80/month; paper within 30% of backtest, slippage within 2x model | Sprint 6 |
