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

Freqtrade's entrypoint runs `engine/guard/validate_config.py` first. If it prints a refusal, the configuration tried something forbidden (live mode, force entry, position adjustment, a non-spot market, credentials, or a pair other than BTC/USDT or ETH/USDT). Fix the config. **Never** bypass the guard.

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

## The practice account (ADR-017)

The practice account's balance is ours, in PostgreSQL, not the bot's. The bot reports every simulated fill to the risk service, and the `practicefeed` service records prices and equity:

```sh
docker compose -f infra/compose/compose.yaml --profile practice up -d --build
```

It needs `TRADEPLAT_ACCOUNT_ID` in `infra/compose/.env`, starting capital set with the label `simulated`, and the bot's `dry_run_wallet` equal to that capital. **Entries are still refused**: the permission gate has no approved thresholds (#64) and the stop-distance limits have no approved values.

To watch the whole loop work on a throwaway database, with a fake market and no internet (about three minutes):

```sh
DATABASE_URL=<owner url of an empty throwaway database> \
  uv run --locked python risk/e2e/practice_run.py
```

The bot's orders and fills appear on the dashboard's orders page, labelled SIMULATED. When the account is halted, the bot cancels an entry that has not filled; exits and stops stay.

The bot's own trades are kept in the `freqtrade-state` volume, so recreating its container does not lose them. Reset both together (`down -v`): removing only one leaves the bot and the books disagreeing, and the account halts.

If the account halts with "a reported order was refused" and the order is still open, the halt itself makes the bot cancel it: check that it is gone from the orders page, find out why it had no approval, then clear the halt.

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
| `FREQTRADE_DRYRUN_ACCOUNT_ID` | The owner's account id | Portfolio and metrics are `unavailable` for everyone |
| `FREQTRADE_API_USERNAME`, `FREQTRADE_API_PASSWORD` | From `.env`, the bot's own values | Compose refuses to start |
| `TRADING_MODE` | `paper` (compose's own default) | The dashboard shows an unverified environment |

`TRADING_MODE` is only a declaration: `development`, `testnet` or `paper`. `GET /api/v1/environment` checks it against the bot's configuration and answers `unverified` with reasons if they disagree. No value turns on live trading. The API's log line `trading_environment` shows the same answer at start.

## Troubleshooting

| Symptom | Likely cause | Action |
|---|---|---|
| Freqtrade unhealthy, HTTP 451 in logs | Binance geo-restriction for your network | Expected on some networks and CI; public data tools still work from permitted networks |
| `db` unhealthy | `.env` missing or the password changed after the volume was created | Recreate the volumes with `down -v` |
| Guard refusal at start | Forbidden setting | Read the message; fix the config |
