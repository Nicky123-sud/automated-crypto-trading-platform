# Secrets management

## 1. Inventory

| Secret | Created by | Stored | Readable by | Never in |
|---|---|---|---|---|
| Exchange master account login and 2FA | Owner | Owner's password manager plus hardware key | Owner | Anywhere digital that Claude can reach |
| Trading sub-account key (production) | Owner, Phase 8 only | AWS Secrets Manager (platform account), pasted directly by the owner | Engine role only; Admin and deploy roles explicitly denied | Git, CI, laptop files, logs, Claude sessions |
| Binance spot **testnet** keys | Owner | Owner's machine environment (shell or `.env`, gitignored); later Secrets Manager | Engine on the owner's machine | Git, GitHub Actions secrets (testnet answers HTTP 451 to runners anyway), logs |
| Watchdog read-only key | Owner, Phase 6 | Secrets Manager (watchdog account) | Watchdog role | Platform account, Git, CI |
| Local stack credentials (database, Freqtrade API) | Generated randomly per environment | `infra/compose/.env` (gitignored; `.env.example` has placeholders only) | Local stack | Git |
| Telegram bot token, SES | Owner, Phase 6 | Secrets Manager | Notifier role | Git, logs |
| Email (S6-18) | None exists: the only sender is a local file. A deployment sends through a role that may only send, from one address, so no sending key is ever made | Nowhere | Nobody | Git, GitHub Actions |
| TOTP seeds | Bootstrap CLI, Phase 2 | Database, encrypted with an environment-held key | API | Logs |
| `PII_KEK` (TD-07) | Owner (base64 of 32 random bytes) | `infra/compose/.env` (gitignored); Secrets Manager or a KMS later (S6, separately approved); an offline backup kept by the owner like `TOTP_KEK` | API and the owner CLI (`bootstrap_owner`), and migration 0009 when it runs | Git, GitHub Actions secrets (CI generates a throwaway key per run), logs, audit rows |
| Per-user data keys (DEKs, TD-07) | API or bootstrap, one per user | Database (`user_data_keys`), only wrapped by `PII_KEK` | Nothing reads them directly; `SECURITY DEFINER` functions return the wrapped form to the API | Logs, exports |
| `RISK_SERVICE_KEY` (TD-17) | Operator, random (at least 32 characters, `secrets.token_urlsafe(32)`); a throwaway per CI run | `infra/compose/.env` (gitignored); Secrets Manager later (S6, separately approved) | The risk service and its callers (the engine's risk client, S4-09) | Git, logs, error bodies, GitHub Actions secrets (CI generates its own) |
| `BACKUP_KEY` (S6-15) | The local tool, on the first `backup` (base64 of 32 random bytes) | `infra/compose/.env` (gitignored); the owner's copy on paper or in a password manager, never in the backup folder | The backup tool on the owner's computer; no container receives it | Git, GitHub Actions secrets (CI creates its own per run), logs, the backup folder |
| `ALERT_TELEGRAM_TOKEN`, `ALERT_TELEGRAM_CHAT_ID` (S6-16, local, optional) | Owner, with Telegram's @BotFather | `infra/compose/.env` (gitignored); empty means the channel is off | The risk service only | Git, CI (tests use invented values and a fake sender), logs, alert rows, chats |
| WebAuthn keys | Each user (primary and backup hardware keys; S2-05) | Physical; the server keeps public keys only | The user; recovery by the owner (RUNBOOK 6.3) | n/a |
| AWS access | GitHub OIDC to a role; no long-lived keys | n/a | CI deploy role | Git, Actions secrets |

## 2. Rules
1. Claude Code never requests, reads, stores, prints or logs production credentials (CLAUDE.md). Testnet keys are used only from the owner's environment, and only the verdict or result is printed.
2. Exchange keys never go into GitHub Actions secrets.
3. Keys accepted only after `tradecore.keycheck` passes: read plus spot trade only; no withdrawal, transfer or margin.
4. `.env`, `*.pem`, `*.key`, `secrets/` and real Freqtrade configs are gitignored. `governance_check.py`, gitleaks and GitHub push protection block commits of secret-like content.
5. If a secret is ever pushed: **revoke it first**, then clean history. In a public repo, rewriting history does not un-publish it.

## 3. Data classification for the public repository

| May be committed | Must stay private |
|---|---|
| Code, migrations, tests with synthetic fixtures, ADRs, docs, Terraform with variables | Tuned strategy parameters, trained models, backtest results with balances, real capital figures (C0), account IDs, IP addresses, hostnames, personal data beyond what is already public (O15) |

Private research data goes to the research store (S3-10, A42), never to Git:
- **Where:** `RESEARCH_STORE` names it, with no default (unset means the store refuses to start): `file:///abs/path` (a local directory, which must be **outside** the repository; the owner backs it up) or `s3://bucket/prefix` (a private bucket: Block Public Access, SSE-S3, versioning, TLS only; `infra/terraform/modules/research-store`, validated and scanned, **never applied** without the owner's spend approval).
- **What:** objects are addressed by SHA-256 and verified on every read; a manifest records the UTC time, the inputs hash and the code commit. PostgreSQL (`research_artifacts`, `research_runs`, migration 0012) holds metadata only: hashes, verdicts and Decimal-string metrics, never a report body or a tuned value.
- **Credentials:** the standard AWS chain on the owner's machine (a named profile). Never in the repository, never in GitHub Actions; CI never reaches AWS (tests use botocore's `Stubber`).
- **Guard:** `governance_check.py` fails on any tracked file under a `results/` or `models/` directory or named `*.params.json`.

## 4. Hardware-key loss and recovery (every user with keys; S2-05, A39)
- Register two hardware keys, a primary and a backup (`POST /api/v1/webauthn/register/...`; the backup needs a step-up with the primary). Keep the backup offline. The response says `backup_registered: false` until there are two.
- The server stores only each key's public key and metadata; the private key never leaves the hardware key, so there is nothing on the server to rotate or leak.
- If one key is lost or suspected cloned: revoke it with the other (step-up, action `webauthn.revoke`), then register a replacement. A sign-count regression is audited and the key stays registered until its owner decides.
- If every key is lost: the owner runs `python -m tradeapi.bootstrap_owner webauthn-reset --email <email>` with the owner database connection ([RUNBOOK](../operations/RUNBOOK.md) 6.3). It revokes all of that user's keys (reason `recovery`) and is audited; the user then registers new keys with a fresh TOTP code. Treat it as an incident if the loss is not explained.
- Before production deployment (S6-02) the owner registers a primary and a backup **physical** key on the deployed origin, performs one step-up with each, and revokes and re-registers one; the result goes in the progress register (A39 item 6).

## 5. Personal-data keys and crypto-shredding (TD-07, A48 condition 9)

| Stage | What happens |
|---|---|
| Creation | A user's DEK is 32 random bytes, made when the user is created (invitation acceptance, owner bootstrap, or migration 0009 for users who already existed). It is wrapped at once with AES-256-GCM under `PII_KEK` (AAD: label, user id, KEK version) and only the wrapped form is stored. Personal fields are sealed under it with the user id and column in the AAD: `users.email`, and `accounts.display_name` under the account owner's DEK. S2-14 exchange keys and any later personal field use the same DEK |
| Use | The API unwraps a DEK in memory for one request (to show a user their email, an account's name to its members, the users list to the platform owner) and never stores, logs or returns it. A key that does not open fails closed: 503 `data_unavailable` and a `pii_integrity_error` log line without any value |
| `PII_KEK` rotation (procedure; the re-wrap command is a follow-up, the `kek_version` column is in place) | 1. Generate the new KEK; 2. with both KEKs, re-wrap every live DEK (unwrap with the old, wrap with the new under the next `kek_version`) in one transaction; 3. verify every user's email opens with the new KEK; 4. switch `PII_KEK`; 5. destroy the old KEK and every copy of it, including the offline backup, only after the backups that hold old-version wrapped keys have expired. Rotate after any suspected exposure |
| Destruction (erasure) | `POST /api/v1/admin/users/{id}/erase` sets the wrapped DEK to NULL with `destroyed_at` in the same transaction as the rest of the erasure. Nothing can open that user's sealed fields again |
| Backup of `PII_KEK` | The owner keeps an offline copy (as for `TOTP_KEK`), never in Git, CI or a cloud drive synced to this machine |
| Recovery limits | A destroyed DEK cannot be recovered by anyone, the owner included: there is no escrow. A lost `PII_KEK` makes every user's email and every owned account's name unreadable; logins still work (they use the email HMAC), but nothing personal can be shown and new accounts cannot be named under existing users' keys until users are re-enrolled. Database backups contain wrapped DEKs until they expire: restoring one brings erased users' keys back, which is why the restore procedure re-applies every erasure from `erasure_ledger` before the service starts ([RUNBOOK](../operations/RUNBOOK.md) 4.1) |

## 5a. Users' exchange keys (S2-14a, testnet only, A46 and A48)

- **What is stored:** one key per account in `exchange_keys` (migration 0010): the API key and secret sealed together with AES-256-GCM under the **account owner's TD-07 data key** (no second master key). The additional authenticated data is the account id, the owner's user id and the purpose `exchange-key`, so a ciphertext copied to another account, owner or purpose does not open. Beside it: the venue (`binance-spot-testnet` only), the last 4 characters of the API key, the permissions as the testnet reported them (no balances) and when they were checked.
- **Who can reach it:** nobody by table grant. Forced RLS on the session account, and only `SECURITY DEFINER` functions for the account's own owner. `GET` shows status only; the secret is never returned. The only clear-text read is `tradeapi.keys.execution.decrypt_for_execution`, for Phase 4's execution client. No route imports it (an import-graph test), and it works only inside the account's own context.
- **Testnet only:** the permission check calls `https://testnet.binance.vision` and nothing else. Every other host, the production host included, is refused in code before a request. A production key is rejected by the testnet and refused as "not a testnet key". **Redirects are never followed** (review of #180): the check's opener refuses every 3xx, so the API-key header, the signed query and anything derived from the secret can only ever reach `testnet.binance.vision`; a redirect reports the key as unreachable and its target is never contacted. The owner supplies no key for this work; tests use generated fake keys and a fake exchange.
- **Refused keys:** withdrawal, margin, missing spot trading, or any entry other than `SPOT` in the account's permission list (futures, options, transfer, leveraged, unknown). The testnet's `/api/v3/account` does not report transfer, futures or options at all, so those are refused only if the list names them. Refusals store nothing and are audited with their reasons, never key material.
- **Step-up without the secret:** the hardware-key step-up binds `{account_id, api_key_hint}`: the account and the API key's last 4 characters, which the owner confirms. Step-up payload hashes are stored and audited, so neither the secret nor any digest of the key is part of one.
- **The screen (S2-14b, `/exchange-key`):** the account's owner types both values into the form. The form is emptied as soon as they are read; they stay in the page's memory only while the confirmation is open, and leave it in one request body. They are never shown again, put in the address or kept in browser storage. The confirmation shows the account and the last 4 characters.
- **Limits:** 5 submissions per account per hour (database counter; the sixth is audited once per hour).
- **Lifecycle:** replacing overwrites the sealed row; deleting removes it and halts the account (L2, persistent); a key that fails to open halts the account and is audited (`account.exchange_key.integrity_failed`). Erasing the owner (TD-07) deletes the keys of every account they own and halts those accounts; destroying their data key already makes every copy unreadable, backups included, and `reapply_erasures()` removes restored rows after a restore. Rotating `PII_KEK` re-wraps data keys only; sealed exchange keys need no change.

## 6. Rotation
- Testnet keys: rotate whenever exposed, and at least every 90 days.
- Production keys (Phase 8+): every 90 days and after any incident, following the key ceremony (S8-02).

### 6.1 `RISK_SERVICE_KEY` (TD-20)
The risk service accepts a **current** key (`RISK_SERVICE_KEY`) and, only during a rotation, a **previous** one (`RISK_SERVICE_KEY_PREVIOUS`). Callers always sign with the current key. A request signed with the previous key is accepted and logged as `approval_previous_key`, with no key material. The previous key must differ from the current one and be at least 32 characters, or the service does not start. The timestamp window, the replay rule and `request_id_reuse` apply to both keys.

Planned rotation (no refused request):
1. **Generate** a new key: `python -c "import secrets; print(secrets.token_urlsafe(32))"`, on the operator's machine, into the secret store (locally: `infra/compose/.env`). Never in Git, chat or a log.
2. **Service first:** deploy the risk service with the new key as `RISK_SERVICE_KEY` and the old one as `RISK_SERVICE_KEY_PREVIOUS`. Check: `/health` is ok, and callers still on the old key are accepted (`approval_previous_key` lines appear; no `approval_unauthenticated` with `bad_signature`).
3. **Callers next:** deploy every caller (the engine's risk client, S4-09) with the new key. Check: `approval_previous_key` lines stop.
4. **Close the overlap:** remove `RISK_SERVICE_KEY_PREVIOUS` and redeploy the service. Check: no `bad_signature` count. The overlap should last minutes, never days.

If a key **leaks**: rotate at once **with no overlap** (skip `RISK_SERVICE_KEY_PREVIOUS`), deploy the service and the callers with the new key, and accept that requests in between are refused. Refusals fail safe: no entry is approved.

Evidence: `uv run python risk/e2e/key_rotation.py` runs steps 1 to 4 against the local stack with two throwaway keys. It passes only if no signed request is refused while the caller's key is valid, and the old key is refused once removed.

### 6.2 Per-account caller keys (TD-33, #261)
Before a second account trades, each caller (one Freqtrade bot per account) gets its own key. The risk service reads a **key map** from the file named by `RISK_SERVICE_KEYS_FILE`: JSON `{"<key id>": {"account_id": "<uuid>", "key": "<secret>", "previous_key": "<secret, during a rotation only>", "enabled": true}}`. The file, every key in it and the key-id-to-account mapping are secrets: kept only in the secret store (locally outside the repository), never in Git, CI, chat or a log. Key ids are 3 to 63 lower-case letters, digits or `-`; one key per account.

- A caller sends `X-Risk-Key-Id`; the signature covers it (`METHOD\nPATH\nTIMESTAMP\nKEY_ID\n` + body). The bot reads `RISK_SERVICE_KEY` (its own key) and `RISK_SERVICE_KEY_ID`.
- The service maps the key id to its account from the file, never from the request, and refuses a body for any other account with 403 `account_mismatch` on `/v1/approvals` and `/v1/halt-check` (nothing decided or recorded). Answers are signed with the caller's own key (F1).
- Once the key map is set, a request without a key id, with an unknown or malformed one, or with a disabled key (`"enabled": false`, how a leaked key is revoked for its account only) is 401 `unauthenticated`. The shared `RISK_SERVICE_KEY` is no longer accepted from callers (no silent fallback); the service still needs it to sign answers to requests it cannot attribute.
- Rotation is per key, as in 6.1: add the new key as `key` and the old one as `previous_key` for that key id, deploy the service, then that account's bot, then remove `previous_key`. **N2: a rotation pauses that account's entries until both sides hold the new key**: a bot still on a key the service no longer accepts, or the other way round, gets 401 or an unverifiable answer, and every entry is refused (fail closed) until both match.
- An invalid file (unreadable, unknown field, a key id or field written twice, a short key, an account named twice, or a secret, current or previous, that appears in more than one entry or equals `RISK_SERVICE_KEY` or `RISK_SERVICE_KEY_PREVIOUS`) stops the service at start; the error never shows a key.
- **Local stack (TD-38 K-3).** Single-key mode needs nothing. Per-account mode is switched on by adding the override file: `docker compose -f infra/compose/compose.yaml -f infra/compose/compose.caller-keys.yaml up -d`, with `RISK_SERVICE_KEYS_FILE` (the map's path on this computer, outside the repository), `RISK_BOT_KEY` (the bot's own `key` from the map) and `RISK_BOT_KEY_ID` in `infra/compose/.env`. The map reaches the risk service only, as a read-only secret file at `/run/secrets/risk_service_keys`; the bot's `RISK_SERVICE_KEY` is replaced by `RISK_BOT_KEY`, so the bot never holds the shared key in this mode. A missing name stops compose before anything starts. Without the override file, `RISK_SERVICE_KEYS_FILE` in `.env` changes nothing (one mode at a time, never half). `.\afrikafx.cmd start` runs single-key mode.
- **Disabled accounts in both modes (TD-38 K-4).** `/v1/approvals` and `/v1/halt-check` read the account's status on every request, with the shared key too (the account named in the body): a disabled or unknown account is 403 `account_disabled`, nothing decided or recorded, even after its halt was cleared; a status that cannot be read is 503 (refuse). Both 403 refusals, `account_mismatch` and `account_disabled`, are counted in `auth_failures` on both endpoints (K-5).

### 6.3 `BACKUP_KEY` (S6-15)
Replace it if `.env` or the key may have been seen by someone else. An old copy opens only with the key it was made with, so a new key starts a new, empty folder:
1. Write the old key down with the date, next to the name of the old folder. Without it the old copies are lost.
2. In `infra/compose/.env`, delete the `BACKUP_KEY` line.
3. Run `.\afrikafx.cmd backup --folder <new empty folder>`. The tool creates and saves a new key; with a folder that already holds backups it refuses.
4. Run `.\afrikafx.cmd restore-check`, and keep a new copy of `.env` as before.
5. If the old key leaked, delete the old copies once the new one is checked: whoever holds the key and a copy can read it. If a copy may have left too, follow [INCIDENT_RESPONSE.md](INCIDENT_RESPONSE.md) 2.6.

### 6.4 `ALERT_TELEGRAM_TOKEN` (S6-16)
Whoever holds the token can read what is sent to the bot and write as it; they reach nothing on the platform. Replace it when it may have been seen:
1. In Telegram, send `/revoke` to @BotFather and choose the bot. The old token stops working at once and a new one is shown.
2. Put the new one in `infra/compose/.env` and run `.\afrikafx.cmd start`. The chat id does not change.

Until step 2, messages fail and are tried again; alerts stay stored and the halts do not depend on this channel.

## 7. Environment separation (issue #32)

Five environments exist, or are planned. Nothing moves from one to the next without the owner approval named here. Every displayed value is labelled live, testnet, simulated (dry-run) or unavailable.

| Environment | Exists? | Exchange access | Credentials | Orders | Approval to use |
|---|---|---|---|---|---|
| **Local development** | Yes | Public data only (`data-api.binance.vision`, `data.binance.vision`, `data-stream.binance.vision`) | `infra/compose/.env` with random local passwords | None. Freqtrade is forced to dry-run by the guard and the `--dry-run` flag | Sprint 1 authorisation (A19) |
| **CI (GitHub Actions)** | Yes | Public data only. The testnet and `api.binance.com` answer HTTP 451 to runners | Throwaway database password in the workflow (`ci-throwaway`); no exchange keys, ever | None | Same |
| **Testnet** (owner's machine) | Yes, for read-only checks | `testnet.binance.vision`, hard-coded in `engine/keycheck` and `spikes/m19` | Owner-created testnet HMAC key, set in the local shell only | Read-only by default. **Any order-placing experiment needs the owner's explicit authorisation for that experiment** (O18, S4-10, S4-11, S4-15) | Per experiment |
| **Paper (cloud dry-run)** | No (Phase 6) | Public data; simulated fills | Secrets Manager in the platform account; OIDC for deploys | Simulated only | Phase 6 approval and spend (P12, S6-01) |
| **Live (small capital)** | No (Phase 8) | Production trading sub-account | Production trade-only key, created and pasted by the owner in the key ceremony (S8-02); IP-locked (NFR-04) | Real | G3 signed, then Phase 8 approval, O3 capital and the live-start record (S8-03). Never automatic |

### Environment variables (names only; values never committed)

| Variable | Used by | Environment |
|---|---|---|
| `DATABASE_URL` | Migrations, database tests, downloader, recorder | Local, CI |
| `REQUIRE_DB` | Makes database tests fail instead of skip | Local, CI |
| `POSTGRES_PASSWORD`, `FREQTRADE_API_USERNAME`, `FREQTRADE_API_PASSWORD`, `FREQTRADE_JWT_SECRET` | Local compose stack (`infra/compose/.env`). Since TD-40 the API also receives the two `FREQTRADE_API_*` values, to read the dry-run bot; `web`, `risk` and `marketfeed` never do | Local |
| `RISK_SERVICE_KEY` | Risk service (verifies) and its callers (sign), TD-17; the service will not start without it | Local, CI (random per run) |
| `MARKET_DB_PASSWORD` | Candle service and recorder only (S3-15): the password of `market_login`, which can add public market data and nothing else | Local |
| `RISK_SERVICE_KEYS_FILE`, `RISK_BOT_KEY`, `RISK_BOT_KEY_ID` | Per-account caller keys (TD-33): the key map file for the risk service only, and the bot's own key and key id; used only with `compose.caller-keys.yaml` (TD-38, section 6.2) | Local; CI throwaway values in the render test |
| `BACKUP_DIR`, `BACKUP_KEY` | The local backup tool only (S6-15): the folder of the encrypted copies and the key that opens them (section 6.3) | Local; CI random per run |
| `ALERT_TELEGRAM_TOKEN`, `ALERT_TELEGRAM_CHAT_ID` | Risk service only: the owner's optional alert channel (S6-16, section 6.4) | Local |
| `BINANCE_TESTNET_API_KEY`, `BINANCE_TESTNET_API_SECRET` | `engine.keycheck`, `spikes/m19 probe` | Testnet, owner's shell only |

### Separation rules
- A testnet host and a production host never appear in the same configuration. The testnet host is a constant in the code and cannot be overridden by configuration.
- Production credentials never exist on a development machine, in CI or in any Claude session.
- `dry_run` stays true in every committed configuration. Live mode needs the S8-03 approval record, which only the owner can merge.
- A new environment variable that holds a secret is added to this table (by name) in the PR that introduces it.
