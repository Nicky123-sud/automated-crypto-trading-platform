# Database architecture

Engine: PostgreSQL 16 with TimescaleDB 2.32.2 (image pinned by digest in `infra/compose/compose.yaml`). Hosting: local now; self-hosted on EC2 in Phase 6 (P16, Provisional). Schema changes happen **only** through Alembic migrations in `db/migrations/versions/`. The URL comes from `DATABASE_URL` only, and each migration runs in one transaction.

## 1. Current schema (migrations 0001 to 0006, built)

| Table | Kind | Key | Notes |
|---|---|---|---|
| `candles` | Hypertable (30-day chunks) | (exchange, symbol, timeframe, open_time) | Timeframes 1m, 5m, 15m, 1h, 4h, 1d (15m and 4h since 0025). NUMERIC(38,18) OHLCV with sanity CHECKs. 3,737,396 rows loaded in CI evidence (S1-08). Shared market data: no `account_id` (ADR-012) |
| `orderbook_snapshots` | Hypertable (1-day) | (exchange, symbol, exchange_ts, last_update_id) | Bids and asks as JSONB; `last_update_id` orders snapshots exactly. Shared |
| `public_trades` | Hypertable (1-day) | (exchange, symbol, trade_id, exchange_ts) | Public trades for slippage calibration. Shared |
| `accounts` | Tenancy unit (0002) | UUID | `display_name`, `status` active or disabled. Migration 0002 creates one account named `owner`. Trigger `account_halt_row` gives every new account a halted row in `halt_state` |
| `users` | Auth (0002) | UUID | `email` unique and lower-case, `password_hash`, `platform_role` owner, admin or none, `disabled_at`. No user row is created by a migration (S2-03 bootstraps the owner) |
| `account_memberships` | Auth (0002) | (account_id, user_id) | `role` account_owner or viewer; at most one account_owner per account |
| `invitations` | Auth (0002) | UUID | `email_hash`, `token_hash` (unique); never the raw email or token (S2-13) |
| `totp_secrets` | Auth (0002) | user_id | `ciphertext`, `nonce`, `key_version`: AES-256-GCM in the application, never plaintext. `last_used_step` (0003): the last accepted TOTP step, so a code is never accepted twice |
| `webauthn_credentials` | Auth (0002; metadata and RLS 0006) | credential_id | `public_key` (COSE; never a private key), `sign_count`, `label` (unique among a user's active keys), `aaguid`, `transports`, backup flags, `last_used_at`, `revoked_at`/`revoked_reason` (`user`, `recovery`); rows are never deleted. Forced RLS on `app.user_id` |
| `webauthn_challenges` | Step-up (0006) | id | Bound to `user_id`, `session_id_hash`, `account_id` (NULL for per-user actions), `purpose`, `action`, `payload_hash`; `challenge` 32 bytes; `expires_at` at most 120 s after creation; `used_at` set once. Forced RLS on `app.user_id`; expired rows are removed by the owner connection (S6 housekeeping) |
| `sessions` | Auth (0002) | id_hash | The session token is never stored, only its SHA-256. `active_account_id` is nullable. `role_context` is `pending_totp`, `viewer` or `admin` (CHECK, 0003; `owner` comes with S2-05) |
| `login_attempts` | Auth (0002) | identity | `email_hash` and `ip_hash`, never a raw email or IP |
| `audit_log` | Append-only, hash-chained (0005) | identity | actor, action, details JSONB; `account_id` (NULL = a platform event) and `actor_user_id` (0002; foreign key to `users` since 0005); `chain_seq`, `prev_hash`, `hash` set by the `audit_chain` trigger (0005) |
| `audit_chain_head` | One row (0005) | id = 1 | `seq` and `hash` of the last chained row; locked `FOR UPDATE` by every insert; no privilege for any application role |
| `risk_events` | Append-only | identity | severity in info, warning, critical; `account_id NOT NULL` (0002) |
| `capital_ledger` | Append-only | identity | Entry types: deposit, withdrawal, realised_pnl, fee, sweep_instruction, sweep_confirmed, reconciliation_adjustment, reversal. NUMERIC amounts; `account_id NOT NULL` (0002) |
| `strategy_configs` | Per account (0014, S3-09a) | UUID; unique (account_id, strategy, version) | Proposed configurations: `pairs` (A30 only), `allocation` (0 < a <= 1), `params` (Decimal strings), `timeframe` (the candle size, 0028; NULL: from before, read as 5m), server-computed `risk_increasing`, `config_hash` (SHA-256 of the canonical content, what an approval binds). Forced RLS; written only by `strategy_config_propose` |
| `config_approvals` | Per account (0014, S3-09a) | UUID; unique config_id; FK (config_id, account_id) | `approved_at`, `effective_at` (24 hours later for a risk increase, at once otherwise; database clock; `strategy_config_approve` decides the increase again at approval against the configuration in force then, the stricter of that and the proposal's flag, and refuses a risk increase while the account or platform is halted), `assertion_hash` (the step-up payload hash), `cancelled_at` (only before `effective_at`), `withdrawn_at` (0028; only while in force), `baseline_config_id` (the configuration in force at approval), `superseded_at` / `superseded_by` (set when a newer approval of the strategy is made while this one is pending; it never takes effect and cannot be approved again; a `risk_events` row each). **In force** has one definition, `strategy_config_in_force(account, strategy, at)` (security invoker): approvals in the order they take effect, each taking over only if not cancelled or superseded, its baseline still in force and, for a delayed increase, still valid (`strategy_config_valid`, kept equal to the API's rules by a parity test); otherwise void, and the previous configuration stays. Read by the approval baseline, the API and the engine loader. Forced RLS; written only by `strategy_config_approve` and `strategy_config_cancel` |
| `halt_state` | One row per account plus one platform row (0002) | unique `account_id` (NULLS NOT DISTINCT) | **Every row is seeded halted.** The platform row (`account_id IS NULL`) is the 0001 row. Trigger `halt_state_guard` refuses a clear by anyone but the table owner |
| `equity_snapshots` | Per account (0015, S4-03) | identity | `kind` (`start_of_day`, at most one per account and UTC day, or `periodic`), `equity` NUMERIC >= 0, `taken_at`, `trading_day` (must be the UTC date of `taken_at`, A44), `source` (testnet or simulated; never live). Forced RLS; `risk_app` inserts |
| `capital_floor_state` | Per account (0015, S4-03) | account_id | `starting_capital` (C0, set once by the platform owner), `label` (testnet or simulated), `floor` (starts at C0 x 0.90; never decreases: trigger), `high_water_equity` (never decreases), `ratchet_enabled` (default false), `ratchet_fraction` (0 < f <= 0.10, A45). No DELETE. Forced RLS; written only by `capital_set_starting`, `capital_set_ratchet` and `capital_observe` |

## 2. Roles, grants and tenant isolation

### 2.1 Roles

| Role | Attributes | Grants | Purpose |
|---|---|---|---|
| `trading_app` | NOLOGIN, NOBYPASSRLS (explicit since 0002) | SELECT, INSERT on market data, `audit_log`, `risk_events`, `capital_ledger`; SELECT on `halt_state`; UPDATE (set only, enforced by the trigger) on `halt_state` columns. Since 0014 (S3-09a): SELECT on `strategy_configs` and `config_approvals` and EXECUTE on `strategy_config_in_force` and `strategy_config_valid` (the engine loader) | Engine-side writers. RLS applies to them: they set `app.account_id` per operation |
| `api_app` | NOLOGIN, NOBYPASSRLS, owns nothing (0002) | Since 0003 (least privilege), narrowed by 0004: SELECT on `account_memberships`, `invitations`, `totp_secrets`, `webauthn_credentials` and `webauthn_challenges` (0006), `sessions`, `login_attempts`, `audit_log`, `accounts`, `halt_state`, `alembic_version`, `candles`; INSERT on `sessions` and `login_attempts`, on `webauthn_credentials` (all columns but the revocation ones) and `webauthn_challenges` (0006); UPDATE only on `sessions.revoked_at`, `totp_secrets.last_used_step`, `webauthn_credentials` (`sign_count`, `last_used_at`, `backup_state`, `revoked_at`, `revoked_reason`) and `webauthn_challenges.used_at` (0006); EXECUTE on `record_auth_event`, and since 0004 on `auth_user_by_email` and `auth_user_by_id`; **no privilege at all on `users`** (0004, S2-04). **No DELETE anywhere, no direct INSERT into `audit_log`, and nothing on `capital_ledger` or `risk_events`**. Later tickets add what they need in their own migrations (S2-05, S2-13). Since 0013 (S4-07a): EXECUTE on `account_emergency_stop`, `platform_emergency_stop` and `platform_clear_halt`, each re-checking the session user and account; still no UPDATE on `halt_state`. Since 0014 (S3-09a): SELECT on `strategy_configs` and `config_approvals` and EXECUTE on `strategy_config_propose`, `_approve` and `_cancel`, and on the readers `strategy_config_in_force` and `strategy_config_valid`; no INSERT, UPDATE or DELETE on either table. Since 0015 (S4-03): SELECT on `equity_snapshots` and `capital_floor_state`; EXECUTE on `capital_set_starting` and `capital_set_ratchet` | The API's privileges |
| `api_login` | LOGIN, NOBYPASSRLS, INHERIT, member of `api_app`; no other rights | Inherited from `api_app` | The role the API connects as. Created outside migrations by `python -m db.roles provision-api-login` ([RUNBOOK](../operations/RUNBOOK.md) section 6.1). Its password comes only from `API_DB_PASSWORD`, and the server receives a SCRAM-SHA-256 verifier, never the plaintext |
| Owner role | Superuser in development; a dedicated owner role in the cloud (S6-02) | Owns every table | Runs migrations; the only role that may clear a halt |
| `risk_app` | NOLOGIN, NOBYPASSRLS (0011, S4-02) | INSERT, SELECT on `risk_approvals` and `risk_events`; SELECT and set-only UPDATE (`halted`, `level`, `reason`, `set_by`, `set_at`) on `halt_state` (the 0002 guard lets only the owner clear); nothing on `capital_ledger`, users, sessions or keys. Since 0013 (S4-07a): EXECUTE on `risk_halt_set` (L1 or L2 for its session account; never lowers, never clears), and the 0011 column UPDATE on `halt_state` is **revoked** (R1), so that function is its only way to change a halt; it keeps SELECT. Since 0015 (S4-03): SELECT, INSERT on `equity_snapshots`, SELECT on `capital_floor_state`, EXECUTE on `capital_observe`. Since 0027 (S4-23): SELECT on `strategy_configs` and `config_approvals`, EXECUTE on `strategy_config_valid` and `strategy_config_in_force` | Risk service |
| `risk_login` | LOGIN, NOBYPASSRLS, INHERIT, member of `risk_app` | Inherited from `risk_app` | The role the risk service connects as. Created outside migrations: `python -m db.roles provision-risk-login` (`RISK_DB_PASSWORD`) |
| `feed_app` | NOLOGIN, NOBYPASSRLS (0029, TD-42) | SELECT on `capital_floor_state`; SELECT, INSERT and UPDATE (`bid`, `marked_at`) on `practice_marks`; INSERT and SELECT (`id`, `account_id`, `kind`, `trading_day`) on `equity_snapshots`; EXECUTE on `practice_lock`, `practice_balances`, `practice_reconcile` and `capital_observe`. Nothing on approvals, orders, fills or halts | The practice feed. RLS applies |
| `feed_login` | LOGIN, NOBYPASSRLS, INHERIT, member of `feed_app` | Inherited from `feed_app` | The role the practice feed connects as: `python -m db.roles provision-feed-login` (`FEED_DB_PASSWORD`) |

### 2.2 Row-level security (ADR-012)

`ENABLE` and `FORCE ROW LEVEL SECURITY` are on every table with an account column. The policies read transaction settings through three SQL helpers, and all of them **fail closed**: an unset or empty setting becomes NULL, so no row matches and no write passes. A malformed UUID raises an error.

| Setting (per transaction) | Helper | Meaning |
|---|---|---|
| `app.account_id` | `app_account_id()` | The account the transaction acts for |
| `app.user_id` | `app_user_id()` | The signed-in user (owner decision, 4 Dec 2026) |
| `app.scope = 'platform'` (exact value) | `app_platform_scope()` | Platform rows (`account_id IS NULL`). Who may set it is the API's decision (S2-04); the database only enforces it |

| Table | Read | Write |
|---|---|---|
| `capital_ledger`, `risk_events` | `account_id = app_account_id()` | the same (`WITH CHECK`) |
| `audit_log`, `halt_state` | own account rows, plus platform rows when `app.scope = 'platform'` | the same. A transaction may set both, for example to read its account's halt and the platform halt |
| `account_memberships` | `user_id = app_user_id()` **or** `account_id = app_account_id()` (a user lists their memberships before choosing an account) | only `account_id = app_account_id()` |
| `sessions` | `user_id = app_user_id()`, **or** `id_hash` equal to `app.session_hash` (0003, #115: a cookie finds exactly its own row) | insert: `user_id = app_user_id()`; update: the same, or the row matching `app.session_hash` (only `revoked_at` is granted) |

The other auth tables (`users`, `invitations`, `totp_secrets`, `login_attempts`) are not account-scoped, because a user can belong to several accounts. Grants protect them. Since 0006 the two WebAuthn tables are per user: forced RLS shows only the rows of the user in `app.user_id`.

**Auth audit (0003).** Login events happen before an account is chosen, so they are platform rows. `api_app` cannot INSERT into `audit_log`. It calls `record_auth_event(actor_user_id, action, details)`, a SECURITY DEFINER function owned by the table owner with `search_path = pg_catalog, public`. It accepts only `auth.*` actions (at most 64 characters), always writes `account_id NULL` and `actor = 'api'`, sets `app.scope` for its own insert and restores the caller's value. EXECUTE is revoked from PUBLIC and granted to `api_app` only. So the API never sets `app.scope = 'platform'` itself before S2-04 decides who may.

**Hash-chained audit log (0005, S2-06).** A BEFORE INSERT trigger, `audit_chain` (SECURITY DEFINER, `search_path = pg_catalog, public`), chains every writer: it locks the one row of `audit_chain_head` `FOR UPDATE` (held until commit, so concurrent inserts are serialised and the chain stays linear; identity order is not commit order, so `id` is not used), sets `chain_seq = head.seq + 1`, `prev_hash = head.hash` and `hash = sha256(prev_hash || convert_to(audit_canonical(row), 'UTF8'))`, and moves the head. The first `prev_hash` is 32 zero bytes. `audit_canonical` renders `chain_seq, id, occurred_at (UTC, microseconds), actor, action, actor_user_id, account_id, details` as a JSON array. The trigger refuses a supplied `chain_seq`, `prev_hash` or `hash`, and any non-integer JSON number in `details` (money goes in as strings). The upgrade chained existing rows in `id` order under an ACCESS EXCLUSIVE lock and wrote an `audit.chain.genesis` row with the backfilled count; it aborts, changing nothing, if any `actor_user_id` matches no user. **Limits:** rows written before 0005 are attested from the migration onward; a superuser who rewrites the whole chain and the head is not detected by the walk alone. **Anchors (S7-04 Part A):** `python -m tradeapi.audit.anchor --out <file>` verifies the chain (against the file's earlier anchors too) and the head in one REPEATABLE READ snapshot, then appends one line `{utc_date, chain_seq, head_hash_hex}` to a file outside any git work tree; it never rewrites a line and never reads `details`. `python -m tradeapi.audit.verify --anchors <file>` then also requires the row at each anchored `chain_seq` to carry that hash (`anchor_mismatch`) and the chain to reach it (`anchor_beyond_head`); a malformed or empty anchor file exits 2. Without `--anchors` the verifier is unchanged. The tamper drill (`db/tests/test_audit_anchor_drill.py`) edits a row, recomputes every later hash and the head, and shows plain verify intact while `--anchors` reports the mismatch. **Residual risk:** a local anchor file is not write-once; the nightly job and the Object Lock bucket are S7-04 Part B (A42 approval for the bucket). **Contention (TD-06):** the head lock is held until commit, so writers put the audit row last and set `lock_timeout` (2 s in `tradeapi.auth.audit.record`); a writer that cannot get the head fails with 55P03 and rolls back rather than waiting. The verifier is `python -m tradeapi.audit.verify` ([RUNBOOK](../operations/RUNBOOK.md) section 8.1).

**Users lookup (0004, S2-04).** `users` has no RLS, so `api_app` no longer reads it directly. `auth_user_by_email(email)` returns at most `(id, password_hash, platform_role, disabled)` and is used only by `POST /auth/login`. `auth_user_by_id(user_id)` returns at most `(id, email, platform_role, disabled)`, never the hash, and only when `user_id = app_user_id()`. Foreign keys to `users` are checked as the table owner, so inserts into `sessions` still work. **Who sets `app.scope` (S2-04):** only `tradeapi.db.platform_tx`, for routes declared `platform_admin` or `platform_owner` in the admin context; `account_tx` sets `app.account_id` for `account_*` routes; no handler sets either itself.

```mermaid
flowchart LR
  API[API request] -->|connects as| L[api_login]
  L -->|member of| R[api_app: NOBYPASSRLS]
  R -->|SET LOCAL app.account_id, app.user_id, app.scope| P{RLS policies}
  P -->|account_id = app.account_id| A[(per-account rows)]
  P -->|account_id IS NULL and scope = platform| PF[(platform rows)]
  P -->|setting missing| N[no rows, no writes]
```

### 2.3 Halt guard

Since 0002, `halt_state_guard` is an allow-list. A change of `halted` from true to false raises unless `current_user` is the role that owns `halt_state`. This refuses `trading_app`, `api_app`, `api_login` and any role added later, even one that has been granted UPDATE.

**Tested in CI (`database` job):**
- `db/tests/test_migrations.py`:
  - upgrade, downgrade and upgrade;
  - the downgrade restores the 0001 shape exactly (columns, constraints, indexes, triggers, grants, RLS, policies and functions are compared);
  - the backfill and the platform halt row;
  - 0001 and 0002 are byte-for-byte unchanged, and 0003's downgrade restores the 0002 shape exactly;
  - the S1-05 grants and guard.
- `db/tests/test_isolation.py`:
  - per-table cross-account isolation (read, insert, update, delete, move) with a full-privilege probe role, so a pass reflects the policies, not missing grants;
  - the platform and user scopes;
  - every denied `api_app` grant;
  - the guard for `trading_app`, `api_app`, `api_login` and the probe;
  - the new-account trigger;
  - `api_login` logging in, surviving a downgrade and upgrade, and being re-provisioned;
  - a **meta-test** that fails if any table with an `account_id` or `*_account_id` column lacks forced RLS and a policy;
  - (0003) a session hash shows exactly its own row, a wrong or missing hash shows nothing, only `revoked_at` is updatable, every narrowed grant is a permission error, and `record_auth_event` refuses other actions and other roles.
- The `quality` job's API step (S2-03): the auth flow end to end as `api_login`, against TimescaleDB and Redis.
- The `stack` job: the halt survives a database restart, and the API reaches `/ready` 200 as `api_login`.

## 3. Planned migrations

| Migration | Phase / issue | Adds |
|---|---|---|
| 0002 | S2-02 (built) | See sections 1 and 2 |
| 0003 | S2-03 (built) | Session lookup by hash, `record_auth_event`, `last_used_step`, `role_context` CHECK, narrowed `api_app` grants |
| 0004 | S2-04 (built) | `REVOKE SELECT ON users FROM api_app`; `auth_user_by_email` (login) and `auth_user_by_id` (signed-in user only, no `password_hash`), SECURITY DEFINER, `search_path = pg_catalog, public`, EXECUTE for `api_app` only. 0003 is frozen by hash; the downgrade restores the 0003 shape exactly |
| 0005 | S2-06 (built) | Hash chain: `chain_seq`, `prev_hash`, `hash`, `audit_canonical`, `audit_chain` trigger, `audit_chain_head`, backfill plus genesis row; FK on `actor_user_id`; `record_auth_event` refuses an actor other than `app.user_id`. 0004 is frozen by hash; the downgrade restores the 0004 shape and drops the chain data |
| 0006 | S2-05 (built) | WebAuthn: credential metadata, revocation, forced RLS on `app.user_id`; `webauthn_challenges`; narrowed `api_app` grants. Aborts if `webauthn_credentials` has rows; 0005 is frozen by hash; the downgrade restores the 0005 shape and the 0003 grants exactly |
| 0014 | S3-09a (built; revises 0013) | `strategy_configs`, `config_approvals`, `strategy_config_*` functions (approval revalidated against the configuration in force, `strategy_config_increases`; pending approvals superseded by a newer one; `strategy_config_in_force` replaces "latest effective_at wins"); SELECT for `api_app` and `trading_app`. Research runs are S3-10's `research_runs` (0012) |
| 0015 | S4-03 (built; revises 0014) | `equity_snapshots` (start of the UTC day, at most one per day, and periodic; `source` testnet or simulated), `capital_floor_state` (C0 set once, floor never decreases: `capital_floor_guard` trigger, no DELETE), `capital_set_starting` and `capital_set_ratchet` (`api_app`, platform owner, audited), `capital_observe` (`risk_app`, session account only); forced RLS on both tables |
| 0016 | S4-05 (built; revises 0015) | `daily_loss_pauses` (per account and UTC day; reason `daily_loss_limit` or `equity_unknown`; `limit_fraction` at most 0.02 by check; forced RLS; no direct writes), `daily_loss_pause_set` and `daily_loss_pause_expire` (`risk_app`, session account only; risk events and audit rows; expiry by the database clock, earlier days only); `equity_snapshots.lateness` (start-of-day rows only). `risk_app`: SELECT on `daily_loss_pauses` |
| 0017 | S4-10 (built; revises 0016) | `orders` (one row per deterministic client order id per account; venue `binance-spot-testnet` only; A30 pairs; spot sides and types), `order_transitions` (every state change, timestamped by the database clock; append-only by trigger) and `fills` (unique per order and trade id). All three have forced RLS and no direct writes. `order_create`, `order_transition` and `fill_record` are for `trading_app` and the session account only: the state machine is enforced, a client id is never reused for a different order, the exchange order id never changes, and fills never exceed the quantity. `trading_app`: SELECT on all three |
| 0018 | S4-16 Part A (built; revises 0017) | `api_app` SELECT on `orders` and `fills` (read API, under RLS) |
| 0019 | S4-12 Part A (revises 0018) | `reconciliation_runs` (per account; trigger start, timer or fill; source testnet or simulated; outcome clean, explained, unexplained or stale; differences; confirmed balances and `fills_through` (the highest fill id counted), both NULL when stale; append-only; forced RLS), `reconciliation_record` (SECURITY DEFINER, session account only; `unexplained` raises L2 through `halt_apply` and a critical `risk_events` row in the same transaction; `stale` a warning), `v_order_trace` (`security_invoker`: a definer view would run as the superuser migration role and bypass RLS; granted to no application role yet). `trading_app` reads and records runs; `risk_app` reads them |
| 0020 | TD-35 (revises 0019) | `api_app` reads only the served columns of `orders` and `fills` (column-level SELECT) |
| 0021 | S4-06 Part A (revises 0020) | `not_trading_because()` (SECURITY DEFINER, filtered by `app_account_id()`): the latest permission-gate refusal per strategy and pair of the session's account; `api_app` may execute it and still cannot read `risk_events` |
| 0022 | TD-33 (revises 0021) | `risk_account_active(account)` (SECURITY DEFINER, the session account only): whether the account is active; `risk_app` may execute it and still cannot read `accounts` |
| 0023 | S4-13 Part A (revises 0022) | No new table. `capital_ledger`: one row per account, type and reference (unique partial index, so a rerun posts nothing twice), and a restrictive policy so `trading_app` can never insert `sweep_confirmed`. `sweep_confirm()` (SECURITY DEFINER: the session's user, account owner only, latest instruction only, once, audited) and `sweep_instructions()` (the session account only); `api_app` may execute both and still cannot read `capital_ledger` |
| 0024 | S4-20, S4-21 (revises 0023) | `practice_fills` (append-only, forced RLS, written only by `practice_fill_record`) and `practice_marks` (last bid per pair), with `practice_balances` and `practice_reconcile`; `risk_app` only, practice accounts only (ADR-017). Also corrects the 0011 check that refused every approval row without reasons |
| 0026 | S4-22 (revises 0024) | `practice_orders` (forced RLS, written only by `practice_order_record` and `practice_orders_close`): the simulated orders, each once; `practice_order_lists` (the time of the bot's last list); and a trigger on `practice_fills` that halts the account when an entry recorded cancelled fills after all. `risk_app` reads it; `api_app` reads named columns of it and of `practice_fills`, never an approval id |
| 0025 | S3-14 (revises 0026) | `candles.timeframe` also allows `15m` and `4h`. The downgrade refuses while such rows exist |
| 0027 | S4-23 (revises 0025) | Grants only: `risk_app` may SELECT `strategy_configs` and `config_approvals` (row-level security keeps it to its session account) and EXECUTE `strategy_config_valid` and `strategy_config_in_force`, so the risk service can hand the bot its approved configuration (ADR-018) |
| 0028 | TD-48, TD-49 (revises 0027) | `config_approvals`: `withdrawn_at`, `withdrawn_by`, `withdrawal_assertion_hash`; `strategy_config_withdraw` (`api_app`, account owner only): ends the configuration in force at once, cancels a pending approval of the strategy, writes a `risk_events` row. `strategy_config_in_force` then answers cash; nothing older returns. `strategy_configs.timeframe`: one of 5m, 15m, 1h, 4h, 1d, required by the new `strategy_config_propose`; NULL only for rows from before, read as 5m (`strategy_config_timeframe`). A different size is a risk increase at approval. The downgrade refuses while a configuration is withdrawn or names a size |
| 0029 | TD-42, TD-45 (revises 0028) | `practice_fill_record` also refuses `price_far_from_market` (`practice_price_plausible`: half to twice the latest bid; a tenth to ten times if bid and fill are over 60 seconds apart); `practice_report_seen` (`risk_app`): a list from before a report changes nothing; role `feed_app`; `risk_app` loses INSERT and UPDATE on `practice_marks` |
| 0030 | TD-32 (revises 0029) | `sessions` gains `last_seen_at`, `public_id` and `agent` (a browser and system class, never the raw header); `last_seen_at` is written with the database clock only. `auth_lock_user` (SECURITY DEFINER, `api_app` only) takes the one lock per user that every change of a sign-in takes first. No new table |
| 0031 | TD-31 Part A (revises 0030) | One function, `auth_change_password` (SECURITY DEFINER, the session user only): replaces the password hash and revokes every session and remembered device of that user. No table change |
| 0032 | TD-54 (revises 0031) | `password_resets`: at most one open reset link per user, only the HMAC of its token (forced RLS, platform rows, no grant to any service). `api_app` may execute four functions that make, look up, count a wrong code against, and use a link. A trigger on `users` ends the link when the password changes or the user is disabled or erased |
| 0033 | S4-26 (revises 0032) | `trading_signals` (forced RLS, no table grant to any service): each entry signal of a practice account's bot once per configuration version, pair and candle, with what became of it. Written only by `trading_signal_record` (`risk_app`); read only through `trading_signal_page` (`api_app`), which returns no request id, approval id or order reference |
| 0034 | S6-16 Part A (revises 0033) | `bot_heartbeats` (one row per practice account: when its bot was last heard), `monitor_rounds` (one row: the last complete round of the risk service's monitor) and `alerts` (forced RLS; one live row per account and kind, fixed words only). Written only through functions: `bot_heartbeat_record`, `monitor_round_done`, `alert_raise`, `alert_resolve` (`risk_app`) and `alert_acknowledge` (`api_app`, account owner only, audited). `monitor_accounts` gives the risk service the ids of the heard practice accounts, nothing else. `api_app` reads `alerts` without `acknowledged_by` |
| 0035 | S6-16 Part B (revises 0034) | `alerts`: `notices` and `notified_at` (telling an alert again changes its row, never adds one) and the kinds `prices_stale`, `backup_failed`, `disk_low`, `memory_low`. `backup_runs`: one row, the last and the last good backup, written only by the backup tool as the owner. `alerts_due`, `alert_notified` and `monitor_backup` (`risk_app`). The downgrade removes alerts of the new kinds |
| 0036 | TD-60 (revises 0035) | `strategy_config_approve` only: an approval whose transaction began before a withdrawal of the same strategy, and waited for its lock, records nothing and answers `superseded`. It was answered `approved` although nothing from before a withdrawal can take effect |
| 0005 | S4-04..S4-12 | `risk_approvals` (0011), `orders`, `fills`, `reconciliation_runs`, `kill_events`, `v_order_trace`; `risk_app` |
| 0006 | S5-05, S5-09 | `models`, `model_promotions`, `regime_labels` |
| 0007 | S6-04 | `backup_runs`, and the service heartbeats beyond S6-16 |
| later | S8-03 | `live_approvals` (owner-merged only) |

Numbers are provisional; the actual order follows merge order.

## 4. Rules
- Money and quantities are `NUMERIC`; never `float` or `double precision`.
- Append-only tables never receive UPDATE or DELETE grants. Corrections are new rows (`reversal`, `reconciliation_adjustment`).
- Retention and compression policies are deferred until data volumes are known (S1-05 limitation); they need a migration.
- Personal data is limited to users' login identities (ADR-012). Emails and IPs in `login_attempts`, and emails in `invitations`, are hashed. Fixtures use `example.invalid` addresses only.
- Every new table with per-account rows carries `account_id`, with forced RLS and a policy. The meta-test enforces this.
- Backups: daily, encrypted, 90 days, restore-tested (S6-03).
