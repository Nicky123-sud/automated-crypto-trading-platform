# System architecture

Status: **Provisional** (P3, P5, P6, P14, P16). It describes what exists (marked **Built**) and what is planned (marked **Planned**, with the phase). Decision sources: ADR-001 to ADR-010 and the [blueprint](../blueprint/architecture-and-kill-switch.md). The decision register wins over this document.

## 1. Principles

1. **Strategies emit signals; nothing else trades.** Every entry passes the independent risk service (ADR-003). Exits and stops are never blocked.
2. **Fail closed.** Missing data, timeouts and errors mean no new entry.
3. **Cash is the default state.** The trade-permission gate must pass first (ADR-008).
4. **The exchange is authoritative** for balances and orders. Our database records intent and reconciles to the exchange (S4-01).
5. **Decimal only** for money and quantities; floats are banned by lint in financial code.
6. **Persistent halt.** It is set easily, cleared only by the Owner with a hardware key.
7. **Separation by credentials, contexts and accounts.** Several users share the platform (A27, [ADR-012](../adr/ADR-012-multi-user-non-custodial.md)). Each user's data, exchange key, risk limits and halt belong to their own account, isolated by row-level security in the database as well as in code. Login contexts still separate everyday use from step-up actions.

## 2. Trust zones and context

```mermaid
flowchart TB
  subgraph Owner["Owner zone (human)"]
    O[Owner: hardware keys<br/>master account + vault]
  end
  subgraph Platform["Platform AWS account (Phase 6)"]
    E[Freqtrade engine<br/>dry-run only]
    R[Risk service<br/>fail closed]
    A[API: auth, RBAC, audit, halt]
    W[Web dashboard]
    D[(Postgres + TimescaleDB)]
    X[(Redis)]
  end
  subgraph Watch["Watchdog AWS account (Phase 6)"]
    WD[Watchdog Lambda<br/>read-only key]
  end
  EX[(Exchange trading sub-account)]
  E -- approval request --> R
  E -- spot orders (testnet) --> EX
  R --> D
  A --> D
  E --> X --> A --> W
  WD -- read only --> EX
  WD -- set halt only --> A
  O -- manual sweep --> EX
  O -- WebAuthn step-up --> A
```

| Zone | Holds | Cannot |
|---|---|---|
| Platform | The engine (trade key: read and spot trade, IP-locked), risk service, API, data | Transfer or withdraw (no such key exists, A8); read the vault |
| Watchdog | Read-only exchange key; may set the halt; may stop the engine via one narrow role | Place, cancel or increase orders on Binance (ADR-004); clear a halt |
| Owner | Master account, vault, hardware keys, Owner role | Nothing is automated here; sweeps are manual (ADR-002) |

## 3. Components

| Component | Path | Responsibility | State |
|---|---|---|---|
| tradecore | `libs/tradecore` | Decimal money, exchange rounding, sizing, risk ceilings, metrics, key-permission checks, no-float lint | **Built** (S1-06, S1-07, S1-10) |
| Engine guard | `engine/guard` | Refuses any config that is live, force-entry, position-adjustment, non-spot, margin, has credentials, or uses pairs outside BTC/USDT, ETH/USDT and BNB/USDT (A30) | **Built** (S1-04, S1-11) |
| Candle downloader | `engine/downloader` | Public monthly archives, SHA-256 verified, idempotent insert, gap report | **Built** (S1-08) |
| Order-book recorder | `engine/recorder` | Public diff-depth plus trades, sequence-checked local book, snapshots | **Built** (S1-09) |
| Key-check CLI | `engine/keycheck` | Testnet key verdict, fail closed | **Built** (S1-10) |
| Database | `db/` | Alembic migrations, roles, grants, row-level security per account | **Built**; the migrations are listed in [DATABASE_ARCHITECTURE.md](DATABASE_ARCHITECTURE.md) |
| Local stack | `infra/compose`, `scripts/afrikafx.py` | Database, Redis, risk service, API, dashboard, feeds and Freqtrade (dry-run), pinned by digest, bound to 127.0.0.1; one command starts it | **Built** (S1-04, S6-14 Part A); the 72-hour run is owed |
| Terraform | `infra/terraform` | Platform and watchdog account skeletons; validate only | **Built** (S1-12), never applied |
| API | `api/` | FastAPI: sign-in, roles, audit, market, portfolio, risk, orders, strategies, halt | **Built** (Phase 2, and the reads of Phases 3, 4 and 6) |
| Dashboard | `web/` | Next.js, phone-first | **Built** (Phase 2; design system S2-15). The Capital page shows a practice account; no profit split exists while the ratio is unset (#71) |
| Market feed | `engine/marketfeed` | Public tickers into Redis, for display only (TD-11) | **Built** (S2-07); the owner's 24-hour run is owed (#41) |
| Stored market data | `engine/marketdata`, `engine/recorder` | Two opt-in services: closed candles every minute with gap repair, and order books with trades. Public data, their own database role | **Built** (S3-15); 24-hour run outstanding |
| Strategy base | `engine/strategy/` (`base.py`, `risk_client.py`, `risk_http.py`, `guards.py`) | Signals only; final, fail-closed sizing and risk callbacks; every entry carries an enforced stop; forbidden overrides and imports refused. Outside backtesting an entry needs the risk service's signed approval | **Built** (S3-01, S4-09) |
| Backtest realism | `backtest/` | Fill rules, cost model, walk-forward, G1 and G2 verdicts | **Built** (S3-02 to S3-05, S3-12); no strategy has been judged yet |
| Risk service | `risk/` | Approvals, gate, limits, halt, practice books, monitor | **Built** for practice accounts; every entry is still refused, because the gate has no approved thresholds (#64). The L3 step (S4-08) and testnet accounts are planned; see [RISK_ENGINE_ARCHITECTURE.md](RISK_ENGINE_ARCHITECTURE.md) |
| Practice feed and launcher | `engine/practicefeed`, `engine/launcher` | Prices, equity, reconciliation and market inputs of a practice account; the bot starts only with the approved configuration | **Built** (S4-21 to S4-23, S4-28) |
| Order execution, reconciler, ledger | `engine/{execution,reconcile,ledger}` | Order lifecycle with fixed ids, comparison with the exchange, realised profit | **Built and tested without an exchange**; no service runs them yet (#327), and no testnet order was sent |
| ML | `ml/` | Features, labels, registry, filter, drift, regime | Features and labels **built** (S5-02, S5-03), research only: in no image and imported by no service. The rest planned (Phase 5); see [ML_ARCHITECTURE.md](ML_ARCHITECTURE.md) |
| Watchdog | `watchdog/` | Independent detection and halt | Planned (Phase 6) |

## 4. Backend (API) architecture

### 4.1 Built (S2-01): `api/`, package `tradeapi`

A uv workspace member (`api/pyproject.toml`). Accounts, memberships and row-level security came with S2-02 (ADR-012).

| Module | Responsibility |
|---|---|
| `settings.py` | `Settings` (pydantic-settings), read from the environment only, never a `.env` file. Required: `DATABASE_URL` (`postgresql+psycopg://` only) and `REDIS_URL`, both held as `SecretStr`. Optional: `API_ENV` (`local`, `test` or `production`; the default `production` hides the OpenAPI docs), `API_LOG_LEVEL`, `API_MIGRATIONS_DIR` and `API_READINESS_TIMEOUT_SECONDS` (at most 2). A missing or invalid setting exits with status 2, and the message names the setting, never its value |
| `environment.py` | `GET /api/v1/environment` (S2-16): the declared `TRADING_MODE`, checked by `tradecore.environment.verify` against the bot's configuration and its start guard (`engine/guard`, copied into the image). `tradecore.environment_source` reads both for the API and the risk service, so they answer alike. Unset, unknown, unreadable or inconsistent answers `unverified` with fixed reasons, never a host, URL or key. No input gives a live mode |
| `logging.py` | structlog JSON lines for structlog and standard-library (uvicorn) records. Redaction runs after exception formatting. It masks any key matching `secret\|token\|password\|key\|authorization\|cookie`, at any depth and in ASGI header lists, and scrubs `Bearer`/`Basic` credentials and URL passwords inside text |
| `errors.py` | One error body, `{code, message, request_id}`; unhandled errors return `internal_error` with no traceback. `RequestContextMiddleware` is the outermost layer. It accepts a supplied `X-Request-ID` only if it is 1 to 64 characters of `[A-Za-z0-9-]`, otherwise generates one, and sets the header on every response. It writes one access line (`request_id`, `method`, `route` template, `status`, `latency_ms`) |
| `health.py` | `GET /api/v1/health`: liveness with no dependencies. `GET /api/v1/ready`: database `SELECT 1`, Redis `PING` and Alembic revision equal to the script head, run concurrently with a per-check timeout of at most 2 s. Returns 200 `ready` or 503 `not_ready`, reporting only `ok` or `fail` per check |
| `app.py` | `create_app(settings, checks=None)` and `create_app_from_env()` for `uvicorn --factory`. The lifespan owns the async engine (psycopg) and the Redis client |

Runtime: `api/Dockerfile` is a multi-stage build on a digest-pinned `python:3.12` slim image, running as non-root uid 10001. The compose service `api` publishes `127.0.0.1:8000` with a read-only root filesystem, all capabilities dropped and `no-new-privileges`. Since S2-02 it connects as `api_login` (NOBYPASSRLS, member of `api_app`), never as the owner role. See DATABASE_ARCHITECTURE.md section 2.

### 4.2 Read API contracts (S2-08)

Every response object carries `source` (exactly `live`, `testnet`, `simulated` or `unavailable`; A40) and `as_of` (UTC, ISO 8601). Money and quantities are Decimal strings; a value that cannot be obtained is `null` with `source: "unavailable"` and a `reason`, never zero and never a cached value. Sources are never summed into one total.

| Route | Declaration | Source |
|---|---|---|
| `GET /api/v1/candles?symbol&timeframe&from&to` | `session` (shared market data) | `live` from TimescaleDB; at most 5,000 rows, then `next_from`; empty range `unavailable` with `rows: []` |
| `GET /api/v1/prices` | `session` | `live` from `prices:last:<SYMBOL>` (S2-07) with `stale` after 30 s; Redis down or no price: `unavailable` |
| `GET /api/v1/halt` | `account_viewer` | the session's account row and the platform row, each `live` |
| `GET /api/v1/portfolio` | `account_viewer` | `simulated` from the local dry-run bot only for the account in `FREQTRADE_DRYRUN_ACCOUNT_ID`; every other account, or a bot that cannot answer, `unavailable` |
| `GET /api/v1/metrics?scope=simulated` | `account_viewer` | `tradecore.metrics` over the bound bot's whole closed-trade history, read page by page (500 per call) until the bot's `total_trades`; equity sampled at each close. Freqtrade dates carry no time zone and are read as UTC. No closed trades, an incomplete history or more than 100,000 trades: `unavailable` |
| `GET /api/v1/backtests?limit&offset&strategy`, `GET /api/v1/backtests/{run_id}` | `platform_admin` (platform admin and owner, admin context) | S3-11 Part A: research-run metadata from `research_runs` joined to `research_artifacts` (`api_app` SELECT, 0012), each value `simulated` or `unavailable`; newest first, `limit` 1 to 100, `offset` 0 to 10,000. Never `object_key`, `backend`, a bucket, host, path or parameter value. Report bodies and charts are always `unavailable`; a run without G1 flags is `not_evaluated` (limits below) |
| `GET /api/v1/accounts/{account_id}/orders?limit&cursor`, `GET /api/v1/accounts/{account_id}/fills?limit&cursor` | `account_viewer` (viewer or account owner, viewer context; the session's account only, else 404) | S4-16 Part A: the account's orders and fills from the S4-10 tables (`api_app` SELECT on `orders` and `fills`, 0018; forced RLS), newest first, keyset paging, `limit` 1 to 100; Decimal strings; `source` `testnet` or `unavailable`, never `live`. Never the client order id, `source_id`, exchange order id or trade id; transitions are not served. Database down: 503 `unavailable` |
| `GET /api/v1/accounts/{account_id}/signals?limit&cursor` | `account_viewer` (as above) | S4-26: the practice bot's entry signals, newest candle first: strategy, version, pair, candle, entry, stop, `outcome` (`approved`, `refused`, `not_asked`), fixed reason words and the state of its order. No parameter or indicator value (A32); `source` is `simulated`; 503 when the database is unavailable |
| `GET /api/v1/accounts/{account_id}/risk` | `account_viewer` (as above) | S4-17: the limits (platform maximum, the account's own stricter value, value in force, and a change that waits; TD-67), equity, use of the daily loss limit, the capital floor in use, exposure per pair and in total, both halts and the newest 20 risk events (fixed words). `source` is `simulated`, `testnet` or `unavailable`. Each part has a status and a reason; an unknown value is null. Details: [RISK_ENGINE_ARCHITECTURE.md](RISK_ENGINE_ARCHITECTURE.md) section 2.3 |
| `POST /api/v1/accounts/{account_id}/risk-limits` | `account_owner`, step-up `risk.limits.change` (`CHANGE LIMITS`), CSRF | TD-67: the account's own risk per trade, daily loss and drawdown, all three in one request; never above 0.5%, 2% and 10% (422). `set`: in force at once. `waiting`: a value is looser than the one in force, so the change counts after 24 hours. 409 `halted`: looser while the account or the platform is halted |
| `POST /api/v1/accounts/{account_id}/risk-limits/{change_id}/cancel` | `account_owner`, CSRF | TD-67: drops a change that still waits, without a key, because the values in force stay. 409 `not_waiting` otherwise |
| `GET /api/v1/platform/invitations` | `platform_owner` (admin context) | S2-25: open invitations, newest first: id, pending account name, when made, when it runs out. Never a token, a link or an address |
| `POST /api/v1/platform/invitations/{invitation_id}/withdraw` | `platform_owner` (admin context), step-up `platform.invitation.withdraw` (`WITHDRAW INVITATION`), CSRF | S2-25: the link is then refused like an unknown one. `unchanged` when it was withdrawn before or had run out; 409 `invitation_used`; 404 when unknown |
| `GET /api/v1/platform/accounts` | `platform_owner` (admin context) | S2-24: every trading account, oldest first: id, name, owner's email (null once erased), status, whether it is halted and at which level (null: unknown), and when it was made. No amount, order, position, key or halt reason, and no total |
| `GET /api/v1/platform/machine-alerts`, `POST .../{kind}/acknowledge` | `platform_owner` (admin context); the mark with CSRF | S2-26: the alerts about the machine (`backup_failed`, `disk_low`, `memory_low`, `email_failed`) that are still true or not seen yet, one row for each kind however many accounts carry a copy, and never which accounts. `watching` is `running`, `not_running` or `no_account` (no practice bot was ever heard, so nobody checks the machine). The mark counts for every copy, is audited and clears no halt; 404 when there is no such alert |
| `/` in the admin view | uses `GET /halt/all`, `/system/health`, `/prices`, `/platform/machine-alerts`, `/platform/accounts`, `/platform/users`, `/platform/invitations` and `/platform/activity` | S2-26: the platform's home page. One card for each read, once a minute; a read that failed is "unavailable", one the role may not make (403) has no card. Counts only, never an amount |
| `GET /api/v1/auth/options`, `POST /api/v1/auth/forgot-password` | `public`; the second with CSRF | S6-18: whether a password-reset link can be asked for by email (`reset_by_email`), and asking for one. Always 202 `accepted`, whatever the address; 409 `reset_email_off` for everybody while email is off; 429 after 10 an hour for one client address |
| `GET /api/v1/system/market-data` | `session` (shared market data) | TD-66: for each approved pair and series of the two market-data services (`candles`, which the permission gate needs for volatility, and `recorder`, for research only): `current`, `late`, `not_running` or `never`, when it was last complete, and the gaps still open. A service is `not_running` when it completed nothing for 5 minutes; off, stopped and cut off from the exchange look the same from here. Database down: 503, never `current` |
| `GET /api/v1/accounts/{account_id}/capital` and `.../capital/postings` | `account_viewer` (as above) | S4-13 Part C: starting capital, floor and equity from the same read as `/risk`; the USDT in the practice books, what approved entries may still take with their fee, what is free, and what is held at the last price; the ledger's rows, newest first, paged. An unknown part has a reason and no number. A ledger without rows is `unknown`, never an empty result: practice trades are not posted yet |
| `GET /api/v1/accounts/{account_id}/viewers` | `account_owner` (the session's account, 403 otherwise; a viewer is refused) | TD-68: the account owner's own list of the addresses they gave read-only access to, newest first: address, date, and whether the address was recorded. An address without a login is listed like any other, so the list never says who has one. `POST` on the same path gives access to an address, or ends it by the line's id or the address, each with a security key |
| `GET /api/v1/accounts/{account_id}/positions` | `account_viewer` (as above) | S4-18: a practice account's open positions from its own books: quantity, average cost with buy fees (A71), value and unrealised result at the best bid, and the protective stop `confirmed`, `missing` or `unknown`. Books not compared in the last 120 seconds, and every testnet account, answer `unavailable` with the reason |
| `GET /api/v1/accounts/{account_id}/alerts`, `GET .../alerts/history`, `GET .../alerts/count`, `POST .../alerts/{alert_id}/acknowledge` | `account_viewer`; `account_owner` with CSRF | S6-16: what is wrong with the practice account now, or was and is not marked as seen: fixed words, never an amount or id. `watching` is `not_running` when the risk service has not finished a round for 60 seconds, so an empty list is never read as "all well". Marking as seen is audited and clears no halt. S6-12: `history` pages through the alerts that are over and seen, newest first; `count` is the number for the bell, read once a minute by every page, so it is outside the per-address limit. Alerts about the computer (backup, disk, memory) are served to the platform owner only |

**Backtest read API limits (S3-11 Part A).**

1. **Report bodies** (full reports, trade lists, logs) are not served: `report_body` is always `unavailable` with its reason, never a fabricated value.
2. **Charts** (equity curves, drawdown) are not available, for the same reason: `charts` is `unavailable`.
3. **Historical G1 verdicts:** `research_runs` is append-only, so a run recorded before the runner evaluated G1 (no `g1_*` criterion flags in its metrics) is shown as `not_evaluated`, whatever its verdict column holds (before this change the column held the runner's 2x-cost verdict, not G1's). Only a new run records a G1 verdict; nothing back-fills or rewrites old rows.
4. **Metrics** are only those the runner wrote to the `metrics` JSONB (the 2x-cost `net_pnl`, `max_drawdown`, `sharpe`, `profit_factor`, `trade_count`, as Decimal strings).
5. **Serving report bodies later** needs a separate read-only worker and the owner's approval of the S3 bucket's creation and spend (A42).

The API image installs neither `backtest` nor `boto3` (`api/tests/backtests/test_backtests.py` checks the locked closure of `tradeapi`).

**Current session (TD-10).** `GET /api/v1/auth/session` (`session`; a pending login is refused) returns `context`, `active_account_id`, `accounts` (the caller's own memberships in active accounts, through the user-scoped row-level security), `expires_at` and `as_of`, with `Cache-Control: no-store`. It never returns a token or its hash, an email or its hash, password or TOTP material, or an IP hash (a test pins the field set). An active account the caller is no longer a member of is reported as `null`. It is mounted without the auth router's per-IP login limiter, like the other signed-in reads. A database failure while authorising any signed-in route is 503 `service_unavailable` (fail closed), not 500.

**Own sign-in notices (TD-31 Part C, A82).** `GET /api/v1/auth/notices` (`session`, both views) returns the kind and time of what changed in the caller's own sign-in details, and whether they have seen it. It takes no user, and is mounted without the login limiter because the bell reads it every minute. `POST /api/v1/auth/notices/seen` (CSRF) marks the list as seen up to its newest notice and removes nothing.

The account always comes from the session, never from a parameter. The Freqtrade client is standard-library HTTP with a 2 s timeout, Basic auth from settings (never logged), JSON parsed with `parse_float=Decimal`. `api/openapi.json` is generated by `api/scripts/export_openapi.py` from the production route set; a test fails when the committed copy is stale.

### 4.3 Rules every route follows (built)

- Pydantic v2 contracts, SQLAlchemy Core (async), structlog JSON logs with redaction, and one error model `{code, message, request_id}`.
- Versioned `/api/v1`. Every route declares a minimum role; an undeclared route stops the app from starting (S2-04, `api/tests/rbac/test_startup_check.py`).
- Database role `api_app`: least privilege; INSERT and SELECT only on the audit log.
- Owner actions: a WebAuthn assertion bound to `{action, payload hash}`, plus a typed confirmation (S2-05, `api/tests/owner/test_stepup.py`).
- The OpenAPI schema is exported to `api/openapi.json` and drives the typed web client.

## 5. Frontend architecture (Phase 2; foundation built in S2-09)

**Built (S2-09): `web/`.**
- Next.js 16 App Router, React 19, TypeScript strict. `web/src/api/schema.ts` is generated from the committed `api/openapi.json` (`pnpm --filter web gen:api`); CI fails when it is stale. `web/src/api/client.ts` is the only way to call the API.
- The browser talks to one origin: Next.js rewrites `/api/*` to the API (`API_ORIGIN`, fixed at build time). Session and pending cookies stay `__Host-`, HttpOnly, Secure, SameSite=Strict and are never read by page code; every POST fetches a CSRF token and sends it in `X-CSRF-Token` (S2-03).
- `web/response-rules.mjs` (TD-55), called by the preload before Next.js, puts `nosniff` and, in production, HSTS on every HTTP answer, `/api/` and static files included, and answers 405 to a method other than GET, HEAD or POST outside `/api/`.
- `web/src/proxy.ts` sets, on every page response: CSP with a fresh nonce per request (`script-src 'self' 'nonce-…' 'strict-dynamic'`, no `unsafe-inline` for scripts; `unsafe-eval` only in development), `frame-ancestors 'none'`, `object-src 'none'`, `Referrer-Policy: no-referrer`, `Permissions-Policy` (camera, microphone, geolocation denied), `nosniff`, `X-Frame-Options: DENY`, and HSTS in production only. Pages other than `/login` and `/logout` without the session cookie redirect to `/login`; the API decides whether the cookie is valid.
- Pages: `/login` (password, then TOTP), `/` (shell: account view or platform admin view, active account's name, account switcher when the session lists several accounts), `/logout`. The shell shows no metric. Since TD-10 the shell reads `GET /api/v1/auth/session` on every load and after every account switch and shows only that answer: 401 goes to `/login`, anything else that is not a 200 shows "Service unavailable" and no accounts. Nothing about the session or accounts is kept in browser storage (a test fails if source code uses `sessionStorage`, `localStorage` or IndexedDB).
- Money: `web/src/lib/money.ts` formats Decimal strings with string operations only; an ESLint rule forbids float parsing in it and in `web/src/features/**`. Since S2-10 it also accepts exponent notation (`0E-18`, `1E-8`, Python's `str(Decimal)`) by moving digits, never by parsing a float.
- Overview (S2-10, `/`, inside the shell once the session is known; `web/src/features/overview/`): halt banner (account and platform rows separately; a failed read says "halt state unavailable", never "running"), price tiles (one `GET /api/v1/prices`, then `WS /api/v1/ws/prices`; polling every 5 s while the socket is down; a pair is stale after 31 s of silence or when the relay says so), portfolio value and key metrics with a source badge (`UNAVAILABLE` with the reason, never zero; win rate never alone), then the candlestick chart. Everything is for the active account only and remounts on an account switch; no platform total across accounts. No order, trade or control action.
- Chart: TradingView Lightweight Charts 5.3.0 (Apache-2.0, owner approval 8 Dec 2026, 01:36 UTC) with fancy-canvas 2.1.0 (MIT); 1m, 5m, 15m, 1h, 4h and 1d; zoom, pan and crosshair from the library; an `extend` hook for later volume, indicators and trade markers. `web/src/features/overview/chartData.ts` is the one file allowed to turn a Decimal string into a JavaScript number, to plot it only (ESLint exception with its reason). The attribution logo stays on and `web/NOTICE` keeps the upstream NOTICE. CSP: the library injects one fixed `<style>` for that logo; its SHA-256 is allowed in `style-src` (`CHART_STYLE_HASH` in `proxy.ts`), never `unsafe-inline`; `web/src/chart-csp.test.ts` recomputes the hash from the installed bundles.

**Rules of every page (built):**
- Phone-first (NFR-08). Every money value is rendered from Decimal strings.
- Every figure carries a data-source badge (`LIVE`, `TESTNET`, `SIMULATED` for dry-run or backtest, `UNAVAILABLE` when there is no fresh value); sources are never mixed in a total. A value that cannot be obtained is shown as unavailable, never as zero or a stale number (constitution section 4.3). **Rule (TD-26): unavailable means no value; never substitute a value; HALTED is always visible.** Market data names itself (`LIVE MARKET DATA`, `MARKET DATA UNAVAILABLE`, TD-25) so it is never read as the trading environment (TESTNET / SIMULATED) or the execution state (HALTED). Regression tests in `web/src/features/overview/Overview.test.tsx` fail if either rule breaks.
- "Not trading because" (S4-06 Part A, `web/src/features/gate/`), the emergency stop (S6-05 Part A, `web/src/features/emergency-stop/`) and the halt banner (S2-10) are built. Stopping by Telegram is planned (S6-05 Part B).

## 6. Infrastructure

| Environment | Where | State |
|---|---|---|
| Local | Docker Compose on the owner's machine; ports on 127.0.0.1 | **Built** |
| CI | GitHub Actions. `governance-checks` needs every other job of `ci.yml`; the ruleset requires it, `automerge-policy` and CodeQL | **Built** |
| Cloud dry-run | Platform account: one Graviton EC2 with an Elastic IP, Secrets Manager, CloudWatch, SES, encrypted S3 backups; watchdog account: Lambda and SNS | Planned (Phase 6); needs written spend approval (S6-01) |

- Deploys use GitHub OIDC to SSM: no SSH and no stored AWS keys.
- Self-hosted Postgres with TimescaleDB on EC2 (P16), because TimescaleDB is not available on RDS for PostgreSQL.
- The Terraform state backend is decided in S6-01.

## 7. Data contracts between services

| From → to | Contract | Status |
|---|---|---|
| Engine → risk | `ApprovalRequest` / `ApprovalResponse` v1, Decimal strings, 1 s timeout, refuse on any failure; both directions signed | **Built** (S4-02, TD-17, S4-09) |
| Market feed → API | Redis `prices:last:<SYMBOL>`: `{symbol, bid, ask, last, exchange_ts, received_ts, source}` | **Built** (S2-07) |
| API → web | OpenAPI `api/openapi.json`; every payload has `source` and `as_of` | **Built** (S2-08) |
| Watchdog → API | Set-halt-only credential | Planned (S6-07) |
| Everyone → database | Migrations only; role-scoped grants | **Built** |

## 8. Separation of financial data responsibilities

| Data | System of record | Notes |
|---|---|---|
| Balances, open orders, fills | Exchange | Reconciled on start, every 60 s and on every fill |
| Signals, approvals, client order IDs | `risk_approvals`, `orders` (ours) | Trace order → approval → signal → config → model |
| Freqtrade trades database | Cache only | Never used for risk or ledger decisions |
| Capital history | `capital_ledger` (append-only) | Reconciles to the exchange; corrections are new rows |
| Audit trail | `audit_log` (append-only, hash-chained from S2-06) | |
| Halt | `halt_state`: one row per account plus the platform row (S2-02) | Only the table owner can clear a halt (allow-list guard) |
