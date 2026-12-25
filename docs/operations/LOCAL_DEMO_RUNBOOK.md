# Local demo runbook (owner-led, on the owner's machine)

S6-10 Part A (#92). How the owner starts, shows, halts and stops the platform locally, using only what exists on `main`. **Nothing in this runbook places, amends or cancels an order, on any venue.** The stack runs dry-run only (`dry_run: true`, enforced by the Freqtrade guard), and there is no live venue.

Each step is labelled **VERIFIED** (run on the owner's machine, with the date) or **NOT VERIFIED** (written from the scripts and docs, not yet run end to end). Commands are copied from [LOCAL_STACK_RUNBOOK.md](LOCAL_STACK_RUNBOOK.md) and [RUNBOOK.md](RUNBOOK.md); this file adds the order of the demo and what may be said. It contains no host, key, account id or IP address beyond `127.0.0.1`. Secrets stay in `infra/compose/.env`, which is never shown on screen.

## 1. What must never be shown or said

- **No returns are claimed.** No profit, yield or performance figure is stated or implied, for any strategy or period. Gates G1, G2 and G3 have not been passed; any backtest number is a developer assessment, not a result.
- **Every value carries its label** (A40): `LIVE MARKET DATA` (public prices), `TESTNET`, `SIMULATED` (dry-run) or `UNAVAILABLE`. A value without a label is not shown. "Unavailable" is never replaced by a number.
- **No real money, no live trading.** Say "testnet" or "simulated", never "live trading". The platform never holds or moves anyone's funds (non-custodial, ADR-012).
- **Never on screen:** `infra/compose/.env`, any key or password, a terminal that prints environment variables, the database role passwords, exchange account identifiers.
- If asked about something not built, say it is "not available yet" and name its ticket (section 7).

**Investor wording (demo critical path, section 6), verbatim:**

> "The platform is in development and runs on Binance's test network with test funds. The demo shows real orders on that test network, with the same risk controls that will apply to real money. Real-money trading starts only after a four-week paper-trading run, an independent code review, a penetration test, a legal opinion and the owner's sign-off, and then first on the owner's own account with a small capped amount. Past or simulated results do not predict future returns."

Until the owner authorises testnet order runs (M19 cases, S4-10 and S4-07b runs), leave out the second sentence and say instead: 'Today the demo shows market data, the labels and the risk controls; no order is placed.'

## 2. Start-up

1. Docker Desktop is running. **VERIFIED** (11 Dec 2026: the containers used during batch 10 ran under it).
2. Start the stack and wait for health (LOCAL_STACK_RUNBOOK, "Start and check"). **VERIFIED (11 Dec 2026)**: db, redis, freqtrade, api and risk healthy. If `up` fails with "network ... not found" (a stale network from an earlier session), run `docker compose -f infra/compose/compose.yaml down` (keeps data) and start again:

   ```sh
   docker compose -f infra/compose/compose.yaml up -d --wait --wait-timeout 300
   docker compose -f infra/compose/compose.yaml ps        # every service "healthy"
   ```

3. Whenever `main` has new migrations (and on a fresh volume), run the migrations; on a fresh volume also provision the login roles (RUNBOOK section 6.1). Migrations **VERIFIED (11 Dec 2026)**: the local database went from 0011 to 0016. Then rebuild the API image, or readiness stays 503 with `MigrationsNotAtHeadError`: `docker compose -f infra/compose/compose.yaml up -d --build --wait api` (**VERIFIED (11 Dec 2026)**). Role provisioning: **NOT VERIFIED** (the roles already existed; not re-run):

   ```sh
   uv run alembic -c db/alembic.ini upgrade head              # with DATABASE_URL for trading_owner
   uv run python -m db.roles provision-api-login              # needs API_DB_PASSWORD from infra/compose/.env
   ```

## 3. Environment check (before anyone watches)

1. API health and readiness: `http://127.0.0.1:8000/api/v1/health` answers `ok`; `/api/v1/ready` answers 200 once migrations and the login role exist (503 before). **VERIFIED (11 Dec 2026)**: health `ok`; ready 200 (`database`, `redis`, `migrations` ok) after step 2.3.
2. Freqtrade answers `http://127.0.0.1:8080/api/v1/ping`, and its configuration passed the guard (dry-run only, spot only, BTC/USDT, ETH/USDT and BNB/USDT). **VERIFIED (11 Dec 2026)**: `pong`; the container is healthy, so the guard passed. On some networks Binance answers HTTP 451; public data tools still work (LOCAL_STACK_RUNBOOK, Troubleshooting).
3. The risk service is healthy in `docker compose ps` (internal only, no published port). **VERIFIED (11 Dec 2026).**
4. Candles are loaded: 5m candles for the three pairs from 2022-01-01 to the last complete UTC day (`python -m engine.downloader ... --daily`, TD-29). **VERIFIED** (11 Dec 2026: 519,536 per pair to 2026-12-09 23:55 UTC, counted in the database).
5. The halt state is readable (LOCAL_STACK_RUNBOOK, "Inspect the halt"). **VERIFIED (11 Dec 2026)**: two rows (one account, the platform), both halted:

   ```sh
   docker compose -f infra/compose/compose.yaml exec db \
     psql -U trading_owner -d trading -c "SELECT account_id, halted, level, reason, set_by, set_at FROM halt_state;"
   ```

## 4. Walkthrough

1. Start the dashboard (opt-in profile): `docker compose -f infra/compose/compose.yaml --profile web up -d --build --wait web`. **VERIFIED (11 Dec 2026)**: `/` redirects to `/login` (307) when signed out, `/login` answers 200. Then sign in (password and TOTP): **NOT VERIFIED** (the owner's credentials). Security keys are at `/security-keys` (S2-05b, #221).
2. Overview (S2-10, phone-first): price tiles with `LIVE MARKET DATA`; the portfolio card labelled `TESTNET` or `UNAVAILABLE`; key metrics labelled `SIMULATED`; the HALTED banner whenever a halt is set. Point at the labels; do not read numbers as results. **NOT VERIFIED.**
3. Explain the order path in words, without showing an order: a strategy only emits a signal; the risk service decides every entry (halt, daily loss, capital floor, then the pre-trade checks); with no owner-approved exposure caps, every entry is refused today. **No order is placed in this demo.**

## 5. Halt drill (owner only)

1. Show the platform halted: every row in `halt_state` starts **halted** on a fresh volume (section 3.5), and the Overview shows the HALTED banner. Rows halted: **VERIFIED (11 Dec 2026)**. Banner on screen: **NOT VERIFIED** (needs sign-in).
2. The emergency stop and clear through the API (`POST /api/v1/halt/stop`, `/platform/stop`, `/clear`) need the owner's hardware-key step-up, and there is **no screen for them yet** (S2-05b, #221, added only the keys and the confirmation dialog). Do not demonstrate them by hand-written requests.
3. Local development clear, owner role only (LOCAL_STACK_RUNBOOK, "Clear the halt"). Only `trading_owner` can clear; `trading_app`, `api_app` and `api_login` are refused by the `halt_state_guard` trigger. **NOT VERIFIED**: clearing a halt is the owner's action, so Claude Code did not run it:

   ```sh
   docker compose -f infra/compose/compose.yaml exec db psql -U trading_owner -d trading -c \
     "UPDATE halt_state SET halted = FALSE, level = NULL, reason = 'local dev clear', set_by = 'owner (local)', set_at = now() WHERE account_id IS NULL;"
   ```

   Clearing never starts trading: every entry still needs a risk approval, and the service refuses every entry until the cap values exist.

## 6. Shutdown

```sh
docker compose -f infra/compose/compose.yaml down        # keep data
```

**VERIFIED (11 Dec 2026)** (with `--profile web` when the dashboard was started). Never use `down -v` after a demo: it deletes the candle store (LOCAL_STACK_RUNBOOK, "Stop and reset").

## 7. Not available yet (say so, with the ticket)

| Asked about | Ticket |
|---|---|
| Orders and fills screen | S4-16 (#234) |
| Placing or cancelling orders on the testnet | S4-10 (#68, in review); runs need the owner's authorisation |
| Exchange-side stops on every entry | S4-11 (#69) |
| Exposure caps and approvals of real entries | S4-04 Part B (#62) |
| Reconciliation | S4-12 (#70) |
| Backtest pages and gate reports | S3-11 (#57) |
| Emergency stop button | S6-05 (#87) |
| Profit split and ledger | S4-13 (#71) |
| Hosted demo | S6-01 to S6-04 |
