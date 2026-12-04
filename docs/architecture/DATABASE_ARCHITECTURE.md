# Database architecture

Engine: PostgreSQL 16 with TimescaleDB 2.32.2 (image pinned by digest in `infra/compose/compose.yaml`). Hosting: local now; self-hosted on EC2 in Phase 6 (P16, Provisional). Schema changes happen **only** through Alembic migrations in `db/migrations/versions/`. The URL comes from `DATABASE_URL` only, and each migration runs in one transaction.

## 1. Current schema (migration 0001, built)

| Table | Kind | Key | Notes |
|---|---|---|---|
| `candles` | Hypertable (30-day chunks) | (exchange, symbol, timeframe, open_time) | Timeframes 1m, 5m, 1h, 1d. NUMERIC(38,18) OHLCV with sanity CHECKs. 3,737,396 rows loaded in CI evidence (S1-08) |
| `orderbook_snapshots` | Hypertable (1-day) | (exchange, symbol, exchange_ts, last_update_id) | Bids and asks as JSONB; `last_update_id` orders snapshots exactly |
| `public_trades` | Hypertable (1-day) | (exchange, symbol, trade_id, exchange_ts) | Public trades for slippage calibration |
| `audit_log` | Append-only | identity | actor, action, details JSONB |
| `risk_events` | Append-only | identity | severity in info, warning, critical |
| `capital_ledger` | Append-only | identity | Entry types: deposit, withdrawal, realised_pnl, fee, sweep_instruction, sweep_confirmed, reconciliation_adjustment, reversal. NUMERIC amounts |
| `halt_state` | Singleton (id = 1) | id | **Seeded halted** (L2, "halted until the owner clears it"). Trigger `halt_state_guard` raises if `trading_app` tries to clear it |

## 2. Roles and grants

| Role | Grants (0001) | Purpose |
|---|---|---|
| `trading_app` (NOLOGIN) | SELECT, INSERT on market data, `audit_log`, `risk_events`, `capital_ledger`; SELECT on `halt_state`; UPDATE (to set only, enforced by the trigger) on `halt_state` | Engine-side writers |
| Owner role | Superuser in development; a dedicated owner role in the cloud (S6-02) | The only role that may clear a halt |
| `api_app` | Planned in 0002 (S2-02) | API |
| `risk_app` | Planned in 0005 (S4-02) | Risk service |

**Tested in CI (`database` job):** UPDATE and DELETE on the audit, risk and ledger tables are denied to `trading_app`; `trading_app` cannot clear the halt; NUMERIC values round-trip exactly; duplicate candles are rejected; upgrade, downgrade and upgrade succeed. The `stack` job shows the halt surviving a database restart.

## 3. Planned migrations

| Migration | Phase / issue | Adds |
|---|---|---|
| 0002 | S2-02 | `users`, `user_roles`, `totp_secrets` (encrypted), `webauthn_credentials`, `sessions`, `login_attempts`; `api_app` |
| 0003 | S2-06 | `audit_log.prev_hash`, `audit_log.hash`, hash-chain trigger |
| 0004 | S3-09 | `strategy_configs`, `config_approvals`, `backtest_runs` (hashes only) |
| 0005 | S4-02..S4-12 | `risk_approvals`, `equity_snapshots`, `orders`, `fills`, `reconciliation_runs`, `kill_events`, `v_order_trace`; `risk_app` |
| 0006 | S5-05, S5-09 | `models`, `model_promotions`, `regime_labels` |
| 0007 | S6-04 | `heartbeats`, `alerts`, `backup_runs` |
| later | S8-03 | `live_approvals` (owner-merged only) |

Numbers are provisional; the actual order follows merge order.

## 4. Rules
- Money and quantities are `NUMERIC`; never `float` or `double precision`.
- Append-only tables never receive UPDATE or DELETE grants. Corrections are new rows (`reversal`, `reconciliation_adjustment`).
- Retention and compression policies are deferred until data volumes are known (S1-05 limitation); they need a migration.
- No personal data beyond the owner's login identity; IPs and emails in `login_attempts` are hashed (S2-02).
- Backups: daily, encrypted, 90 days, restore-tested (S6-03).
