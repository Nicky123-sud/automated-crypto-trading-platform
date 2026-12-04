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
- The halt state is seeded **halted**.
- The API (`api`, S2-01) is built from `api/Dockerfile` and published on `127.0.0.1:8000`. Its readiness needs the migrations at head, so run `uv run alembic -c db/alembic.ini upgrade head` (section 4) after the first `up`.

### 3.1 API service (S2-01)

```sh
curl -s http://127.0.0.1:8000/api/v1/health     # {"status":"ok"}: liveness, no dependencies
curl -s http://127.0.0.1:8000/api/v1/ready      # 200 when database, Redis and migrations are ok; 503 names the failing check
docker compose -f infra/compose/compose.yaml logs api   # redacted JSON lines
```

To run it outside Docker against the local stack, set the environment variables. No `.env` file is read:

```sh
export DATABASE_URL=postgresql+psycopg://trading_owner:<POSTGRES_PASSWORD>@127.0.0.1:5432/trading
export REDIS_URL=redis://127.0.0.1:6379/0       # publish Redis first; compose keeps it internal
export API_ENV=local                            # serves the OpenAPI docs at /api/docs; any other value hides them
uv run uvicorn tradeapi.app:create_app_from_env --factory --host 127.0.0.1 --port 8000 --no-access-log
```

If a required setting is missing or invalid, the process exits with status 2 and names the setting, never its value. The API tests need no services: `uv run pytest api/tests --cov=tradeapi --cov-fail-under=90`.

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

## 6. Testnet steps (owner's machine only)
The Binance spot testnet blocks GitHub runners (HTTP 451), so these steps run locally with the owner's **testnet** key in the environment. The key is never written to a file in the repo and never pasted into a Claude session.

```sh
python -m engine.keycheck                 # S1-10: prints only the verdict
python spikes/m19/stop_orders.py info     # S1-11: public exchange info
python spikes/m19/stop_orders.py probe    # S1-11: testnet stop-order behaviour (owner's key)
```

Record the output in the issue (#11, #12) with no key material.

## 7. Editor
VS Code with the official Python, Ruff and Docker extensions only (tooling inventory). Every other extension, skill or MCP server needs the owner's approval.
