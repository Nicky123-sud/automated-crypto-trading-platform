# Operations runbook

Status: master runbook (issue #32, 3 Dec 2026).

**Nothing is deployed.** Procedures marked **Current** work today on the local dry-run stack. Procedures marked **Planned** give the required steps and safety rules, and name the ticket that builds, completes and drills them. A planned procedure is not usable until its drill is recorded in the progress register.

General rule in any doubt: **halt first**. A halt blocks new entries only. Exits and exchange-side stops continue.

## 1. Start and stop

**Current (local):** [LOCAL_STACK_RUNBOOK.md](LOCAL_STACK_RUNBOOK.md) covers starting, health checks, stopping and resetting.

**Planned (cloud, S6-02):**
1. Deploy only through the owner-approved workflow (OIDC to an AWS role, then SSM), never from a laptop.
2. Start with `halt_state` still halted.
3. Check health: database, Redis, risk service, engine heartbeat, watchdog heartbeat.
4. Reconcile with the exchange.
5. Clear the halt as the Owner (step-up), only after reconciliation is clean.

## 2. Halt, emergency stop and kill switch

**Current (local):** inspect or clear the seeded halt as in LOCAL_STACK_RUNBOOK.md. Local clear is for development only.

**Planned (S4-07, S4-08, S6-05, drilled in S4-15):**

| Situation | Action | Who |
|---|---|---|
| Anything unexplained | Emergency stop in the dashboard or Telegram (L2): new entries blocked, open entry orders cancelled, stops kept | Owner, or the watchdog automatically |
| Equity at or below the floor, or the Owner decides to flatten | L3: halt plus the exit ladder, then the O4 rule | Automatic or Owner |
| The system is unreachable | Cancel open orders in the exchange app. Resting stops stay in force | Owner |
| Clearing a halt | Incident report written, reconciliation clean, then Owner clear with step-up | Owner only |

Drill pass criteria: [ACCEPTANCE_CRITERIA.md](../project/ACCEPTANCE_CRITERIA.md), section 4.

## 3. Incident response
**Current:** [INCIDENT_RESPONSE.md](../security/INCIDENT_RESPONSE.md) covers a secret pushed, a key compromised or a vulnerability reported.

**Planned additions (S6-10):** exchange outage, data-feed failure, reconciliation mismatch (L2), watchdog alarm, failed deploy.

Every incident gets a report in `docs/reports/incidents/`, with the timeline, cause, impact on capital (labelled), fix and prevention.

## 4. Backup and restore
**Current, on the owner's computer (S6-15):** [BACKUP_AND_RECOVERY.md](BACKUP_AND_RECOVERY.md). Its `restore` re-applies erasures by itself (4.1).

**Planned (S6-03):**
- Nightly encrypted database backups to S3, kept 90 days (NFR-07; the period is confirmed after the O22 legal review, because erased users' wrapped keys live in a backup until it expires).
- A restore drill each quarter, and before G3.
- After a restore, run the audit-chain verifier (S2-06, S7-04) and reconcile the ledger to the exchange before clearing any halt.

### 4.1 Re-apply erasures after every restore (Current, TD-07)
A backup taken before an erasure still holds the erased user's wrapped key and email. **Before the API starts** on a restored database, as the database owner (never `api_login`):

```sh
docker compose -f infra/compose/compose.yaml exec -T db psql -U trading_owner -d trading -tAc "SELECT reapply_erasures()"
```

It erases again every user in `erasure_ledger` (which survives in the backup or is restored from the latest one) and prints how many. Then start the API and run the audit-chain verifier (8.1).

## 5. Deployment and rollback
**Client addresses behind a proxy (Current, TD-03).** Set the API's `TRUSTED_PROXIES` to the exact address of each hop that sends `X-Forwarded-For` to it, as CIDRs with zero host bits (`10.231.27.10/32` in compose), never a whole subnet that also carries other traffic. Too wide lets a client forge its address; too narrow puts every user in one shared rate-limit bucket. An invalid value stops the API at start (`TRUSTED_PROXIES` is named, its value is not). The web server overwrites `X-Forwarded-For` with its own TCP peer, so a load balancer in front of it (S6-02) needs `web/forwarded-for.mjs` extended first, or every user shares one bucket. Check after each deploy: two browsers each get their own 20-per-minute auth window.

**Planned (S6-02, S6-10):**
- Images are pinned by digest. A deploy needs the owner's approval in the workflow.
- Roll back by redeploying the previous digest.
- The schema rolls back only through Alembic downgrade, tested in CI. Never edit tables by hand.

## 6. Key rotation
**Current:** testnet keys are rotated by the owner whenever exposed, and at least every 90 days ([SECRETS_MANAGEMENT.md](../security/SECRETS_MANAGEMENT.md), section 5).

### 6.0 Risk service key, `RISK_SERVICE_KEY` (Current, TD-20)
Follow [SECRETS_MANAGEMENT.md](../security/SECRETS_MANAGEMENT.md) section 6.1: new key, service with new current and old previous, callers, then remove the previous key. On a leak, rotate at once with no overlap. Verify locally with `uv run python risk/e2e/key_rotation.py` (throwaway keys; it prints only statuses and PASS or FAIL).

**Per-account keys (TD-33).** With `RISK_SERVICE_KEYS_FILE` set, rotate one account's key at a time as in SECRETS_MANAGEMENT 6.2 (new `key`, old as `previous_key`, service first, then that account's bot, then remove `previous_key`). That account's entries pause until both sides hold the new key (N2); other accounts are unaffected. To revoke a leaked key, set its `"enabled": false` and **restart the risk service**: the key map is read only at start, so an edited file changes nothing until then. Only that account is refused. Disabling the account in the platform needs no restart: the service reads the status on every request and refuses it with 403 `account_disabled`, even if the account's halt was cleared; since TD-38 (K-4) this holds in single-key mode too. To run the local stack with per-account keys, add `-f infra/compose/compose.caller-keys.yaml` to every `docker compose` command and set `RISK_SERVICE_KEYS_FILE`, `RISK_BOT_KEY` and `RISK_BOT_KEY_ID` in `infra/compose/.env` (SECRETS_MANAGEMENT 6.2); without that file the stack stays in single-key mode. A bot that logs `risk_answer_unverified` may simply hold a refused key: a 401 is signed with the shared key, which the bot does not hold.

### 6.1 Database login role for the API (Current, S2-02)

The API connects as `api_login`: LOGIN, NOBYPASSRLS, and a member of `api_app`. No migration creates it, so no password is ever in the repository. The operator creates it once, and the same command rotates its password.

1. Run the migrations with the owner connection: `uv run alembic -c db/alembic.ini upgrade head`.
2. Choose a random, URL-safe password of 16 to 128 characters, for example `python3 -c "import secrets; print(secrets.token_urlsafe(24))"`. Put it in `API_DB_PASSWORD` in `infra/compose/.env`, which is gitignored.
3. Provision the role with the owner connection:
   ```sh
   set -a; . infra/compose/.env; set +a
   export DATABASE_URL=postgresql+psycopg://trading_owner:${POSTGRES_PASSWORD}@127.0.0.1:5432/trading
   uv run python -m db.roles provision-api-login      # prints "api_login created" or "api_login updated"
   uv run python -m db.roles provision-risk-login     # S4-02: risk_login, password in RISK_DB_PASSWORD
   uv run python -m db.roles provision-feed-login     # TD-42: feed_login, password in FEED_DB_PASSWORD
   uv run python -m db.roles provision-market-login   # S3-15: market_login, password in MARKET_DB_PASSWORD
   ```
   - The command never prints the password, and it sends the server only a SCRAM-SHA-256 verifier.
   - It exits 2 if `API_DB_PASSWORD` or `DATABASE_URL` is missing or invalid, naming only the variable.
   - It exits 3 if the migrations have not run yet.
4. Restart the API: `docker compose -f infra/compose/compose.yaml up -d api`. `/api/v1/ready` returns 200 once the role exists.

**Rotation:** change `API_DB_PASSWORD`, then repeat steps 3 and 4.

**After an Alembic downgrade below 0002** (which drops `api_app`), repeat step 3 after upgrading again so that `api_login` rejoins `api_app`.

### 6.2 Platform owner: bootstrap and reset (Current, S2-03, TD-03)

**Create the owner (once).** It needs the migrations at head and the same `TOTP_KEK` and `AUTH_HMAC_KEY` the API uses:

```sh
set -a; . infra/compose/.env; set +a
export DATABASE_URL=postgresql+psycopg://trading_owner:${POSTGRES_PASSWORD}@127.0.0.1:5432/trading
uv run python -m tradeapi.bootstrap_owner --email you@example.com
```

- The password is read with `getpass`, twice, never from an argument or environment variable; at least 12 characters.
- It creates the user (`platform_role = owner`), an `account_owner` membership on the `owner` account and an encrypted TOTP secret, and writes `auth.bootstrap` to the audit log.
- It prints the `otpauth://` URI once. Add it to an authenticator app straight away; it is not shown again and is never logged.
- Exit codes: 2 bad settings, bad input or an unreachable database (names only, never values); 3 not migrated; 4 an owner already exists.

**Reset.** There is no account lockout since TD-03 (8 Dec 2026): failed attempts only add a delay (`Retry-After`, at most 1 hour for one address, at most 60 seconds from failures elsewhere, none for a browser with the device cookie). Wait it out, or sign in from the browser you normally use. If the owner has lost the authenticator or suspects the password:

```sh
uv run python -m tradeapi.bootstrap_owner --email you@example.com --reset
```

It replaces the password and the TOTP secret, revokes every session and device cookie of the owner and clears their failed-login history. Add the new URI to the authenticator and delete the old entry.

**Rotating the auth secrets.** Changing `AUTH_HMAC_KEY` discards the throttle history, the rate-limit counters and every device cookie (harmless: users wait out nothing and get a new device cookie at their next full login). Changing `TOTP_KEK` makes every stored TOTP secret unreadable: run `--reset` straight afterwards. Both live only in `infra/compose/.env` (gitignored) for now, and in Secrets Manager later (S6-02).

**Planned:**
- The production key ceremony (S8-02), for an owner-only key: create the new key, run the key checker, store it in Secrets Manager, revoke the old key.
- The watchdog read-only key (S6-06).

### 6.2a Recording the verdict of a strategy test (S4-28)
The strategy test itself writes a private report and a row in `research_runs`. For the permission gate its verdict has to be recorded, once per run, a `fail` as well as a `pass`:

```sh
# once, with the owner database connection and VERDICT_DB_PASSWORD set
uv run python -m db.roles provision-verdict-login
# after each walk-forward, with the run id it printed
DATABASE_URL=<research connection> VERDICT_DATABASE_URL=<verdict_login connection> \
    RESEARCH_STORE=file:///<private store> uv run python -m backtest.g2_record --run <run id>
```

It prints each pair with `pass` or `fail` and the record's id and hash. A record permits nothing: a pass counts only once the owner approves a configuration that names it. No service holds the verdict password; keep it out of `infra/compose/.env`.

A pass counts only for exactly the code that was tested. So:
- **After any update of the files, restart the bot** (`docker compose -f infra/compose/compose.yaml restart freqtrade`). Until then its entries are refused with `strategy_approved_input_unavailable`, or with `strategy_no_g2_pass` if the strategy code itself changed. Its open positions keep their stops and are still closed.
- A change to the strategy's file, to `engine/strategy`, to `libs/tradecore/src/tradecore` or to the Freqtrade image ends the pass: the strategy test has to run again. **A stray file in one of these folders does the same**, a backup copy or an editor's leftover for example. Remove it and the pass counts again.

### 6.3 Hardware keys: loss and recovery (Current, S2-05)
One key lost: sign in, revoke it with the other key (`POST /api/v1/webauthn/credentials/{id}/revoke` with a step-up), then register a replacement (fresh TOTP code plus a step-up with the remaining key).

Every key lost (the API refuses to revoke the last one): from the repository root, with the owner database connection (never `api_login`):

```sh
DATABASE_URL=postgresql+psycopg://<owner>:<password>@<host>:5432/<db> \
    uv run python -m tradeapi.bootstrap_owner webauthn-reset --email <email>
```

It prints only the number of keys revoked, revokes every active key of that user with reason `recovery`, and writes `auth.webauthn.recovery_reset` to the audit chain. The user then registers new keys with a fresh TOTP code. If the loss is not explained, follow section 3. Exit codes: 0 done; 2 bad input, unknown email or no connection; 3 not migrated.

## 7. Monitoring and alerts
**Current:** CI status on GitHub; the recorder and evidence workflow summaries.

**Planned (S6-04):**
- Heartbeats from the engine, risk service and watchdog.
- Alerts to Telegram and email within 60 s, with escalation if unacknowledged.
- Alarms on stale data, reconciliation mismatch, daily-loss L1, halts, and backup failure.

## 8. Routine operations
**Planned:**
- Daily review in small live (S8-04).
- Monthly report (S7-05).
- Freqtrade upgrade: rerun the M18 trace (`spikes/m18/trace_entry_paths.py`). It must pass before an upgrade merges (ADR-009).

### 8.1 Verify the audit chain (Current, S2-06)
Run as the database owner (a role that bypasses row-level security; never `api_login`), for example after an incident, before an external review, or after a restore:

```sh
DATABASE_URL=postgresql+psycopg://<owner>:<password>@<host>:5432/<db>     uv run python -m tradeapi.audit.verify
```

- Exit 0, `audit chain intact: N rows`: every row links to the previous one and the head matches.
- Exit 1, `audit chain broken at chain_seq S: <reason>`: `edited` (row content changed), `missing` (a row was deleted), `reordered` (the row no longer follows its predecessor, or the row before it was rewritten with a new hash), `head_mismatch` (the last row was deleted or the head was changed). Treat it as a security incident (section 3): halt, keep the database as found, and record the output. The verifier never prints `details`.
- Exit 2: no `DATABASE_URL`, cannot connect, not migrated, or the role cannot see every row.

Limit: a superuser who rewrites the whole chain and the head is not detected until the head hash is anchored outside the database (S7-04).

### 8.2 Invite a user, disable a user or an account (Current, S2-13)

In the dashboard: **Open admin view** (authenticator code), then **Users and invitations**. Create the link, copy it before you leave the page, and send it yourself. The same page disables, enables and erases a user. Each change needs your security key and its typed phrase. Disabling an account and granting a viewer have no screen yet; use the API below.
Through the API, as the platform owner in the admin context (`POST /api/v1/auth/context` with a TOTP code), with a registered hardware key; every call below needs a step-up (`POST /api/v1/owner/challenge` with the same `action` and `payload`, then the typed phrase):

| Task | Call | Step-up action and phrase |
|---|---|---|
| Invite | `POST /api/v1/platform/invitations` `{"payload": {"email", "account_display_name"}, "step_up": ...}` | `platform.invite`, `INVITE` |
| List open invitations | `GET /api/v1/platform/invitations` | none |
| Withdraw an invitation | `POST /api/v1/platform/invitations/{id}/withdraw` `{"payload": {"invitation_id"}}` | `platform.invitation.withdraw`, `WITHDRAW INVITATION` |
| List users (status only) | `GET /api/v1/platform/users` | none |
| Disable or enable a user | `PATCH /api/v1/platform/users/{id}` `{"payload": {"user_id", "disabled"}}` | `platform.user.disable` / `.enable`, `DISABLE USER` / `ENABLE USER` |
| Password-reset link | `POST /api/v1/platform/users/{id}/password-reset` `{"payload": {"user_id"}}` | `platform.user.password_reset`, `RESET PASSWORD` |
| New-authenticator link | `POST /api/v1/platform/users/{id}/authenticator-reset` `{"payload": {"user_id"}}` | `platform.user.totp_reset`, `RESET AUTHENTICATOR` |
| List accounts (no amounts) | `GET /api/v1/platform/accounts`; page **Accounts** in the admin view | none |
| Disable or enable an account (page **Accounts**: **Switch off**, **Switch on**) | `PATCH /api/v1/platform/accounts/{id}` `{"payload": {"account_id", "status"}}` | `platform.account.disable` / `.enable`, `DISABLE ACCOUNT` / `ENABLE ACCOUNT` |

- The invitation answer holds the token **once**. Send the link (`accept_path`, a `#token=` fragment) to the person yourself over a private channel; it expires after 72 hours and works once. If it leaks before use, withdraw it at once on **Users and invitations** (**Open invitations**, **Withdraw**, phrase `WITHDRAW INVITATION`) and invite again. The old link then stops working. If the list no longer shows it, it was used: disable that user.
- The invited person accepts with the token, their email and a password, scans the TOTP URI, signs in, and registers a hardware key. Their new account starts **halted**; clearing it is the owner's decision and needs the halt-clearing procedure (section 2), not this one.
- Disabling a user ends their sessions and device cookies at once. Disabling an account halts it; enabling it again leaves it halted.
- **What switching an account off does to open positions:** nothing is sold. New entries are refused, and an unfilled entry order is cancelled at the bot's next check. A running bot keeps its positions and stops and can still sell by its strategy. A bot that starts again while the account is off gets no approved configuration, so only the stops still sell. The monitor sends no alert about the account. If you want the positions closed, see to that first.
- **Forgotten password:** first make sure the request is really from that person (call them). Then **Users and invitations**, **Reset password** beside the user. Copy the link and send it privately. It works once, for 24 hours, and only with their email and their own authenticator code. A person who also lost their authenticator cannot use it: see the next point. Your own password is reset with `bootstrap_owner --reset` instead.
- **Forgotten password by email (S6-18).** Off. To try it on your own computer, add these two lines to `infra/compose/.env` and start the platform again (it needs `API_ENV=local`):
  ```
  API_MAIL_MODE=mailbox
  API_PUBLIC_ORIGIN=http://localhost:3000
  ```
  The sign-in page then shows **Forgot password?**. No email leaves the computer: each one is a line in a file inside the API's container, which `docker compose -f infra/compose/compose.yaml exec api cat /tmp/mailbox.jsonl` prints. The file holds working links and is gone when the container is made anew. Remove the two lines to switch it off. Requests that wait when the API stops are lost; the person asks again. The alert `email_failed` means that the last email could not be sent: make the link yourself, as above. It ends with the next email that gets through. Sending real email needs your approval of the service, its cost and the package it needs, and a sender for it, which is not built.
- **Lost authenticator (TD-70).** A new authenticator is the most powerful thing you can hand out, above all for a login without a security key. Before you make the link:
  1. Speak to the person, by phone or face to face, on a number or in a way you **already** had. Never use a number or address given in the request, and never act on an email or a message alone.
  2. Ask why, and whether their phone was stolen. If it was, disable the user first; enable them again when you have spoken to them.
  3. If they also lost their security key, remove it first with `bootstrap_owner webauthn-reset --email` on your computer. The link needs the key as long as one is registered.

  Then **Users and invitations**, **New authenticator** beside the user. Send the link privately. It works once, for 1 hour, with their email, their password and their own security key if they have one. The old app works until they type a code from the new one. If they forgot the password as well, wait 24 hours between the two links: the API refuses to make the second one earlier. Afterwards ask them to register a security key if they have none. Your own authenticator is replaced with `bootstrap_owner --reset` instead.
- Account owners give and end read-only access themselves, in the dashboard under **Settings > Read-only access** (TD-68), or through the API (`POST /api/v1/accounts/{id}/viewers`, step-up `account.viewer.grant` / `.revoke`); the answer is always 202 `request_recorded` (it never says whether the email is registered; the audit row has the outcome), at most 10 attempts per hour per account owner.

### 8.3 Erase a user's personal data (Current, TD-07)
In the dashboard: **Users and invitations**, then **Erase** beside the user. The page shows the reference once; record it as in step 3. Through the API, as the platform owner in the admin context, with a registered hardware key:

1. Ask for a step-up challenge: `POST /api/v1/owner/challenge` with `{"action": "user.erase", "payload": {"user_id": "<id>"}}`; the phrase is `ERASE USER`.
2. `POST /api/v1/admin/users/<id>/erase` with `{"payload": {"user_id": "<id>"}, "step_up": {...}}` and an `Idempotency-Key: <new UUID>` header. Keep the UUID: sending the same request again returns the same `erasure_ref`.
3. The answer holds `erasure_ref` and `erased_at`. Record the reference (not the person's email) wherever the request came from.

Erasure is irreversible. It disables the user, ends their sessions, deletes their TOTP secret and hardware keys, and destroys their data key. Their orders, ledger, risk events and audit rows stay, with the user id only. Accounts they owned keep running and read "Erased account". The actor cannot erase themself, and the last platform owner cannot be erased.

### 8.4 Upgrading to migration 0009 (once, TD-07)
Before `alembic upgrade head` reaches 0009 on a database with users: add `PII_KEK` to `infra/compose/.env` (generation command in `.env.example`), back it up offline, and run the migration with `PII_KEK` and `AUTH_HMAC_KEY` exported (`set -a; . infra/compose/.env; set +a`). The migration encrypts every existing email and owned account name in place and aborts, changing nothing, if a key is missing. Then restart the API (it refuses to start without `PII_KEK`).

### 8.5 Stored market data: start, stop and gap repair (Current, S3-15)
Two opt-in services keep public market data: `candles` (closed candles of all six timeframes, every minute) and `recorder` (order books every 5 seconds, all trades). They use no exchange key, and neither can trade. **Practice entries need `candles`:** the permission gate measures volatility from them (S4-28) and refuses the entry when they are not current. Nothing that trades reads what `recorder` stores.

- **On:** `.\afrikafx.cmd market-data`. It is remembered: `start` brings them back. **Off:** `.\afrikafx.cmd market-data --off`. What is recorded stays.
- **State:** `.\afrikafx.cmd status` has a `Market data` line; then `logs candles` and `logs recorder`.
- **Gap repair is automatic.** On start and once a day the whole stored history is checked. Missing candles are read again from Binance. An empty database gets the last 30 days; load older history with `python -m engine.downloader`, and the service checks that too.
- **Is it current?** The System Health page says so for each pair and series, at the latest 5 minutes after a service stopped, together with what is still missing (TD-66).
- **What stays missing** is in `market_data_gaps` with an empty `closed_at`: a candle the exchange never had (looked for again every day), and order books or trades from a time when the recorder was away. Those cannot be read again. The trades missing are counted exactly, by their numbers.
- **Is everything there since a given time?** `uv run python -m engine.marketdata.check --since 2026-12-27T12:00:00+00:00` with `DATABASE_URL` set as in 6.1. Exit code 0 means yes.
- **The proof run:** `.\afrikafx.cmd market-data --test-hours 24` breaks both services off for ten minutes half way, and writes a report into `reports/market-data/`.
- **Disk:** nothing is deleted. The rule in `config/market_data.toml` is off until the owner approves both of its values; `python -m engine.marketdata.retention` shows how much space is used and what a rule would delete.

## 9. Handover and maintenance
**Planned (S9-03, O13):**
- Who maintains the system, the patch cadence, exchange maintenance windows, monthly drills, and where every credential lives (names only).
- The owner remains the only authority for live trading and emergency recovery.
