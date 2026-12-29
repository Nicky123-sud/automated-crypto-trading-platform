# Traceability matrix

Requirement → architecture component → ticket → code path → test → evidence → gate.

- Requirement IDs and text come from [requirements-mapping.md](../requirements-mapping.md), which carries the SDLC document's FR and NFR IDs and the approved overrides.
- Ticket links come from each specification's "Requirements" row. Code and tests are listed only where they exist on `main` (VERIFIED, 3 Dec 2026). For anything later, "Planned" means that no code exists yet.
- Each ticket that delivers a requirement updates its row in the same PR (EXECUTION_PROTOCOL.md, section 8).

Generated from the specifications on 3 Dec 2026, then checked by hand.

**Coverage check.** Every Must requirement maps to at least one ticket, except where a row says otherwise. FR-33 and FR-34 are Could, and out of v1 by the SDLC document.

| Req | Requirement | Priority | Component | Tickets | Code on `main` | Tests | Evidence | Gate |
|---|---|---|---|---|---|---|---|---|
| FR-01 | Admin login with email, password and TOTP 2FA | Must | api/, web/ | S2-02, S2-03, S2-05, TD-10, TD-03 | Schema: `0002_accounts_auth.py` (S2-02); `0003_auth_hardening.py`, `api/src/tradeapi/auth/`, `api/src/tradeapi/bootstrap_owner.py` (password, TOTP, lockout, rate limit, sessions, CSRF; S2-03) | `db/tests/test_isolation.py` (S2-02; 0003 hash and grant tests); `api/tests/auth/` (S2-03, against TimescaleDB and Redis in CI); current session `GET /api/v1/auth/session`: `api/tests/auth/test_current_session.py`, `api/tests/test_current_session_unit.py`, `web/src/features/shell/session.test.ts` (TD-10); client address and per-email limit: `api/tests/test_client_ip.py`, `api/tests/auth/test_client_rate_limits.py`, `web/src/server/forwarded-for.test.ts` (TD-03) | CI `stack` step: bootstrap and login through the API (S2-03). Owner's local login: pending. Playwright login with 2FA (later) | Phase exit |
| FR-02 | Role-based access: Owner and Admin | Must | api/ | S2-02, S2-04 | Schema and database roles: `users.platform_role`, `account_memberships`, `api_app`/`api_login` (S2-02). API RBAC planned (S2-04) | `test_api_app_is_denied` and the grant tests (S2-02) | Permission matrix tests: every endpoint × role | Phase exit |
| FR-03 | One exchange account through a trade-only key, encrypted at rest | Must | engine/, infra/ | S1-10, S8-02 | `libs/tradecore/src/tradecore/keycheck.py`, `engine/keycheck/` | `test_keycheck.py`, `test_keycheck_cli.py` | PR #22 (mocked); testnet run CO-3 | Phase exit |
| FR-04 | Check key permissions on connect; refuse withdrawal-enabled keys | Must | libs/tradecore | S1-10, S8-02 | `libs/tradecore/src/tradecore/keycheck.py` | `libs/tradecore/tests/test_keycheck.py` (1,024 combinations) | PR #22; testnet run CO-3 | Phase exit |
| FR-05 | Live prices by WebSocket; store 1m, 5m, 1h, 1d candles | Must | engine/, db/ | S1-08, S1-09, S2-07 | `engine/downloader/`, `engine/recorder/` (PR #26) | `test_binance_vision.py`; `test_recorder.py` (PR #26) | Run 47004143076; recorder run 47004145959 (CO-5) | Phase exit |
| FR-06 | Download 3+ years of candles | Must | engine/ downloader | S1-08, TD-01 | `engine/downloader/` | `test_binance_vision.py`, `db/tests/test_candle_store.py` (CI) | 3,737,396 rows, run 47004143076 | Phase exit |
| FR-07 | Price tiles, candlestick charts, portfolio value, open trades | Must | web/ | S2-08, S2-09, S2-10 | Planned | Planned | Playwright screens with testnet data | Phase exit |
| FR-08 | Performance view: equity, P&L, win rate, drawdown | Must | web/, libs/tradecore | S2-08, S2-10 | Planned | Planned | S1-07 known-answer tests; dashboard check | Phase exit |
| FR-09 | Capital view: start capital, trading balance, ring-fenced profits, kill-switch level | Must | web/, risk/ | S2-08, S4-01, S4-12 | Planned | Planned | Reconciliation test: ledger matches the exchange | Phase exit |
| FR-10 | Built-in Grid, capped DCA, trend strategies | Must | engine/strategies | S3-01, S3-06, S3-08 (S3-07 DROPPED, A64) | Strategy base: `engine/strategy/` (S3-01); strategies planned (S3-06, S3-08) | `engine/tests/test_strategy_*.py`; `engine/strategy/container_tests/` in the CI `stack` job (S3-01) | Each strategy passes Gate G1 under ADR-005 costs | G1 |
| FR-11 | Configure strategy pairs, parameters and allocation from the UI | Must | api/, web/ | S3-09 | Planned | Planned | Tests that an unapproved change has no live effect | Phase exit |
| FR-12 | Regime detector enabling or pausing strategies | Should | risk/, ml/ | S5-09 | Planned | Planned | Backtest report by regime | Phase exit |
| FR-13 | ML scores each signal; trade only above threshold | Must | ml/ | S5-01, S5-02, S5-03, S5-04, S5-07 | Features and labels (S5-02, S5-03) built; the rest planned | `ml/tests` for S5-02 and S5-03 | Walk-forward comparison report | Phase 5 exit |
| FR-14 | Weekly retraining with walk-forward; promote only if better | Must | ml/ | S5-04, S5-06, S9-02 | Planned | Planned | Promotion test with a deliberately worse model | Phase exit |
| FR-15 | Model registry with versions, metrics, rollback | Should | ml/, db/ | S5-05 | Planned | Planned | Rollback drill | Phase exit |
| FR-16 | Backtest any strategy with fees and slippage; report metrics | Must | backtest/ | S3-02, S3-03, S3-04, S3-11 | Planned | Planned | Same strategy reported under normal and doubled costs | G1 |
| FR-17 | Walk-forward and out-of-sample reports | Must | backtest/ | S3-05, S3-11 | Planned | Planned | At least 5 walk-forward windows per strategy | G2 |
| FR-18 | Paper trading with live prices and simulated fills | Must | engine/ | S6-09 | Planned | Planned | 4+ weeks of paper results against the backtest | G3 |
| FR-19 | Place, track, amend, cancel orders; partial fills; reconcile | Must | engine/, risk/ | S4-01, S4-10, S4-12 | Planned | Planned | Testnet integration: partial fill, duplicate request, restart mid-order | Phase 4 |
| FR-20 | Exchange-side stop-loss on every entry where supported | Must | engine/ | S1-11 (spike), S4-11 | `spikes/m19/stop_orders.py` | None (spike) | ADR-010 Provisional; CO-4, CO-8 | Phase exit |
| FR-21 | Risk per trade at most 1% (configurable) | Must | risk/, libs/tradecore | S1-06, S4-02, S4-04 | `libs/tradecore/src/tradecore/sizing.py`, `config.py`, `config/risk.toml` | `test_sizing.py` (property), `test_config.py` | PR #17; 100% coverage | Phase exit |
| FR-22 | Daily loss limit (e.g. 3%) | Must | risk/ | S1-06 (ceiling only), S4-03, S4-05 | `config/risk.toml`, `tradecore/config.py` | `test_config.py` | Ceiling stored; runtime check S4-05 | Phase exit |
| FR-23 | Capital-floor kill switch | Must | risk/ | S1-06 (ceiling only), S1-05 (halt), S4-03, S4-08 | `config/risk.toml`; `db/migrations/versions/0001_baseline.py` (`halt_state`) | `test_config.py`; `db/tests/test_migrations.py` (CI) | Floor check at runtime: S4-03 | Phase 4 drill |
| FR-24 | Exposure caps; spot only, no leverage | Must | risk/ | S1-04 (guard: spot only), S4-04 | `engine/guard/validate_config.py` | `engine/tests/test_guard.py` | Caps: S4-04 | Phase exit |
| FR-25 | Pause on gaps, exchange errors, stale data | Must | risk/ | S4-06 | Planned | Planned | Fault-injection tests per condition | Phase exit |
| FR-26 | Scheduled profit split to vault and trading base | Must | risk/ | S4-13 | Planned | Planned | Split instruction computed only from realised, free USDT | Phase exit |
| FR-27 | Vault never allocated; owner withdraws manually | Must | risk/, process | S4-13 | Planned | Planned | Bot key shown unable to see or move vault funds | Phase exit |
| FR-28 | Telegram and email alerts | Must | api/, watchdog/ | S6-04 | Planned | Planned | Alert delivery under 60 s in drills | Phase 6 |
| FR-29 | Emergency stop (web and Telegram) | Must | api/, engine/ | S4-07, S6-05 | Planned | Planned | Restart test: halt still in force | Phase 6 |
| FR-30 | Monthly PDF/CSV report | Should | api/ | S7-05 | Planned | Planned | Report matches the ledger to the cent | Phase 7 |
| FR-31 | Append-only audit log | Must | db/, api/ | S1-05, S2-06, S7-04 | `db/migrations/versions/0001_baseline.py` (grants) | `db/tests/test_migrations.py` (CI `database`) | PR #21 | Phase exit |
| FR-32 | Owner approval for config changes to go live | Should | api/ | S3-09, S8-03 | Planned | Planned | Test: engine refuses to start live without a signed approval record | Phase exit |
| FR-33 | TradingView webhooks | Could | none | — | Planned | Planned | Not applicable | Phase exit |
| FR-34 | Second exchange | Could | none | — | Planned | Planned | Not applicable | Phase exit |
| NFR-01 | 99.5% monthly uptime; auto-restart; reconcile after restart | Must | infra/, engine/ | S6-02, S6-04, S7-02 | Planned | Planned | Uptime from monitoring over the paper period; restart drill | G3 |
| NFR-02 | Signal to order under 2 s | Must | engine/, risk/ | S4-02, S4-09 | Planned | Planned | Latency percentiles on testnet, including the risk call | Phase exit |
| NFR-03 | Secrets Manager, TLS, 2FA, least-privilege IAM, no withdrawals | Must | infra/, api/ | S1-03, S1-12, S2-01, S2-02, S2-03, S2-05, S6-02, S7-03 | CI scanners; `infra/terraform/`; `api/src/tradeapi/logging.py` (log redaction, S2-01) | Checkov 38/0 in CI; `api/tests/test_api_logging.py` and `test_authorization_header_never_reaches_the_log` (S2-01) | PR #16, #24; S2-01 PR (in review) | Phase exit |
| NFR-04 | Key locked to the server's static IP | Must | infra/ | S6-02, S7-03 | Planned | Planned | Testnet call from another IP is rejected | Phase exit |
| NFR-05 | NTP; rate limits; retries with backoff | Must | engine/ | S4-10, S7-02 | Planned | Planned | Rate-limit and retry tests with a mocked exchange | Phase exit |
| NFR-06 | Every trade traceable to signal, model version and config | Must | db/, risk/ | S4-01, S4-02, S4-12 | Planned | Planned | Trace query from an order back to its signal and approval | Phase exit |
| NFR-07 | Daily encrypted backups to S3, kept 90 days | Must | infra/ | S6-03 | Planned | Planned | Restore drill log | Phase 6 |
| NFR-08 | Usable on a phone; key numbers visible without scrolling | Must | web/ | S2-09, S2-10 | Planned | Planned | Playwright at phone width | Phase exit |
| NFR-09 | AWS under $60 a month | Must | infra/ | S6-01 | Planned | Planned | Monthly AWS bill | Phase exit |
| NFR-10 | Dockerised; infrastructure as code; 80%+ risk-module coverage | Must | all | S1-02, S1-03, S1-04, S2-01, S2-11, TD-01, S6-02 | `pyproject.toml`, `uv.lock`, `infra/compose/`, CI coverage gate; `api/Dockerfile` and compose `api` (S2-01) | CI `quality` (95% tradecore gate; 90% `tradeapi` gate, S2-01); CI `stack` (api healthy, S2-01) | PR #14, #16, #19; S2-01 PR (in review) | Phase exit |
| NEW-1 | Independent watchdog on separate infrastructure | Provisional | watchdog/, infra/ | S6-06, S6-07 | Planned | Planned | Watchdog drills passed (A7) | G3 (A7) |
| NEW-2 | Execution realism and calibration | Provisional | backtest/ | S3-02, S3-03, S6-09, S7-01 | Planned | Planned | Calibration report: modelled against actual paper fills | G3 |
| NEW-3 | Full performance metrics | Provisional | libs/tradecore | S1-07 | `libs/tradecore/src/tradecore/metrics.py` | `test_metrics.py` (known answers) | PR #18 | Phase exit |
| NEW-4 | Trade-permission gate, cash by default | Provisional | risk/ | S4-06 | Planned | Planned | Gate refusal tests per condition | Phase exit |
| NEW-5 | Independent security verification | Provisional | CI, process | S1-03, S2-11, S2-12, S4-14, S7-03 | `.github/workflows/ci.yml` (security job), CodeQL | Canary PR #15 | PR #16 | G3 (A7, A18) |
| NEW-6 | Decimal arithmetic and idempotent orders | Provisional | libs/tradecore, engine/ | S1-06, S4-04, S4-10 | `tradecore/money.py`, `tradecore/nofloat.py` | `test_money.py`, `test_nofloat.py` | PR #17; idempotent orders S4-10 | Phase exit |
| NEW-7 | Persistent halt needing Owner restart | Provisional | risk/, api/ | S1-05 (seeded halt), S4-07, S6-05 | `0001_baseline.py` (`halt_state`, trigger) | `db/tests/test_migrations.py`; CI `stack` job (survives restart) | Owner-only clear: S4-07 | Phase exit |
| NEW-8 | Multi-user, non-custodial, invite-only | Approved (A27) | db/, api/, web/, risk/, engine/ | S2-02, S2-03, S2-04, S2-05, S2-06, S2-08, S2-10, S2-11, S2-12, S2-13, S2-14; per-account work in Phases 3 to 9 (ADR-012) | `accounts`, `account_id` with forced RLS on every per-account table, `api_app` NOBYPASSRLS (`0002_accounts_auth.py`, S2-02); invitations, acceptance, viewer grants, disable and enable through `SECURITY DEFINER` functions (`0008_invitations_user_admin.py`, `api/src/tradeapi/admin/`, S2-13a) | `db/tests/test_isolation.py` (S2-02); `db/tests/test_invitations.py`, `api/tests/admin/test_invitations.py` (S2-13a); per-user data keys, blind index and erasure by crypto-shredding (`0009_crypto_shredding.py`, `api/src/tradeapi/auth/pii.py`, `api/src/tradeapi/admin/erase.py`; tests `db/tests/test_crypto_shredding.py`, `api/tests/admin/test_erasure.py`, TD-07); RBAC matrix (S2-04) | Planned | Phase 2 exit |

**Must requirements with no ticket:** none.
