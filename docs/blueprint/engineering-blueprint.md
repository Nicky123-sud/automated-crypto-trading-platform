# Trading Platform Engineering Blueprint

Dec 2, 2026 · @Nickson Onsombi

**Status:** approved as the planning basis on 2 Dec 2026, with eight amendments. Only planning and repository preparation are authorised: no real-money trading, production credentials, live deployment or financial transactions. Every decision is labelled **Approved**, **Provisional** (a working assumption you have not approved) or **Open** in the Decision register tab, which overrides this tab where they differ.

## Summary and decisions needed

The SDLC document (1 Nov 2026) is a sound base and implementation can start, but only after six design changes and nine owner decisions. No code repository exists yet, so this report treats the uploaded document plus your directive as the approved specification, and proposes what the repository must contain on day one. No code has been written.

**Six design changes I recommend before approval.** Each is argued in the Design challenges section.

1. **Physically separate the vault.** Trade from a Binance-style sub-account whose API key cannot move funds. Profits are swept to the master account or a hardware wallet by the Owner (manual in v1), never by any key the trading engine holds.
2. **Add an independent watchdog** on separate infrastructure with a read-only view of the exchange and authority only to halt and cancel, never to place orders. Only Kraken can enforce cancel-only at the exchange. Elsewhere the watchdog gets no exchange cancel authority and halts through our own systems (ADR-004).
3. **Add an execution-realism layer to backtesting.** Freqtrade's backtester fills limit orders at the exact price touched and does not model spread, partial fills or latency. We add pessimistic fill rules, a calibrated slippage model and record live order-book data from day one.
4. **Drop the classic Grid strategy from v1.** Freqtrade supports one open entry and one open exit order per trade, so a true resting-order grid does not fit. Replace it with a range mean-reversion strategy, or run grid later on a different engine.
5. **Make "do not trade" the default state.** A trade-permission gate in the risk engine requires a validated strategy, a suitable regime, healthy data and an expected edge larger than round-trip costs. Otherwise the system stays in cash.
6. **Upgrade three requirements to Must:** Owner approval for live config changes (FR-32), a full performance-metrics set replacing win rate (FR-08), and independent security review before any live capital.

**Decisions only you can make.** Sprint 1 can start with the defaults shown; none of them commit real money.

| # | Decision | Default I will assume until you decide |
| --- | --- | --- |
| D1 | Exchange (must serve Kenyan users, offer sub-accounts, a spot testnet and IP-locked keys) | Provisional: Binance testnet for development; Kraken if an exchange-enforced cancel-only watchdog key is required (ADR-004) |
| D2 | Starting capital C0 and small-live amount | Not needed until Sprint 8 |
| D3 | Maximum drawdown, daily loss limit, risk per trade | Approved 2 Dec 2026: 0.5% risk per trade, 10% max drawdown, 2% daily loss limit |
| D4 | Profit split ratio and sweep method (manual to master, or withdrawal to hardware wallet) | Open: split ratio needs the capital owner's written approval, no default. Manual sweep is provisional |
| D5 | Kill-switch behaviour: market-sell everything, or cancel orders and halt while holding positions | Provisional: staged exit ladder with escalation (Architecture tab) |
| D6 | Hosting budget ceiling (the watchdog and a second AWS account add roughly $5 to $15 a month) | Raise NFR-09 from $60 to $80 a month |
| D7 | Legal setup: you trade your own account, or a developer operates it for a client | Approved (A10): personal use, own account, own funds, one owner in every role; legal review still mandatory before real capital |
| D8 | Budget for an external penetration test before live capital | One test before Gate G3 |
| D9 | Trading pairs | BTC/USDT and ETH/USDT only in v1 |

## 1. Project understanding report

The goal is a self-hosted, unattended spot-trading bot for one capital owner on one exchange, which caps losses at a written limit and ring-fences profits. It is not a product for other investors, and it does not promise that capital cannot be lost.

**What is approved in the document (1 Nov 2026).**

- **Scope:** spot only, one exchange, 3 to 6 major USDT pairs, no leverage, futures, DEX, mining, mobile app or third-party money.
- **Engine:** Freqtrade (Python 3.12, CCXT) for exchange connectivity, order handling, dry-run and backtesting. Custom services wrap it: a risk and capital engine, an ML filter (LightGBM via FreqAI), a FastAPI backend and a Next.js dashboard.
- **Data:** PostgreSQL with TimescaleDB for candles, Redis for live prices and pub/sub, S3 for backups and models. Ten core tables, including an append-only audit log and a capital ledger.
- **Risk rules:** 1% risk per trade sized by stop distance (now 0.5%, approved), a 3% daily loss limit (now 2%, approved), a capital floor at C0 × (1 − max drawdown) that triggers a kill switch, exposure caps, a 30-second stale-data pause, and an exchange-side stop-loss on every entry.
- **Capital rules:** a weekly profit split moves a share of profit to a vault and compounds the rest, with an optional ratchet that raises the floor.
- **ML role:** a filter only. It scores strategy signals with triple-barrier labels and walk-forward validation, and a new model is promoted only if it beats the current one out of sample.
- **Delivery:** nine two-week sprints (about 18 weeks) in five gated stages: dashboard, backtesting, paper trading, small live, then scale. Real money enters at Sprint 8, after Gate G3.
- **Hosting:** one Graviton EC2 server with an Elastic IP, Secrets Manager, CloudWatch and SES, for about $35 to $60 a month.
- **Requirements:** 34 functional (28 Must) and 10 non-functional requirements, FR-01 to FR-34 and NFR-01 to NFR-10.

**What your directive adds on top of the document.** Decimal-safe arithmetic, idempotent orders, exchange-to-database reconciliation, persistent halts that need Owner approval, a risk engine that independently approves every order, 80%+ risk-engine coverage, pinned dependencies, migrations, and a per-task completion report. It also adds the five design demands and the "know when not to trade" principle, assessed in the next section.

**Context that changed since the document was written.**

- Kenya's VASP Regulations were gazetted on 22 July 2026, and the transition period for existing providers ended on 4 November 2026. CBK and CMA told providers to apply on 13 November 2026, and no public licence register was found as of mid-November ([TechTrendsKE](https://techtrendske.co.ke/2026/11/15/kenya-opens-licensing-for-crypto-firms-as-vasp-rules-take-effect/), [Blockwisely](https://blockwisely.com/news/kenya-crypto-licensing-deadline-2026/)). Trading your own funds is not a licensed activity in itself, but a developer operating the bot for a client may fall under CMA broker or manager categories. The legal opinion in section 3.4 of the document is therefore now a hard gate, not a recommendation.
- TechTrendsKE also reports that Binance suspended withdrawals for about two days in October 2026 after a hack. I have not verified this independently, but it strengthens the case for keeping the vault off the exchange.

## Design challenges

All five of your additions are justified, and each one exposes a gap in the document that changes the architecture. Below is the gap, the evidence, and what I recommend.

### A1. Physical separation of protected profits

**Gap.** The document's vault is a row in `capital_ledger`. The trading key can still trade that USDT, so a bug, a bad strategy or a stolen key can spend it.

**Evidence.** Binance offers sub-accounts to all users who complete KYC and 2FA (up to five for regular users). Only the master account can move assets between master and sub-accounts ([Binance FAQ](https://www.binance.com/au/support/faq/360020632811)). Keys default to read-only, withdrawals must be enabled in the UI, and IP restrictions are recommended ([Binance sub-account docs](https://developers.binance.com/docs/sub_account)). Bybit and OKX have equivalent sub-account API keys ([Bybit](https://bybit-exchange.github.io/docs/v5/user/create-subuid-apikey), [OKX](https://www.okx.com/help/step-by-step-guide-to-managed-trading-sub-accounts)).

**Recommendation.**

1. The bot trades from a dedicated sub-account. Its only key has read and spot-trade permission, no transfer or withdrawal, and is IP-locked. It cannot see or reach the vault.
2. The vault is the master account balance, or better, a hardware wallet the Owner controls.
3. In v1 the sweep is manual. The weekly split job computes an instruction ("move 42.17 USDT"), and the Owner executes it in the exchange app and confirms it in the dashboard. The ledger reconciles against the sub-account balance.
4. Automating the sweep later needs a master key with transfer permission. That key can also move vault funds back into trading, so it must live in a separate AWS account, run one fixed job, and never be readable by the engine. I recommend not automating it in v1.
5. Sweep only realised, free USDT: min(P, free USDT in the sub-account), never equity tied up in open positions. The document's formula P = equity − B would try to move money that is still in coins.

### A2. Independent watchdog

**Gap.** The document's kill-switch watcher runs inside the same stack it is watching. If the engine hangs, the server dies or the engine's view of equity is wrong, the watcher fails with it.

**Recommendation.** A small separate process on separate infrastructure (a scheduled Lambda in a second AWS account, or at minimum a second small instance).

- **Inputs:** its own read-only exchange key, the engine heartbeat, and the price feed timestamp. It computes equity from the exchange, not from our database, so it catches a lying or stale engine.
- **Detects:** abnormal loss rate, floor proximity, stale prices, order error bursts, a silent engine, unexpected open orders, and a balance mismatch with the ledger.
- **Authority:** halt new entries (engine API and a persistent halt flag) and cancel open orders. Checked 2 Dec 2026: only Kraken offers a separate cancel-only API permission; Binance, Bybit and OKX bundle cancelling with order creation (ADR-004). It may never open or increase a position. Flattening positions stays with the risk engine's kill switch or the Owner.
- **Escalation:** Telegram and email to the Owner, plus SMS if the engine is unreachable for 5 minutes.
- **Proof:** monthly drills, including killing the engine mid-trade and feeding a frozen price.

### A3. Realistic trading simulation

**Gap.** Freqtrade's backtester has only candle data. Limit orders fill at the exact price once touched, and unfilled orders, spread and slippage are not modelled ([Backtesting traps](https://brookmiles.github.io/freqtrade-stuff/2021/04/12/backtesting-traps)). Partial fills and latency are not modelled either.

**Recommendation.** Keep Freqtrade for v1, because our strategies are candle-based (NFR-02 allows 2 seconds), and add a realism layer around it.

- **Pessimistic fill rules:** a limit order fills only if price trades through it by at least one tick, entries execute one candle late, and intra-candle stop and target order assumes the worst case.
- **Cost model:** maker and taker fees from the exchange's tier table, half-spread per side, and slippage as a function of order size against recent volume and ATR. Precision, step size and minimum notional are applied exactly.
- **Calibration:** from day one we record L2 order-book snapshots and trades for our pairs. Paper and small-live fills are compared with modelled fills, and Gate G3 fails if the gap exceeds tolerance.
- **Stress test:** every strategy must stay profitable with costs doubled. A strategy that only works under idealised fills is rejected.
- **Later option:** NautilusTrader supports L2 and L3 order-book simulation, partial fills and queue-position tracking ([NautilusTrader docs](https://nautilustrader.io/docs/latest/concepts/backtesting/fill-prices-and-matching/)). It is the upgrade path if we move to faster or order-book strategies, but it is not needed for v1.

### A4. Independent security verification

**Gap.** The document lists pip-audit, Trivy and OWASP ZAP, all run by the same pipeline Claude Code writes. Nothing reviews the reviewer.

**Recommendation.** Four layers, and none relies only on the authoring AI.

- **Automated, third-party rules:** CodeQL and Semgrep (static analysis), Bandit (Python), gitleaks (secrets), pip-audit and npm audit (dependencies), Trivy (images), Checkov (Terraform), OWASP ZAP (dashboard). These fail the build.
- **Human review:** a human engineer other than the author approves every change to the risk engine, order execution, key handling and auth. Branch protection enforces this.
- **Adversarial tests:** written as a separate suite with explicit attacker goals, such as making the bot trade vault funds, bypassing the risk engine, replaying an order, enabling live trading without the Owner, or logging a secret.
- **External penetration test** of the dashboard, API and AWS setup before Gate G3 (decision D8).

### A5. Performance measured properly

**Gap.** FR-08 lists win rate, and Gate G1 uses profit factor only. Win rate alone rewards strategies that take many small wins and a few large losses.

**Recommendation.** One metrics library, used identically by backtest, paper, live and dashboard.

- Net P&L after all fees and slippage, CAGR, maximum drawdown and its duration, profit factor, Sharpe, Sortino and Calmar ratios, expectancy per trade, exposure (% of time in market), turnover, average holding time, and fees as a % of gross profit.
- Results split by market regime and by pair.
- Compared against two baselines: holding cash, and buying and holding BTC.
- A deflated Sharpe ratio for any strategy chosen from many tried variants, which extends the Bailey et al. overfitting control the document already cites.

### A6. A system that knows when not to trade

**Gap.** The document pauses on stale data, gaps and exchange errors, but otherwise assumes trading is the normal state.

**Recommendation.** Make cash the default. The risk engine gets a **trade-permission gate** that must pass before any sizing, and every refusal is logged with its reason.

- The strategy has passed its gates and is not in its own drawdown circuit breaker (for example, paused after a strategy-level loss of 2% or 5 consecutive losses).
- The current regime is one the strategy was validated in.
- Volatility is inside the validated band, and the spread and order-book depth are within limits.
- Data is fresh, the exchange is healthy, and no maintenance window is active.
- The ML model, if used, has not drifted.
- The expected edge exceeds the round-trip cost (fees plus spread plus slippage) by a margin, for example 1.5×.

The dashboard shows a "Not trading because…" panel, so a quiet bot is visibly a deliberate state, not a broken one.

## 2. Repository assessment

No repository exists yet, so there is no existing code to inspect, overwrite or preserve. Nothing is connected to this project, CLAUDE.md does not exist and there is no /docs folder. Sprint 1 starts by creating a private GitHub repository with this layout, which follows the document's monorepo plan (section 6.3) plus the new watchdog, risk and shared-library modules.

```text
/
  CLAUDE.md               rules for Claude Code: the directive, security never-list, workflow, report format
  README.md
  docs/
    sdlc-project-document.md   the approved 1 Nov 2026 document, converted
    blueprint.md               this report, once approved
    adr/                       one decision record per architectural choice (ADR-001 Freqtrade, ADR-002 vault separation ...)
    requirements.md            FR/NFR register with status and test links
    progress-register.md       per-task reports (objective, files, tests, findings, next task)
    runbooks/                  kill switch, key compromise, exchange outage, restore
  libs/
    tradecore/            shared, pure Python: Decimal money types, exchange precision rules, metrics library, schemas
  risk/                   independent risk and capital engine service (FastAPI, own tests, 80%+ coverage)
  engine/                 Freqtrade user_data: config templates, strategies, risk-gate callbacks
  backtest/               realism layer: fill rules, cost model, stress and Monte Carlo runners
  ml/                     features, labelling, training, model registry (FreqAI integration)
  watchdog/               independent monitor, deployed separately
  api/                    FastAPI backend: auth, 2FA, RBAC, audit, WebSocket relay
  web/                    Next.js + TypeScript dashboard
  db/migrations/          Alembic migrations (Postgres + TimescaleDB)
  infra/                  Terraform (main account and watchdog account), Docker Compose
  tests/                  cross-service integration, chaos, adversarial and Playwright suites
  .github/workflows/      CI: lint, types, tests, coverage gates, security scans, image build
```

**Repository rules from day one.** The main branch is protected and needs a passing CI and one human approval for anything under `risk/`, `engine/`, `watchdog/`, `libs/tradecore/` or `api/auth`. Dependencies are pinned with lock files (uv for Python, pnpm for web). A pre-commit secret scan runs, and `.env` files are ignored. No production credentials exist anywhere in the repository or CI; development uses public data and exchange testnet keys only.

## 3. Requirements-to-architecture mapping

*Superseded on 2 Dec 2026 by the Requirements mapping tab, which maps all 44 requirements one by one. This section is kept as the original proposal.*

Every requirement in the document maps to one owning module; seven new requirements (marked NEW) come from your directive and the design challenges. With no code yet, this maps requirements to the planned modules in section 2 and the sprint that builds them.

| Requirements | Owning module | Sprint | Change from the document |
| --- | --- | --- | --- |
| FR-01, FR-02 auth, 2FA, roles | `api/` | 2 | Add a third role split: Owner approves live trading and restarts; Admin cannot |
| FR-03, FR-04 exchange key, permission check | `engine/`, `libs/tradecore/` | 1 | Check also that the key cannot transfer, and that it belongs to the trading sub-account |
| FR-05, FR-06 live prices, 3+ years of candles | `engine/` downloader, `db/` | 1 | Add L2 order-book and trade recording (A3) |
| FR-07 to FR-09 dashboard views | `web/`, `api/` | 2, 6 | FR-08 uses the full metrics set (A5); add a "Not trading because" panel (A6) |
| FR-10 strategies | `engine/strategies` | 3 | Grid replaced by range mean-reversion in v1 |
| FR-11 strategy config from UI | `api/`, `web/` | 3 | Live effect only after Owner approval (FR-32) |
| FR-12 regime detector | `risk/` permission gate, `ml/` | 5 | Upgrade Should to Must: the permission gate depends on it |
| FR-13 to FR-15 ML filter, retraining, registry | `ml/` | 5 | FR-13 and FR-14 become conditional Must: ML ships only if it beats the unfiltered strategy out of sample |
| FR-16, FR-17 backtest and walk-forward | `backtest/` | 3 | Realism layer, cost doubling stress, deflated Sharpe (A3, A5) |
| FR-18 paper trading | `engine/` dry-run | 6 | Paper uses the same fill model as backtest, for calibration |
| FR-19, FR-20 execution, partial fills, reconciliation, exchange stops | `engine/`, `risk/` reconciler | 4 | Idempotent client order IDs; reconcile on start and every minute |
| FR-21 to FR-25 risk rules | `risk/` | 1 (core math), 4 (service) | Add the trade-permission gate before sizing (A6) |
| FR-26, FR-27 profit split, vault | `risk/` capital ledger | 4 | Vault becomes physical: master account or hardware wallet, Owner-executed sweep (A1) |
| FR-28 alerts | `api/` notifier, `watchdog/` | 6 | Watchdog alerts on a separate path |
| FR-29 emergency stop | `api/`, `engine/`, `watchdog/` | 6 | Halt is persistent across restarts |
| FR-30 monthly report | `api/` | 7 | None |
| FR-31 audit log | `api/`, `db/` | 2 | Append-only enforced in the database (no UPDATE or DELETE grants) |
| FR-32 Owner approval of config | `api/` | 3 | Upgrade Should to Must |
| FR-33, FR-34 TradingView, second exchange | none in v1 | later | Unchanged (Could) |
| NEW-1 independent watchdog | `watchdog/`, `infra/` | 6 | A2 |
| NEW-2 execution realism and calibration | `backtest/` | 3, 7 | A3 |
| NEW-3 full performance metrics | `libs/tradecore/metrics` | 1 | A5 |
| NEW-4 trade-permission gate | `risk/` | 4 | A6 |
| NEW-5 independent security verification | `.github/`, process | 1 onward | A4 |
| NEW-6 Decimal arithmetic, idempotent orders | `libs/tradecore/` | 1 | Directive section 5 |
| NEW-7 persistent halt needing Owner restart | `risk/`, `api/` | 4 | Directive section 5 |
| NFR-01 to NFR-10 | `infra/`, all services | 1, 6 | NFR-09 cost ceiling to be raised for the watchdog (D6) |

## 4. Architecture compliance assessment

The document's architecture meets 6 of the directive's 14 rules as written, partly meets 6 and misses 2. The largest gap is that the "independent" risk engine is wired through Freqtrade callbacks inside the engine process, so its independence is a convention, not an enforced boundary.

| Directive rule | Document as written | Verdict | Fix |
| --- | --- | --- | --- |
| Every order independently approved by the risk engine | Freqtrade callbacks call our checks before entry | Partial | Callbacks call the separate `risk/` service with a 1-second timeout and fail closed. Disable force-entry. Exits and stop-losses are never blocked, because they reduce risk |
| No strategy or ML model directly executes an order | Strategies emit signals; Freqtrade executes | Partial | Strategy code runs in the same process as the exchange key, so it could call the exchange. Mitigate with code review, no dynamic strategy loading, and the watchdog detecting orders without a matching approval record |
| Never enable withdrawals | Keys trade-only, checked at startup | Meets | Extend the check to transfer permission |
| Protected profits unreachable by trading | Ledger-only vault | Misses | Sub-account plus Owner-executed sweep (A1) |
| Capital-floor breach creates a persistent halt needing Owner restart | Kill switch halts; Owner restarts from dashboard | Partial | Store the halt in the database and in Freqtrade state, so a restart or redeploy cannot clear it. Restart needs Owner plus 2FA |
| Decimal-safe arithmetic | Not specified | Misses | `libs/tradecore` money types; floats banned in risk and ledger code by a lint rule |
| Idempotent orders, no duplicates | Not specified | Partial | Deterministic client order IDs, and a lookup before any retry |
| Reconcile exchange and database | On startup and after outages | Meets | Add a reconciliation every minute and on every fill event |
| Stale prices, partial fills, restarts | 30-second staleness pause; partial fills in FR-19 | Meets | Test each in the chaos suite |
| No unapproved live trading | FR-32 is a Should | Partial | Make FR-32 a Must. Live mode needs an Owner-signed approval record, checked at engine start |
| Role-based permissions, 2FA | FR-01, FR-02 | Meets | Admin (developer) cannot approve live trading or restart after a floor halt |
| Audit sensitive actions | Append-only audit log | Meets | Enforce append-only with database grants and hash-chaining |
| Scan dependencies and containers | pip-audit, Trivy, ZAP | Meets | Add the independent layers in A4 |
| Kill switch acts within 60 seconds | 10-second equity watcher in-stack | Partial | Keep the in-stack watcher, and add the external watchdog (A2) as a second, independent trigger |

## 5. Missing information register

*Superseded on 2 Dec 2026 by the Decision register tab and the blockers list in the Review package tab. Several items below have since been decided. This section is kept as the original proposal.*

Twenty items are open; only four block Sprint 1 (M1, M10, M11, M12), and all four have working defaults. The rest are needed at later gates. Decisions D1 to D9 from the summary are included here with their deadlines.

| ID | Missing item | Who answers | Needed by | Blocks Sprint 1? |
| --- | --- | --- | --- | --- |
| M1 | Exchange choice, confirmed available to Kenyan users, with sub-accounts and a spot testnet (D1) | Owner | Sprint 1 | Yes, default Binance testnet |
| M2 | Trading pairs (D9) | Owner | Sprint 3 | No |
| M3 | Max drawdown, daily loss limit, risk per trade (D3) | Owner, in writing | Sprint 4 | No |
| M4 | Profit split ratio, sweep method, ratchet on or off (D4) | Owner | Sprint 4 | No |
| M5 | Kill-switch exit behaviour (D5) | Owner | Sprint 4 | No |
| M6 | Starting capital and small-live amount (D2) | Owner | Sprint 8 | No |
| M7 | Legal setup and written legal opinion under the VASP Regulations 2026 (D7) | Owner and Kenyan counsel | Before Gate G3 | No |
| M8 | Tax treatment of trading profits in Kenya | Owner and tax adviser | Before Sprint 8 | No |
| M9 | Hosting budget ceiling (D6) | Owner | Sprint 6 | No |
| M10 | GitHub repository: create a private repo and connect it to this project | Owner | Sprint 1 day 1 | Yes |
| M11 | AWS account(s): one for the platform, one for the watchdog, with billing alerts | Owner | Sprint 1 (Terraform skeleton only) | Yes, can start locally |
| M12 | Exchange testnet API keys, created by the Owner and stored by the Owner in a secret store | Owner | Sprint 1 | Yes, public data works meanwhile |
| M13 | Second human reviewer for risk, execution, keys and auth code (A4) | Owner | Sprint 2 | No |
| M14 | External penetration-test provider and budget (D8) | Owner | Sprint 7 | No |
| M15 | Daily-loss reset time zone (UTC or Nairobi time) | Owner | Sprint 4 | No, default UTC |
| M16 | Dashboard domain name and alert recipients (Telegram account, email addresses) | Owner | Sprint 2 and 6 | No |
| M17 | Who operates the bot day to day, and the maintenance retainer terms | Owner | Before Gate G3 | No |
| M18 | Whether Freqtrade force-entry and API-triggered entries pass through `confirm_trade_entry` | Engineering spike | Sprint 1 | No |
| M19 | Exchange-side stop-loss order types on the chosen exchange's spot market, and their behaviour in gaps | Engineering spike | Sprint 1 | No |
| M20 | Paper-vs-backtest tolerance for Gate G3 (for example, net return within 30% and slippage within 2× modelled) | Owner, on my proposal | Sprint 6 | No |

## 6. Implementation dependency graph

The critical path runs from the Sprint 1 foundation through the risk engine and paper trading to small live trading, and nothing reaches real money without the watchdog, the pentest and the legal opinion.

&#91;embedded content: implementation dependency graph · 10 modules, 1 foundation\]

Strategies reach paper trading only through the backtest gates. The ML filter (dashed) is optional and joins only if it beats the unfiltered strategy out of sample. The risk engine depends on the API for Owner approvals and the persistent halt, so the API is built first, in Sprint 2.

## 7. Proposed Sprint 1 task breakdown

*Superseded on 2 Dec 2026 by the Sprint 1 acceptance tab, which holds the measurable criteria and required evidence. This section is kept as the original proposal.*

Sprint 1 (two weeks) builds the foundation and the pure financial core, and places no orders of any kind. It keeps the document's Sprint 1 scope and pulls two things forward: the risk engine's math, because everything depends on it and it needs no exchange, and order-book recording, because calibration data has to accumulate for weeks before paper trading.

| ID | Task | Done when | Depends on |
| --- | --- | --- | --- |
| S1-01 | Create the repository, CLAUDE.md, /docs (approved document, this blueprint, ADR-001 to ADR-006, progress register) | Repo exists with branch protection and CODEOWNERS for critical paths | M10 |
| S1-02 | Tooling: uv and pnpm lock files, ruff, mypy strict, pre-commit with gitleaks | A commit with a fake secret is rejected locally | S1-01 |
| S1-03 | CI pipeline: lint, types, tests, coverage gates, CodeQL, Semgrep, Bandit, pip-audit, Trivy, Checkov | Pipeline green on main; a deliberately vulnerable test branch fails it | S1-02 |
| S1-04 | Docker Compose: Postgres with TimescaleDB, Redis, pinned Freqtrade in dry-run only | `docker compose up` passes health checks; live mode is impossible by config | S1-02 |
| S1-05 | Baseline migrations: candles, order-book snapshots, audit\_log, risk\_events, capital\_ledger, halt\_state | Migrations apply and roll back; the app role cannot UPDATE or DELETE audit\_log | S1-04 |
| S1-06 | `tradecore` money: Decimal types, exchange precision and minimum-notional rounding, stop-distance position sizing | Property-based tests pass; 95%+ coverage; floats rejected by lint in this package | S1-02 |
| S1-07 | `tradecore` metrics library (A5) | Known-answer tests for each metric match a reference calculation | S1-06 |
| S1-08 | Public candle downloader: 3 years of 1m, 5m, 1h and 1d for BTC/USDT and ETH/USDT | Data stored; gaps reported; a rerun adds nothing | S1-05 |
| S1-09 | Public L2 order-book and trade recorder for the same pairs | Runs 24 hours unattended with reconnects logged | S1-05 |
| S1-10 | Key permission checker against the testnet: refuses keys with withdrawal or transfer rights | Tests with mocked responses cover every permission combination | S1-06, M12 |
| S1-11 | Spikes M18 and M19: Freqtrade entry paths and exchange stop-order behaviour | Two ADRs with evidence, not opinion | S1-04 |
| S1-12 | Terraform skeleton for both AWS accounts (planned, not applied) | `terraform validate` and Checkov pass | S1-03 |

**Not in Sprint 1:** strategies, order placement on any venue, the risk service API, the dashboard and any production credential.

**Sprint 1 exit evidence:** a green CI run including all security scans, row counts for stored candles, 24 hours of recorder logs, coverage reports, the two spike ADRs, and a progress-register entry for each task in the directive's report format.

**Next step.** Review the summary decisions and this plan, then approve, change or reject. Once approved and the repository is connected, I will start S1-01. No implementation begins before your approval.
