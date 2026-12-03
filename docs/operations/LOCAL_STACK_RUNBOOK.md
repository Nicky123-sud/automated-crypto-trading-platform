# Local stack runbook (dry-run only)

Stack: `infra/compose/compose.yaml`, with TimescaleDB 2.32.2-pg16, Redis 8.12.0 and Freqtrade 2026.11, all pinned by digest and bound to 127.0.0.1. Setup is in [DEVELOPMENT_SETUP.md](../development/DEVELOPMENT_SETUP.md).

## Start and check

```sh
docker compose -f infra/compose/compose.yaml up -d --wait --wait-timeout 300
docker compose -f infra/compose/compose.yaml ps        # every service "healthy"
```

Freqtrade's entrypoint runs `engine/guard/validate_config.py` first. If it prints a refusal, the configuration tried something forbidden (live mode, force entry, position adjustment, a non-spot market, credentials, or a pair other than BTC/USDT or ETH/USDT). Fix the config. **Never** bypass the guard.

## Inspect the halt

```sh
docker compose -f infra/compose/compose.yaml exec db \
  psql -U postgres -c "SELECT halted, level, reason, set_by, set_at FROM halt_state;"
```

The migration seeds the halt as **halted**. That is the intended starting state.

## Clear the halt (local development only)
Locally, only the database superuser (the owner) can clear the halt. `trading_app` is blocked by the `halt_state_guard` trigger. Phase 4 replaces this with the Owner-only API, which needs an incident report.

```sh
docker compose -f infra/compose/compose.yaml exec db psql -U postgres -c \
  "UPDATE halt_state SET halted = FALSE, level = NULL, reason = 'local dev clear', set_by = 'owner (local)', set_at = now();"
```

## Stop and reset

```sh
docker compose -f infra/compose/compose.yaml down        # keep data
docker compose -f infra/compose/compose.yaml down -v     # delete volumes (candles must be re-downloaded)
```

## Troubleshooting

| Symptom | Likely cause | Action |
|---|---|---|
| Freqtrade unhealthy, HTTP 451 in logs | Binance geo-restriction for your network | Expected on some networks and CI; public data tools still work from permitted networks |
| `db` unhealthy | `.env` missing or the password changed after the volume was created | Recreate the volumes with `down -v` |
| Guard refusal at start | Forbidden setting | Read the message; fix the config |
