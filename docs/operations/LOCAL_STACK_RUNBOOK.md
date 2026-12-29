# Local stack runbook (dry-run only)

Stack: `infra/compose/compose.yaml`, with TimescaleDB 2.32.2-pg16, Redis 8.12.0 and Freqtrade 2026.11, all pinned by digest and bound to 127.0.0.1. Setup is in [DEVELOPMENT_SETUP.md](../development/DEVELOPMENT_SETUP.md).

On the owner's computer, use the one-command version of these steps: [RUN_IN_BROWSER.md](RUN_IN_BROWSER.md).

## Start and check

```sh
docker compose -f infra/compose/compose.yaml up -d --wait --wait-timeout 300
docker compose -f infra/compose/compose.yaml ps        # every service "healthy"
```

On a fresh volume, the API reports `/api/v1/ready` 503 until the migrations have run and its login role exists. Do this once, as described in [RUNBOOK.md](RUNBOOK.md), section 6.1:

```sh
uv run alembic -c db/alembic.ini upgrade head              # with DATABASE_URL for trading_owner
uv run python -m db.roles provision-api-login              # needs API_DB_PASSWORD from infra/compose/.env
```

The launcher (below) runs `engine/guard/validate_config.py` last, right before Freqtrade starts. If it prints a refusal, the configuration tried something forbidden (live mode, force entry, position adjustment, a non-spot market, credentials, or a pair other than BTC/USDT or ETH/USDT). Fix the config. **Never** bypass the guard.

## Inspect the halt

```sh
docker compose -f infra/compose/compose.yaml exec db \
  psql -U trading_owner -d trading -c "SELECT account_id, halted, level, reason, set_by, set_at FROM halt_state;"
```

Since S2-02 there is one row per account plus the platform row (`account_id` empty). Every row is seeded **halted**, which is the intended starting state. The owner role is a superuser locally, so it sees every row despite row-level security.

## Clear the halt (local development only)
Locally, only the role that owns `halt_state` (`trading_owner`) can clear a halt. The `halt_state_guard` trigger refuses every other role, including `trading_app`, `api_app` and `api_login`. Phase 4 replaces this with the Owner-only API, which needs an incident report.

```sh
docker compose -f infra/compose/compose.yaml exec db psql -U trading_owner -d trading -c \
  "UPDATE halt_state SET halted = FALSE, level = NULL, reason = 'local dev clear', set_by = 'owner (local)', set_at = now() WHERE account_id IS NULL;"
```

## Which strategy the bot runs (ADR-018)

The bot runs the strategy configuration you approved, and nothing else. There is no start button: it starts with the stack, and with nothing approved it stays in cash. Ask it what it runs:

```sh
docker compose -f infra/compose/compose.yaml logs freqtrade | grep -E "launcher:|heartbeat" | tail -n 2
```

| It says | Meaning | What to do |
|---|---|---|
| `trend_ema_rsi version 3 (approved)` | It runs version 3 | Nothing |
| `cash: no_approved_configuration` | None is in force. A new approval that raises risk waits 24 hours | Approve one, or wait |
| `cash: risk_service_not_configured` | `TRADEPLAT_ACCOUNT_ID` is empty or wrong | Set it in `infra/compose/.env`, then `up -d` |
| `cash: risk_service_unavailable` | The risk service did not answer at the start | Check that `risk` is healthy. The bot changes by itself once it answers |
| `cash: several_strategies_in_force` | Two strategies are approved; one bot runs one | Withdraw the one you do not want, on the Strategies page (`/strategies`), with your hardware key |
| `cash: strategy_not_available` | The approved strategy has no file in this version of the platform | Approve one that exists |
| `cash: configuration_invalid` | A stored configuration does not match its approved content | Treat it as a security incident: keep the database and find out what changed the row |
| `cash: parameters_refused` | The strategy did not load with exactly the approved parameters and candle size. The line before gives the reason | Propose and approve a corrected version |

An approved change takes effect within about a minute: the bot restarts by itself, and open positions keep their stops. Withdrawing the approved configuration has the same delay: the risk service refuses its entries at once, and the bot then restarts in cash with its positions and stops. The same strategy then needs a new approval, which waits 24 hours. To stop entries at once, use the emergency stop (a halt), not `docker stop`: a stopped bot no longer watches its positions.

## The practice account (ADR-017)

The practice account's balance is ours, in PostgreSQL, not the bot's. The bot reports every simulated fill to the risk service, and the `practicefeed` service records prices and equity. The service has its own database login, so put a random `FEED_DB_PASSWORD` in `infra/compose/.env` and provision it once after the migrations (`afrikafx start` does both):

```sh
uv run --locked python -m db.roles provision-feed-login
docker compose -f infra/compose/compose.yaml --profile practice up -d --build
```

`afrikafx start` also starts the service and gives the account to the bot, once the balance below is set (TD-56). By hand it needs `TRADEPLAT_ACCOUNT_ID` in `infra/compose/.env`, starting capital set with the label `simulated`, and the bot's `dry_run_wallet` equal to that capital. **Entries are still refused**: the permission gate has no approved thresholds (#64) and the stop-distance limits have no approved values.

To watch the whole loop work, with a fake market and no internet, on Windows too: `afrikafx practice-test` ([RUN_IN_BROWSER.md](RUN_IN_BROWSER.md)). Its containers are named `practice-e2e-*`; `--only recovery` runs one part. On Linux the programs also run by themselves on a throwaway database:

```sh
DATABASE_URL=<owner url of an empty throwaway database> \
  uv run --locked python risk/e2e/practice_run.py
```

With `--screens`, a Redis address in `REDIS_URL` and a built dashboard (`pnpm --filter web build`, ports 3000 and 8000 free), the same run also compares the dashboard's screens with the books in Chromium.

Two more runs, each on its own empty throwaway database, end with a table that has a result for every planned case; one that was not reached says NOT RUN and fails the run. `risk/e2e/practice_recovery.py` kills the risk service, the price feed, the bot and the database at each step of a trade. It kills **the container that publishes the port in `DATABASE_URL`**, so never point it at a database in use. `risk/e2e/practice_refusals.py` tests orders filled in parts and every refusal, then switches each safety check off once to show that the run notices. Do not start one shortly before 00:00 UTC: it may fail when the day changes.

The bot's orders and fills appear on the dashboard's orders page, labelled SIMULATED. When the account is halted, the bot cancels an entry that has not filled; exits and stops stay.

The bot's own trades are kept in the `freqtrade-state` volume, so recreating its container does not lose them. Reset both together (`down -v`): removing only one leaves the bot and the books disagreeing, and the account halts.

If the account halts with "a reported order was refused" and the order is still open, the halt itself makes the bot cancel it: check that it is gone from the orders page, find out why it had no approval, then clear the halt. If the reason is `filled_after_close`, an entry filled after it was recorded cancelled. The fill is already in the books, so clearing the halt works.

The bot repeats its list of open orders until the books take it, for example after the computer's clock stepped back. It logs `open_orders_unreported` once.

If the account halts with "a reported fill was refused", clearing the halt does not help: the bot repeats the report and it halts again. Create a new practice account, set its id in `infra/compose/.env`, and empty the `freqtrade-state` volume. If prices are missing for more than 90 seconds, entries stop until 00:00 UTC.

## Stop and reset

```sh
docker compose -f infra/compose/compose.yaml down        # keep data
docker compose -f infra/compose/compose.yaml down -v     # delete volumes (candles must be re-downloaded)
```

## API settings for the local dashboard (TD-40)

Compose passes these to the `api` service only; empty means the feature is off. `scripts/afrikafx.py` sets them on each start. The localhost values need `API_ENV=local`; in production the API refuses to start with them.

| Setting | Local value | Empty |
|---|---|---|
| `WEB_ORIGINS` | `http://localhost:3000,http://127.0.0.1:3000` | Every price WebSocket is refused (prices are polled) |
| `WEBAUTHN_RP_ID`, `WEBAUTHN_ORIGINS` | `localhost`, `http://localhost:3000` | Security-key routes answer 503 |
| `API_MAIL_MODE`, `API_PUBLIC_ORIGIN` (S6-18) | Not set by the script; `mailbox` and `http://localhost:3000` to try it ([RUNBOOK](RUNBOOK.md) 8.2) | No email: a forgotten password needs the platform owner's link |
| `FREQTRADE_DRYRUN_ACCOUNT_ID` | The owner's account id | Portfolio and metrics are `unavailable` for everyone |
| `FREQTRADE_API_USERNAME`, `FREQTRADE_API_PASSWORD` | From `.env`, the bot's own values | Compose refuses to start |
| `TRADING_MODE` | `paper` (compose's own default) | The dashboard shows an unverified environment and the risk service refuses every entry |

`TRADING_MODE` is only a declaration: `development`, `testnet` or `paper`. `GET /api/v1/environment` checks it against the bot's configuration and answers `unverified` with reasons if they disagree. No value turns on live trading. The risk service makes the same check on every decision: while the answer is `unverified`, every entry is refused with `environment_unverified`, and exits and stops keep working. The log line `trading_environment` of the API and of the risk service shows the answer at start.

## Unattended running (S6-14)

`compose.yaml` gives every service `restart: unless-stopped`, a memory and a CPU limit, and a log of at most 50 MB.

| Service | Memory | CPUs | At its memory limit |
|---|---|---|---|
| `db` | 2 GB | 2 | One connection's process is ended and PostgreSQL recovers from its log |
| `redis` | 256 MB | 0.5 | It restarts empty: prices refill, sessions are in PostgreSQL |
| `freqtrade` | 1.5 GB | 2 | It restarts and takes its open positions and stops from its volume |
| `api` | 768 MB | 2 | It restarts; the dashboard shows "unavailable" until then |
| `risk` | 512 MB | 1 | It restarts; every entry is refused until then |
| `web` | 512 MB | 1 | It restarts |
| `marketfeed`, `practicefeed` | 256 MB each | 0.5 each | It restarts; without a fresh balance every entry is refused |
| `candles`, `recorder` (only with `market-data`) | 256 MB each | 0.5 each | It restarts, and finds and records what it missed |

Together that is at most 6.75 GB, which Docker Desktop must be allowed to use. PostgreSQL's own memory settings are fixed in `compose.yaml`, because the image otherwise sizes them from the whole computer.

The launcher ends a bot whose web server has not answered for five minutes (for example when it started without internet). Compose then starts it again. On a network that blocks Binance this repeats, and `status` counts it.

Docker does not restart a service that runs but is unhealthy. `status` shows it.

## Chaos scenarios (S7-02 Part A)

Two scripts break something on purpose and check that the platform stays safe. They run only on the owner's own computer, never in CI (A69). They need Docker and Binance's public prices, and cost nothing.

1. Stop the normal stack first, so that the computer has enough memory: `.\afrikafx.cmd stop`. Its data is kept.
2. The database restarts while a platform halt is set: `uv run --locked python tests/chaos/c1_database_restart.py`
3. Redis is gone for 60 seconds: `uv run --locked python tests/chaos/c2_redis_outage.py`

Each script asks you to type `yes`. It then builds its own stack, `afrikafx-chaos`, with made-up keys, its own data, ports and network, and removes it at the end. It never reads `infra/compose/.env`. The last line says `PASSED`, `FAILED`, `NOT RUN` (it could not be prepared) or `REFUSED` (a safeguard stopped it and nothing was started). Copy the output into [phase-07-chaos.md](../reports/TEST_REPORTS/phase-07-chaos.md). A `FAILED` gets its own issue.

If a script was closed halfway, the next run removes what is left. To remove it yourself: `docker compose -p afrikafx-chaos down -v`.

## Troubleshooting

| Symptom | Likely cause | Action |
|---|---|---|
| Freqtrade unhealthy, HTTP 451 in logs | Binance geo-restriction for your network | Expected on some networks and CI; public data tools still work from permitted networks |
| `db` unhealthy | `.env` missing or the password changed after the volume was created | Recreate the volumes with `down -v` |
| Guard refusal at start | Forbidden setting | Read the message; fix the config |
