# Project alignment report (5 Dec 2026)

Requested by the owner's "Master project alignment, scope control and development continuity directive" (5 Dec 2026, 12:14 UTC).
Audited against `main` at `c641966` (verified: the audit branch was 0 commits behind `origin/main`). This report describes what exists in the repository, not what is planned. It changes no decision. Every finding that needs the owner is listed in section 11 and in the decision register queue (O23, O24).

Labels: **VERIFIED** (seen in code and in test or CI output during this audit), **INFERRED** (follows from code or earlier evidence, not re-run today), **NOT VERIFIED**, **OWNER DECISION REQUIRED**.

## Evidence gathered for this audit

| Check | Result | Label |
|---|---|---|
| `uv run pytest -q` (no database) | 1,282 passed, 3 skipped (database modules skip without `DATABASE_URL`), 3.2 s | VERIFIED |
| Test count by area | `libs/tradecore` 1,126; `api` 88; `engine` 55; `db` 13 test functions (102 cases when a database is present) | VERIFIED |
| `tradecore` coverage | 99% total; `money.py` and `sizing.py` 100% line and branch | VERIFIED |
| `ruff check .` / `mypy` | All checks passed / no issues in 59 source files | VERIFIED |
| CI on `c641966` and `84010b4` | 8 of 8 check runs `success`: governance-checks, quality, security, database, stack, terraform, CodeQL (python, actions) | VERIFIED (GitHub check-runs API) |
| Database tests against TimescaleDB | Not run in this audit: no Docker daemon in the audit environment. Evidence is the CI `database` job and the S2-02 local run (102 passed) | INFERRED |
| Open pull requests | None. Branches on GitHub: `main`, two evidence branches, `docs/27-knowledge-base`. No `feat/37-login` branch yet | VERIFIED |

## Section 1: Current state

The project is at the **foundation stage**. What exists is the safety and data groundwork that a trading bot needs, plus the start of the multi-user API. **No part of the trading lifecycle (signal, decision, risk approval, order, position, exit) exists in code yet.** The Freqtrade container runs a placeholder strategy (`engine/user_data/strategies/no_signal_strategy.py`) that never emits a signal, behind a guard that refuses to start unless the configuration is dry-run, spot-only and credential-free.

Size of the code base: about 3,600 lines of Python in production modules and tests outside `libs/tradecore/tests`; no frontend code (`web/` does not exist yet; only the pnpm workspace and lock file).

Phase position: Phase 1 is in closeout (blocked on owner actions CO-1, CO-3, CO-7); Phase 2 is approved and 2 of its 14 tickets are done; S2-03 (password and TOTP login, #37) is the single READY ticket and has not been started on GitHub.

## Section 2: Product alignment

**Direction: aligned. Pace toward the central objective: behind, and the next weeks are planned on supporting capabilities.**

- The approved plan covers every component in the directive (A to J); the mapping is in section 4 and in [COMPLETE_DEVELOPMENT_ROADMAP.md](../roadmap/COMPLETE_DEVELOPMENT_ROADMAP.md). The architecture (Freqtrade as executor, strategies that only emit signals, an independent risk service with veto authority, a persistent halt, an independent watchdog) is the right shape for an autonomous bot whose risk engine cannot be bypassed.
- What has been built so far is groundwork the bot genuinely needs (Decimal money, sizing, risk ceilings, market data, schema, CI, security scanning). None of it is decoration, a price tracker or fabricated data.
- The concern is **sequence**. The 12 remaining Phase 2 tickets are login, RBAC, hardware-key step-up, audit chain, invitations, per-user keys, dashboard and DAST. Strategy research (Phase 3) is gated on "Phase 2 complete". So the single biggest unknown for the product, whether any strategy has an edge after costs on BTC/USDT and ETH/USDT, will not be tested for at least another sprint, and possibly several. See section 6 and decision O24.
- Two points where the directive differs from the approved record, reported rather than resolved (section 6): BNB/USDT, and the single-owner framing versus multi-user (A27).

## Section 3: Completed functionality (verified)

Classification 1 = implemented and verified.

| Component | What exists | Evidence | Class |
|---|---|---|---|
| Money and quantities | `tradecore.money`: Decimal-only conversion, tick and step rounding, exchange minimums; `nofloat` pre-commit check bans floats | 100% coverage; property tests | 1 |
| Position sizing | `tradecore.sizing.size_long_position`: equity x 0.5% / (stop distance + fees), floor to step, never more than equity can buy | 100% line and branch coverage | 1 |
| Risk ceilings | `config/risk.toml` 0.5% / 10% / 2%; `tradecore.config` refuses values above the approved ceilings at load time | `test_config.py` | 1 |
| Performance metrics | `tradecore.metrics`: net P&L, fees, win rate, profit factor, Sharpe, Sortino, max drawdown and duration, Calmar; undefined values return `None` | `test_metrics.py` | 1 |
| Exchange key permission check | `tradecore.keycheck` + `engine/keycheck`: fails closed on withdrawal, transfer, margin or futures permission | Unit tests; the live testnet run (CO-3) is still owed | 2 for the testnet part |
| Freqtrade safety guard | `engine/guard/validate_config.py`: refuses non-dry-run, credentials, force-entry, position adjustment, margin, non-spot, pairs outside BTC/USDT and ETH/USDT | `test_guard.py`; CI `stack` job | 1 |
| Historical market data | `engine/downloader`: Binance public archive candles, SHA-256 checksum verification, gap report, idempotent store | Unit tests for parsing; CLI and store tests are TD-01 | 1 (parser), 2 (CLI) |
| Real-time market data recorder | `engine/recorder`: L2 order book and trades over public WebSocket, resync, reconnect | Unit tests; 24 h 13 min run, 34,800 snapshots, 7.0 M trades (progress register, 4 Dec) | 1 |
| Database schema | Migrations 0001 (candles, order book, trades, audit, risk events, capital ledger, halt state) and 0002 (accounts, users, sessions, forced row-level security, `api_app` least-privilege role, persistent halt per account plus platform) | CI `database` job; 102 local DB tests at S2-02 | 1 |
| API skeleton | `api/` FastAPI: typed settings, JSON logging with redaction, one error model, `/health` and `/ready` | 88 tests, 100% coverage; CI `stack` | 1 |
| CI and security pipeline | Governance check, ruff, mypy, pytest with coverage gates, gitleaks, Bandit, Semgrep, pip-audit, CodeQL, Checkov, compose stack test | 8 checks green on `main` | 1 |
| Infrastructure as code | `infra/terraform` skeleton, validate only, never applied | CI `terraform` job | 1 (validate only) |
| Governance | Decision register, ADR-001 to ADR-012, execution protocol, backlog, traceability matrix, protected `main` | `governance_check.py`: 0 problems | 1 |

## Section 4: Incomplete functionality

| Component (directive letter) | State | Planned in | Class |
|---|---|---|---|
| A. Missing-data detection | Gap report for archive candles exists; no live-feed staleness detection feeding a halt | S2-07, S4-06 (permission gate), S6-04 | 3 |
| A. Rate-limit handling | Recorder backs off on reconnect; no order-path rate-limit handling | S4-10 | 3 |
| E. Risk engine | Sizing math and ceilings only. No service, no daily-loss tracking, no drawdown floor state, no veto path | S4-02 to S4-09 | 3 |
| E. Emergency shutdown | Persistent halt table and its guard exist in the schema; nothing reads or sets it yet | S4-07, S4-08, S6-05 | 3 |
| G. Portfolio accounting | `capital_ledger` table exists; no ledger logic | S4-13 | 3 |
| I. Dashboard | API health only; no `web/` | S2-07 to S2-11 | 3 |
| Multi-user auth | Schema and roles done (S2-02); login not started | S2-03 to S2-05, S2-13, S2-14 | 3 |
| Testnet evidence | Key checker testnet run (CO-3) and M19 stop-order probe (O18) not done | CO-3, CO-8 | 2 |

## Section 5: Missing functionality

Class 4 = planned (has a GitHub issue) but not implemented. Class 5 = missing from the plan.

| Requirement | Class | Where |
|---|---|---|
| Strategy framework, signal generation and validation (C) | 4 | S3-01 |
| Realistic backtester with fees, spread and pessimistic fills (C) | 4 | S3-02, S3-03 |
| Backtest runner with baselines; walk-forward validation, deflated Sharpe, Monte Carlo (C) | 4 | S3-04, S3-05 |
| Candidate strategies: EMA/RSI trend, range mean-reversion, capped DCA (C) | 4 | S3-06, S3-08, S3-07 |
| Autonomous BUY / SELL / HOLD decision (D) | 4, spread over several tickets | Strategy signal (S3) + permission gate "cash is default" (S4-06) + risk approval (S4-02..S4-05) + regime detector (S5-09) |
| Order placement, deterministic IDs, partial fills, duplicate prevention (F) | 4 | S4-10 |
| Exchange-side stop on every entry; take-profit (F, G) | 4 | S4-11; take-profit inside the strategy exit |
| Reconciliation on start, every minute and on fill (F, J) | 4 | S4-12 |
| Fee and slippage monitoring live (F) | 4 | S3-03 model; S7-01 calibration |
| Realised and unrealised P&L, trade history (G) | 4 | S4-13, S2-08 |
| Machine learning: features, labels, walk-forward, registry, veto-only filter, drift (H) | 4 | S5-01 to S5-09 |
| Cloud deployment, alerts, watchdog, backups, emergency stop (J) | 4 | S6-01 to S6-10 |
| Chaos and failure tests (directive section 10 list) | 4 | S4-14 adversarial suite; S7-02 chaos suite |
| **A third, structurally different strategy candidate** (breakout or momentum) | 5 | Only two candidates plus a DCA decision are planned. The directive asks to "research multiple strategies and compare them objectively". Proposed follow-up ticket for Phase 3 |
| **Live strategy performance degradation rule** (automatic disable of a strategy whose live results leave the backtest envelope) | 5 | S5-08 covers ML drift only; S7-01 is a one-off calibration report. Proposed follow-up ticket for Phase 4 (feeds the permission gate S4-06) |
| **One named "decision engine" contract** | 5 (documentation) | The decision is distributed across strategy, permission gate and risk service. That is correct architecturally, but no document states the end-to-end BUY/SELL/HOLD contract in one place. Proposed: a section in SYSTEM_ARCHITECTURE.md when S4-06 is refined |

## Section 6: Scope deviation

No feature was found that is outside the product (class 7). Nothing builds a price tracker, a manual trading terminal or fabricated data; the dashboard is planned read-only and labelled (live / testnet / simulated / unavailable).

Points that need the owner's attention:

1. **BNB/USDT (OWNER DECISION REQUIRED, O23).** The directive lists BNB/USDT. The approved scope (CLAUDE.md "Approved constraints", decision register) is BTC/USDT and ETH/USDT only, and the Freqtrade guard enforces that set in code. Nothing was changed. Adding a pair is a scope change: it needs the owner's written approval and an ADR, then a change to the guard, the recorder and downloader symbol lists, exposure caps (S4-04) and the G1/G2 evidence (each pair needs its own backtest). Recommendation: keep two pairs through Phase 3, then add BNB/USDT only if it passes G1/G2 on its own.
2. **Single owner versus multi-user (report only).** The directive is written for one owner operating one bot. The approved model since 3 Dec is multi-user, invite-only and non-custodial (A27, ADR-012). The two are compatible (the owner is one account), but multi-user adds about five Phase 2 tickets (invitations, per-user keys, tenant isolation, step-up for several users) and the legal gate O22. No change made; A27 stands unless the owner says otherwise.
3. **Sequencing risk (OWNER DECISION REQUIRED, O24).** Twelve Phase 2 tickets (auth, RBAC, WebAuthn, invitations, per-user keys, dashboard, DAST) sit in front of any strategy research, because Phase 3 depends on "Phase 2 complete". They are necessary before real capital, but they do not move the bot toward deciding or trading. The research tickets S3-01 to S3-06 and S3-08 only need Phase 1 data and `tradecore`; they do not need the API. Running them alongside Phase 2 would test the product's biggest assumption weeks earlier. Prerequisites: Phase 3 approval and O16 (licence; strategy code in a public repository) and O15. Tuned parameters and results stay out of the public repository either way (S3-10).
4. **Dashboard before trading engine (watch item).** S2-09 to S2-11 build the web foundation before any trading data exists. That is acceptable as long as the screens show only real states (halt, health, live prices) and the visual work stays minimal. Recommend keeping S2-10 to the minimum and moving richer views to when there is engine data (S3-11, S4-06, S6-05), which the plan already does.

## Section 7: Architecture assessment

The architecture can support the complete product. Verified strengths:

- Strategies cannot call the exchange: Freqtrade owns execution, and ADR-009 identified the two entry paths that skip the risk callback (`position_adjustment_enable`, force entry); the guard refuses both today.
- Risk is designed as a separate service with a fail-closed callback (ADR-003, S4-09), so a signal can never authorise itself.
- The halt is persistent in the database with an owner-only clear (schema already enforces it).
- Per-account isolation is enforced by Postgres forced row-level security, not by application code alone.

Risks in the architecture:

- **Freqtrade dependency (ADR-001).** The bot's autonomy loop, stop handling and order state come from Freqtrade. Good for speed; GPL-3.0 (O16) and its fill model (ADR-005) need care. Multi-user means one Freqtrade instance per account or a custom executor: this is not yet designed. **Gap: ADR-012 does not say how many Freqtrade processes serve many accounts.** It must be settled before S4-09 and S6-02. Proposed: an ADR when Phase 4 is refined.
- Exchange as source of truth and reconciliation (S4-01, ADR-011) are planned but not yet written; they are on the critical path.
- No message bus is needed yet; Redis exists for price relay. Fine for two pairs.

## Section 8: Technical risks

| Risk | Area | Severity | Mitigation in plan |
|---|---|---|---|
| No strategy may show an edge after costs | Trading | Highest | G1/G2 gates; "cash is default" (ADR-008). Earlier research (O24) reduces the time spent before finding out |
| Multi-instance execution for many accounts undesigned | Architecture | High | New ADR before S4-09 (section 7) |
| Binance answers HTTP 451 to GitHub runners and this cloud session | Operations | Medium | Testnet steps on the owner's machine; public data via `*.binance.vision` |
| Testnet stop-order behaviour unproven (M19, O18) | Execution | Medium | Probe needs the owner's explicit authorisation |
| Public repository exposes strategy code | Security, IP | Medium | O15, O16, S3-10 private storage |
| Third-party users before legal opinion | Legal | High | O22: other users stay on testnet and paper |
| External review and pen test not yet named | Security | Medium | O7 due at Phase 2 exit |
| `httpx` TestClient deprecation | Tech debt | Low | Noted at S2-01 |
| Downloader CLI and store lack unit tests | Tech debt | Low | TD-01 |
| Free-text secret redaction gap in logs | Security | Medium | TD-02 before S2-14 |
| Single part-time owner as the only approver | Delivery | Medium | One READY ticket at a time; estimates are ~16 sprints |

## Section 9: Prioritised roadmap

The phase structure stays as approved (Phase 0 to 9, gates G1 to G3). The only change proposed is when Phase 3 research may start (O24).

| Order | Work | Depends on | Status |
|---|---|---|---|
| 1 | S2-03 login (#37) | S2-02 done | READY |
| 2 | S2-04 RBAC, S2-06 audit chain, S2-05 step-up | S2-03 | Approved, not started |
| 3 | S2-07 price relay, S2-08 read endpoints (halt state, market) | S2-04 | Approved |
| 4 | TD-02, S2-13 invitations, S2-14 per-user keys | S2-05 | Approved |
| 5 | S2-09 to S2-11 minimal dashboard and web CI | S2-08 | Approved |
| 6 | S2-12 threat model and phase review; Phase 2 report | All above | Approved |
| 3a (if O24 = parallel) | S3-01 strategy base, S3-02/S3-03 realism and costs, S3-04 runner, S3-05 walk-forward, S3-06 and S3-08 candidates, third candidate | Phase 1, O15, O16, Phase 3 approval | Not authorised |
| 7 | Phase 4: source of truth ADR, risk service, permission gate, halt, orders, stops, reconciliation, ledger, adversarial suite, kill-switch drill (testnet) | Phases 2 and 3 | Not authorised |
| 8 | Phase 5 ML (veto-only filter, regime) only if it beats the unfiltered strategy out of sample | Phase 3, S4-09 | Not authorised |
| 9 | Phase 6 cloud dry-run, watchdog, alerts, paper trading | Phase 4; cloud budget P12 | Not authorised |
| 10 | Phase 7 validation, external review, pen test, G3 | Phase 6 + 4 weeks paper | Not authorised |
| 11 | Phases 8 and 9 small live and operation | Separate owner decisions | Not authorised |

## Section 10: Final product acceptance checklist

Each line must be shown with evidence (test, drill record or report) before the product is complete. None are met today except where marked.

**Market data**
- [x] Historical candles downloaded with checksum verification and a gap report (S1-08)
- [x] Real-time order book and trades recorded for 24 h with reconnect handling (S1-09)
- [ ] Live candle feed staleness detected and turned into "no new entries" within a set time
- [ ] Order path respects exchange rate limits with backoff, tested against 429 and 418 responses

**Analysis, strategy and decision**
- [ ] At least three structurally different strategies backtested with fees, spread and pessimistic fills
- [ ] G1: profit factor > 1.2 after costs, profitable with doubled costs, max drawdown < 10%, 100+ trades, 3+ years
- [ ] G2: 5+ walk-forward windows, stable parameters, deflated Sharpe, Monte Carlo drawdown inside the limit
- [ ] The bot decides BUY / SELL / HOLD every candle without human input; HOLD (cash) is the default when any condition is unmet, and the reason is recorded
- [ ] Regime detection blocks entries in conditions the strategy was not validated for

**Risk (independent)**
- [x] Sizing uses Decimal and never exceeds 0.5% risk or available equity (unit level)
- [x] Ceilings above 0.5% / 10% / 2% are refused at load time
- [ ] Every entry is approved by the risk service; a timeout or error rejects the entry; exits stay possible
- [ ] Daily loss of 2% pauses entries until reset; 10% drawdown halts persistently until the owner clears it
- [ ] No strategy or ML path can place an order without approval (adversarial suite)

**Execution and positions**
- [ ] Deterministic client order IDs; a retry looks up before re-sending; duplicate attempts produce one order
- [ ] Partial fills, rejections, timeouts and insufficient balance handled and tested on testnet
- [ ] An exchange-side stop exists for every open position
- [ ] Reconciliation on start, every minute and on every fill; restart with open positions recovers without a duplicate or lost order
- [ ] Realised and unrealised P&L, fees and slippage recorded per trade, per account, never mixed

**Machine learning (conditional)**
- [ ] Ships only if it beats the unfiltered strategy out of sample; veto only; drift feeds the permission gate

**Reliability and operations**
- [ ] Runs 24/7 in dry-run in the cloud for 4+ weeks with zero unhandled errors
- [ ] Watchdog on separate infrastructure halts the bot; drills recorded
- [ ] Alerts reach the owner; emergency stop works from web and Telegram and persists across restarts
- [ ] Encrypted backups with a tested restore
- [ ] Chaos suite: exchange down, network loss, delayed and invalid data, database interruption

**Security and control**
- [x] Keys with withdrawal, transfer or margin permission refused (unit level; testnet run owed)
- [x] Forced row-level security per account with cross-account tests
- [ ] Owner login with TOTP and hardware-key step-up for risk-increasing actions
- [ ] External code review and pen test passed
- [ ] Dashboard shows real states only, each labelled live, testnet, simulated or unavailable

**Live authorisation**
- [ ] G3 signed by the owner; legal opinion; live-start record; live remains off until then

## Section 11: Immediate next action

**S2-03 password and TOTP login (#37)** is the single READY ticket and the correct continuation point under the execution protocol. It is not started on GitHub. Its definition of done needs the owner to run the bootstrap and one local login on their machine before merge.

Owner decisions raised by this audit (added to the decision register queue):

- **O23**: BNB/USDT. Add now, add after G1/G2 on its own evidence, or not in v1. **Decided 5 Dec 2026, 12:20 UTC: add now (A30, ADR-013).**
- **O24**: whether Phase 3 research tickets (S3-01..S3-06, S3-08) may run in parallel with the rest of Phase 2. **Decided 5 Dec 2026, 12:19 UTC: yes (recorded as A29).** O15 and O16 were decided at 13:48 UTC (A31 pseudonymise; A32 framework public, strategies private), and S3-01 is READY in the research track.

Proposed follow-up tickets (not created; created only when their phase is refined): a third strategy candidate (Phase 3), a live strategy-degradation rule (Phase 4), an ADR on executing for many accounts (Phase 4), and an end-to-end decision contract section in SYSTEM_ARCHITECTURE.md.
