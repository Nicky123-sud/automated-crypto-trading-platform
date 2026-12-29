# Development setup

Verified on Windows 10 (Git Bash) on 3 Dec 2026: `uv sync --locked`, then 1,166 tests passed with 2 database tests skipped. Ruff, mypy strict and the governance check were clean.

## 1. Prerequisites

| Tool | Version | Notes |
|---|---|---|
| Python | 3.12.x | `.python-version`; `requires-python = "==3.12.*"` |
| uv | 0.11.32+ (lock format in `uv.lock`) | <https://astral.sh> |
| Node.js and pnpm | Node 22.x, pnpm 10.28.0 | Only from Phase 2 (`web/`) |
| Docker with Compose | Current | For the local stack and database tests |
| Git | Current | Hardware-key 2FA on GitHub recommended |

Add nothing outside [docs/tooling-inventory.md](../tooling-inventory.md) without the owner's approval.

## 2. First run

```sh
git clone https://github.com/Nicky123-sud/automated-crypto-trading-platform.git
cd automated-crypto-trading-platform
uv sync --locked                      # exact versions from uv.lock
uv run pre-commit install             # gitleaks, ruff, mypy, no-float, governance on every commit
uv run pytest                         # unit tests; database tests skip without DATABASE_URL
uv run ruff check . && uv run ruff format --check . && uv run mypy
uv run python -m tradecore.nofloat libs/tradecore/src
python .github/scripts/governance_check.py
```

## 3. Local stack (dry-run only)

```sh
cp infra/compose/.env.example infra/compose/.env   # then replace every value with a random string
docker compose -f infra/compose/compose.yaml up -d --wait
```

- Services: TimescaleDB (`db`), Redis, Freqtrade 2026.11. All are pinned by digest and bound to 127.0.0.1.
- Freqtrade starts through `engine/guard/validate_config.py`, which refuses anything but dry-run, and `--dry-run` is also forced on the command line.
- Every halt row (one per account plus the platform row) is seeded **halted**.
- The API (`api`, S2-01) is built from `api/Dockerfile` and published on `127.0.0.1:8000`. It connects as the `api_login` role (S2-02). Its readiness needs the migrations at head and that role, so after the first `up` run `uv run alembic -c db/alembic.ini upgrade head` (section 4) and then `uv run python -m db.roles provision-api-login` ([RUNBOOK](../operations/RUNBOOK.md) section 6.1).
- The risk service (`risk`, S4-02) is built from `risk/Dockerfile` and is **not** published (internal network only). It connects as `risk_login`: set `RISK_DB_PASSWORD` in `infra/compose/.env` (compose refuses to start without it) and run `uv run python -m db.roles provision-risk-login` after the migrations. It refuses every approval until S4-03.

### 3.1 API service (S2-01)

```sh
curl -s http://127.0.0.1:8000/api/v1/health     # {"status":"ok"}: liveness, no dependencies
curl -s http://127.0.0.1:8000/api/v1/ready      # 200 when database, Redis and migrations are ok; 503 names the failing check
docker compose -f infra/compose/compose.yaml logs api   # redacted JSON lines
```

To run it outside Docker against the local stack, set the environment variables. No `.env` file is read:

```sh
export DATABASE_URL=postgresql+psycopg://api_login:<API_DB_PASSWORD>@127.0.0.1:5432/trading   # never the owner role
export REDIS_URL=redis://127.0.0.1:6379/0       # publish Redis first; compose keeps it internal
export API_ENV=local                            # serves the OpenAPI docs at /api/docs; any other value hides them
uv run uvicorn tradeapi.app:create_app_from_env --factory --host 127.0.0.1 --port 8000 --no-access-log
```

If a required setting is missing or invalid, the process exits with status 2 and names the setting, never its value.

Since S2-03 the API also needs `TOTP_KEK` and `AUTH_HMAC_KEY`, and since TD-07 `PII_KEK` (generation commands in `infra/compose/.env.example`; migration 0009 also needs `PII_KEK` and `AUTH_HMAC_KEY` when the database already has users). Outside Docker, export the same values as in `infra/compose/.env`.

Since S2-05 the hardware-key (WebAuthn) routes read `WEBAUTHN_RP_ID`, `WEBAUTHN_ORIGINS` (comma-separated) and optionally `WEBAUTHN_RP_NAME`. Set both or neither; with neither, those routes answer 503. Outside production an origin may be `http://localhost:<port>` with `WEBAUTHN_RP_ID=localhost`; in production the API refuses to start with an `http://` origin, `localhost` as RP ID, or an origin that is not the RP ID or a subdomain of it. The compose file does not pass them yet (S2-05b adds the web origin).

Since TD-32 `API_SESSION_ABSOLUTE_MINUTES` (default and maximum 720) and `API_SESSION_IDLE_MINUTES` (default and maximum 30) can shorten how long a sign-in lasts. A larger value stops the API at start. The compose file does not pass them; the defaults apply.

**Windows:** async psycopg cannot run on Windows' default Proactor event loop, so the API's database calls fail when uvicorn runs natively on Windows. Use the compose stack (a Linux container) there. The tests handle this themselves (`api/tests/auth/conftest.py`).

### 3.2 Owner bootstrap and login (S2-03)

Create the platform owner once, with the owner database connection ([RUNBOOK](../operations/RUNBOOK.md) section 6.2):

```sh
set -a; . infra/compose/.env; set +a
export DATABASE_URL=postgresql+psycopg://trading_owner:${POSTGRES_PASSWORD}@127.0.0.1:5432/trading
uv run python -m tradeapi.bootstrap_owner --email you@example.com   # asks for the password twice
```

It prints an `otpauth://` URI once: add it to an authenticator app and type the code it shows; nothing is stored before that code is right. Then log in, with the next code, with `GET /api/v1/auth/csrf`, `POST /api/v1/auth/login` and `POST /api/v1/auth/totp`. Every POST needs the `X-CSRF-Token` header equal to the `__Host-csrf` cookie.

### 3.3 API tests

Without services, `uv run pytest api/tests` skips the database-backed auth tests. CI runs them against TimescaleDB and Redis. Locally, with the owner connection to a throwaway database and a Redis:

```sh
DATABASE_URL=postgresql+psycopg://<owner>:<pw>@127.0.0.1:5432/<db> REDIS_URL=redis://127.0.0.1:6379/0 REQUIRE_DB=1 \
  uv run pytest api/tests --cov=tradeapi --cov-fail-under=90
```

The tests migrate the database, provision `api_login` with a random password and run the app as that role.

### 3.4 Web dashboard (S2-09)

Node 22.12 or later and pnpm 10.28.0 (`corepack enable`). From the repository root:

```sh
pnpm install --frozen-lockfile
pnpm --filter web lint && pnpm --filter web typecheck && pnpm --filter web test
pnpm --filter web gen:api && git diff --exit-code web/src/api/schema.ts   # after any API change
API_ORIGIN=http://127.0.0.1:8000 pnpm --filter web dev                      # http://localhost:3000
```

Or in the local stack, after the API is up: `docker compose -f infra/compose/compose.yaml --profile web up -d --build web`, then open http://localhost:3000 and sign in with the owner bootstrap account (section 3.2). The page shows only what the API returns; with the API down, `/login` says "Service unavailable".

**Client addresses (TD-03).** Compose gives its network the fixed subnet `10.231.27.0/24` and the web container `10.231.27.10`; the API's `TRUSTED_PROXIES` is `10.231.27.10/32`, so only the web server's `X-Forwarded-For` is believed, and each browser gets its own auth rate-limit bucket. If that subnet clashes with another network on your machine, change the subnet, the web address and `TRUSTED_PROXIES` together. Outside compose, leave `TRUSTED_PROXIES` unset (the socket peer is the client). After `pnpm --filter web build`, `node web/scripts/check-forwarded-headers.mjs` shows what the built server forwards (`CHECK_UPSTREAM_PORT` if the build's `API_ORIGIN` is not port 8000).

## 4. Database tests and migrations

```sh
export DATABASE_URL=postgresql+psycopg://trading_owner:<POSTGRES_PASSWORD>@127.0.0.1:5432/trading   # user and db from infra/compose/compose.yaml
uv run alembic -c db/alembic.ini upgrade head
REQUIRE_DB=1 uv run pytest db/tests -v --no-cov
```

## 5. Public data tools

```sh
uv run python -m engine.downloader --help    # 3 years of public candles; rerun inserts nothing
```

## 5a. Research store (S3-10)
Backtest results, tuned parameters and later models never go into this public repository (A32). Point `RESEARCH_STORE` at a directory **outside** the repository before running research code; it has no default, and a path inside the repository is refused:

```sh
export RESEARCH_STORE=file:///home/you/research-store   # Windows: file:///C:/research-store
```

Back that directory up yourself: it is the only copy. `s3://bucket/prefix` is supported by the code, but the bucket does not exist until the owner approves its creation and cost (`infra/terraform/modules/research-store`, never applied from here). The catalog tables come with `alembic upgrade head` (migration 0012).

## 6. Testnet steps (owner's machine only)
The Binance spot testnet blocks GitHub runners (HTTP 451), so these steps run locally with the owner's **testnet** key in the environment. The key is never written to a file in the repo and never pasted into a Claude session.

```sh
python -m engine.keycheck                 # S1-10: prints only the verdict
python spikes/m19/stop_orders.py info     # S1-11: public exchange info
python spikes/m19/stop_orders.py check    # S1-11: read-only balances and open orders (owner's key)
python spikes/m19/stop_orders.py probe --case <IDs>   # S1-11: only the cases the owner authorised (CO-8a)
```

`probe` runs only the case IDs given, in CO-8a's order, and only after the owner authorises them by ID; exit code 2 means `CLEANUP REQUIRED` (cancel and sell back in the testnet web UI). Record the output in the issue (#11, #12) with no key material.

## 7. Editor
VS Code with the official Python, Ruff and Docker extensions only (tooling inventory). Every other extension, skill or MCP server needs the owner's approval.

Since S2-07 the API's WebSockets read `WEB_ORIGINS` (comma-separated browser origins, for example `http://localhost:3000` locally; `https` only in production). Unset, every WebSocket is refused (4403). The public price feed runs with `docker compose -f infra/compose/compose.yaml --profile marketfeed up -d marketfeed` (no key; public data only).

Since S2-08 the API reads, optionally, `FREQTRADE_DRYRUN_ACCOUNT_ID` (the one account the local dry-run bot serves; unset, portfolio and metrics are `unavailable` for everyone), `FREQTRADE_API_URL` (for example `http://freqtrade:8080`), `FREQTRADE_API_USERNAME` and `FREQTRADE_API_PASSWORD` (from the environment only, never logged). After an API change, regenerate the contract with `uv run python api/scripts/export_openapi.py`.
