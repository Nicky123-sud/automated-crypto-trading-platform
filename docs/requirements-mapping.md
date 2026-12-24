# Requirements mapping

Mirror of the Requirements mapping tab in the planning blueprint (https://claude.ai/artifact/TTQWXFfixsuyBnsVKPe7zo). Last synced 2 Dec 2026.

All 44 requirements from the SDLC document (1 Nov 2026) are mapped below, plus seven new ones. The requirement text and priority are as approved in that document. Any change I propose is marked **Provisional** and only takes effect when you approve it. Where an Approved decision overrides the document (the risk limits), the Approved value is shown.

### Functional requirements

| ID | Requirement (SDLC document) | Doc priority | Proposed change and status | Module | Sprint | Completion evidence |
| --- | --- | --- | --- | --- | --- | --- |
| FR-01 | Admin login with email, password and TOTP 2FA | Must | Provisional: add hardware-key step-up for Owner actions | api/, web/ | 2 | Auth tests, including lockout and rate limit; Playwright login with 2FA |
| FR-02 | Role-based access: Owner and Admin | Must | Provisional: platform owner, platform admin, account owner and viewer, scoped per account (A27, ADR-012) | api/ | 2 | Permission matrix tests: every endpoint × role × own or other account |
| FR-03 | One exchange account through a trade-only key, encrypted at rest | Must | Provisional: key belongs to the trading sub-account (ADR-002) | engine/, infra/ | 1 (checker), 4 | Key stored only in Secrets Manager; IAM test that the Admin role is denied reading it |
| FR-04 | Check key permissions on connect; refuse withdrawal-enabled keys | Must | Provisional: also refuse transfer and margin permissions | libs/tradecore | 1 | S1-10 tests for every permission combination |
| FR-05 | Live prices by WebSocket; store 1m, 5m, 1h, 1d candles | Must | Provisional: add L2 order-book recording (ADR-005) | engine/, db/ | 1 | S1-08 and S1-09 row counts and logs |
| FR-06 | Download 3+ years of candles | Must | None | engine/ downloader | 1 | S1-08 gap report |
| FR-07 | Price tiles, candlestick charts, portfolio value, open trades | Must | None | web/ | 2 | Playwright screens with testnet data |
| FR-08 | Performance view: equity, P&L, win rate, drawdown | Must | Provisional: full metric set; win rate never shown alone (A5 of the blueprint) | web/, libs/tradecore | 1 (library), 6 (view) | S1-07 known-answer tests; dashboard check |
| FR-09 | Capital view: start capital, trading balance, ring-fenced profits, kill-switch level | Must | Provisional: vault shown from the exchange balance, not only the ledger | web/, risk/ | 4 | Reconciliation test: ledger matches the exchange |
| FR-10 | Built-in Grid, capped DCA, trend strategies | Must | Provisional: Grid replaced by range mean-reversion (ADR-006). Capped DCA dropped from v1 (Approved, A64, ADR-015) | engine/strategies | 3 | Each strategy passes Gate G1 under ADR-005 costs |
| FR-11 | Configure strategy pairs, parameters and allocation from the UI | Must | Provisional: live effect only after Owner approval with a 24-hour delay for risk increases | api/, web/ | 3 | Tests that an unapproved change has no live effect |
| FR-12 | Regime detector enabling or pausing strategies | Should | Provisional: raise to Must; it feeds the trade-permission gate (ADR-008) | risk/, ml/ | 5 | Backtest report by regime |
| FR-13 | ML scores each signal; trade only above threshold | Must | Provisional: conditional; ships only if it beats the unfiltered strategy out of sample | ml/ | 5 | Walk-forward comparison report |
| FR-14 | Weekly retraining with walk-forward; promote only if better | Must | Provisional: conditional on FR-13 shipping | ml/ | 5 | Promotion test with a deliberately worse model |
| FR-15 | Model registry with versions, metrics, rollback | Should | None | ml/, db/ | 5 | Rollback drill |
| FR-16 | Backtest any strategy with fees and slippage; report metrics | Must | Provisional: realism layer and cost-doubling stress (ADR-005) | backtest/ | 3 | Same strategy reported under normal and doubled costs |
| FR-17 | Walk-forward and out-of-sample reports | Must | Provisional: add deflated Sharpe ratio | backtest/ | 3 | At least 5 walk-forward windows per strategy |
| FR-18 | Paper trading with live prices and simulated fills | Must | Provisional: same fill model as the backtest, for calibration | engine/ | 6 | 4+ weeks of paper results against the backtest |
| FR-19 | Place, track, amend, cancel orders; partial fills; reconcile | Must | Provisional: deterministic client order IDs; reconcile every minute and on fills | engine/, risk/ | 4 | Testnet integration: partial fill, duplicate request, restart mid-order |
| FR-20 | Exchange-side stop-loss on every entry where supported | Must | None; spike M19 confirms order types | engine/ | 1 (spike), 4 | Testnet: every entry has a resting stop |
| FR-21 | Risk per trade at most 1% (configurable) | Must | **Approved override (A3): 0.5%** | risk/, libs/tradecore | 1 (math), 4 | Property tests at 0.5%, read from config |
| FR-22 | Daily loss limit (e.g. 3%) | Must | **Approved override (A5): 2%**; reset 00:00 UTC is Provisional | risk/ | 4 | Boundary tests at 1.99%, 2.00%, 2.01% |
| FR-23 | Capital-floor kill switch | Must | **Approved (A4): floor at 10% drawdown**; staged exit is Provisional (ADR-007) | risk/ | 4 | Kill-switch drill criteria met on testnet |
| FR-24 | Exposure caps; spot only, no leverage | Must | None | risk/ | 4 | Tests at every cap boundary |
| FR-25 | Pause on gaps, exchange errors, stale data | Must | Provisional: extended into the full trade-permission gate (ADR-008) | risk/ | 4 | Fault-injection tests per condition |
| FR-26 | Scheduled profit split to vault and trading base | Must | **Split ratio Open (O1)**; sweep is manual (ADR-002) | risk/ | 4 | Split instruction computed only from realised, free USDT |
| FR-27 | Vault never allocated; owner withdraws manually | Must | Provisional: vault lives outside the trading sub-account | risk/, process | 4 | Bot key shown unable to see or move vault funds |
| FR-28 | Telegram and email alerts | Must | Provisional: the watchdog alerts on its own path | api/, watchdog/ | 6 | Alert delivery under 60 s in drills |
| FR-29 | Emergency stop (web and Telegram) | Must | Provisional: halt persists across restarts | api/, engine/ | 6 | Restart test: halt still in force |
| FR-30 | Monthly PDF/CSV report | Should | None | api/ | 7 | Report matches the ledger to the cent |
| FR-31 | Append-only audit log | Must | Provisional: enforced by database grants and hash-chaining | db/, api/ | 1 (grants), 2 | Test: the app role cannot UPDATE or DELETE |
| FR-32 | Owner approval for config changes to go live | Should | Provisional: raise to Must | api/ | 3 | Test: engine refuses to start live without a signed approval record |
| FR-33 | TradingView webhooks | Could | None; not in v1 | none | later | Not applicable |
| FR-34 | Second exchange | Could | None; not in v1 | none | later | Not applicable |

### Non-functional requirements

| ID | Requirement (SDLC document) | Proposed change and status | Module | Sprint | Completion evidence |
| --- | --- | --- | --- | --- | --- |
| NFR-01 | 99.5% monthly uptime; auto-restart; reconcile after restart | None | infra/, engine/ | 6 | Uptime from monitoring over the paper period; restart drill |
| NFR-02 | Signal to order under 2 s | None | engine/, risk/ | 4 | Latency percentiles on testnet, including the risk call |
| NFR-03 | Secrets Manager, TLS, 2FA, least-privilege IAM, no withdrawals | Provisional: hardware keys on GitHub, AWS root, exchange and the Owner role | infra/, api/ | 1, 2 | Checkov clean; IAM policy tests |
| NFR-04 | Key locked to the server's static IP | None | infra/ | 6 | Testnet call from another IP is rejected |
| NFR-05 | NTP; rate limits; retries with backoff | None | engine/ | 4 | Rate-limit and retry tests with a mocked exchange |
| NFR-06 | Every trade traceable to signal, model version and config | None | db/, risk/ | 4 | Trace query from an order back to its signal and approval |
| NFR-07 | Daily encrypted backups to S3, kept 90 days | Provisional: add a quarterly restore test | infra/ | 6 | Restore drill log |
| NFR-08 | Usable on a phone; key numbers visible without scrolling | None | web/ | 2 | Playwright at phone width |
| NFR-09 | AWS under $60 a month | Provisional: raise to $80 for the watchdog account (O11) | infra/ | 6 | Monthly AWS bill |
| NFR-10 | Dockerised; infrastructure as code; 80%+ risk-module coverage | Provisional: 95% target on financial calculations | all | 1 | Coverage report in CI |

### New requirements (all Provisional)

| ID | Requirement | Source | Module | Sprint | Completion evidence |
| --- | --- | --- | --- | --- | --- |
| NEW-1 | Independent watchdog on separate infrastructure | Your addition 2; ADR-004 | watchdog/, infra/ | 6 | Watchdog drills passed (A7) |
| NEW-2 | Execution realism and calibration | Your addition 3; ADR-005 | backtest/ | 3, 7 | Calibration report: modelled against actual paper fills |
| NEW-3 | Full performance metrics | Your addition 5 | libs/tradecore | 1 | S1-07 tests |
| NEW-4 | Trade-permission gate, cash by default | Your "know when not to trade"; ADR-008 | risk/ | 4 | Gate refusal tests per condition |
| NEW-5 | Independent security verification | Your addition 4; A7 | CI, process | 1 onward | Scanner results; external reviewer sign-off; penetration test report |
| NEW-6 | Decimal arithmetic and idempotent orders | Directive section 5 | libs/tradecore, engine/ | 1, 4 | Lint rule banning floats; duplicate-order tests |
| NEW-7 | Persistent halt needing Owner restart | Directive section 5; ADR-007 | risk/, api/ | 4 | Restart and redeploy tests: halt survives |
| NEW-8 | Multi-user, non-custodial, invite-only; per-account isolation, keys, risk limits and halts | Owner, 3 Dec 2026 (A27); ADR-012 | db/, api/, web/, risk/, engine/ | 2 onward | Row-level security and cross-account tests on every per-account table and endpoint |
