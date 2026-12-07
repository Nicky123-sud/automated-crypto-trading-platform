# [S2-06] Hash-chained audit log and verifier

| Field | Value |
|---|---|
| ID | S2-06 |
| Phase | 2: Backend and owner dashboard |
| State | **READY** (7 Dec 2026, Claude Web, A38 batch after PR #132 merged as `15a9818`). Refined in PR #136 |
| GitHub | #40 (published 3 Dec 2026, A25; Phase 2 approved, A26) |
| Labels | `priority:critical`, `type:security`, `area:backend` |
| Depends on | S2-02 and S2-03 (both merged; S2-03 created `record_auth_event` and migration 0003). Migration number follows S2-04's 0004 |
| Requirements | FR-31 (Provisional: grants plus hash-chaining), NEW-8 |

## Ticket control (full standard, EXECUTION_PROTOCOL.md section 6)

Refined by Claude Web on 7 Dec 2026 against `main` at `64f48d5`. Marked READY by Claude Web on 7 Dec 2026 (A38 batch: S2-04, then S2-06).

| Item | Value |
|---|---|
| Branch | `feat/40-audit-chain` |
| Owner approvals | Before starting: none (Phase 2 approved, A26; no new library). Before merging: a **detailed review** (database, audit integrity) and the owner's "merge N": the migration changes a SECURITY DEFINER function and its downgrade drops columns, so it is critical (A34, #125) |
| Migration number | **`0005_audit_hash_chain`** (planned): `0001` to `0003` exist and `0004` is reserved for S2-04 (`0004_users_lookup`). At implementation, take the next free number and revise the current head; if S2-05 or another ticket has merged a migration first, renumber in the PR. Earlier migrations are never modified |
| Files (hypotheses, checked against `main` at `64f48d5`) | New `db/migrations/versions/0005_audit_hash_chain.py`; `db/tests/test_isolation.py` (record_auth_event tests near line 703), new `db/tests/test_audit_chain.py`, `db/tests/test_migrations.py`. New `api/src/tradeapi/audit/{__init__,verify}.py`; `api/src/tradeapi/auth/audit.py` (unchanged API; still calls `record_auth_event`). `.github/workflows/ci.yml` is **not** changed: the verifier runs inside the existing `database` job's pytest. `docs/architecture/DATABASE_ARCHITECTURE.md`, `docs/security/SECURITY_CONTROLS.md`, `docs/operations/RUNBOOK.md` (how to run the verifier) |
| Facts from the code that shape this ticket | `audit_log` (0001) has `id` identity, `occurred_at`, `actor`, `action`, `details jsonb`; 0002 added `account_id` (FK to accounts) and `actor_user_id uuid` (**no FK**), forced RLS policy `account_or_platform`. Writers today: `record_auth_event` (0003, SECURITY DEFINER, the only `api_app` path, accepts any `actor_user_id`, review note on #40) and `trading_app` (`GRANT SELECT, INSERT`, 0001). **Rows already exist** in any database where S2-03 has run (auth events). The compose and CI owner connection (`trading_owner`, `ci_owner`, the image's `POSTGRES_USER`) is a superuser, so it bypasses forced RLS; `api_login` cannot. Auth `details` values are `str | int | bool | None` (`auth/audit.py`), never floats. An identity value is assigned before BEFORE triggers run, so `id` order is not insert-commit order under concurrency |

### Decisions taken in this refinement (technical, inside ADR-012; no owner decision needed)
1. **A chain sequence, not `id`.** New column `chain_seq BIGINT NOT NULL UNIQUE`, assigned by the trigger. A one-row table `audit_chain_head(seq BIGINT, hash BYTEA)` is read `FOR UPDATE` by the trigger, which serialises inserts until commit (replaces the advisory lock: same effect, O(1) head lookup). No application role has any privilege on `audit_chain_head`.
2. **Hash.** `hash = sha256(prev_hash || convert_to(audit_canonical(row), 'UTF8'))`, with `prev_hash` of the first row = 32 zero bytes (genesis). `audit_canonical` is an IMMUTABLE SQL function returning `jsonb_build_array(chain_seq, id, to_char(occurred_at AT TIME ZONE 'UTC', 'YYYY-MM-DD"T"HH24:MI:SS.US"Z"'), actor, action, actor_user_id, account_id, details)::text`. An array keeps field order; `details` is rendered by Postgres's canonical jsonb text. Every column, including `actor_user_id` and `account_id`, is covered (review note on #40).
3. **Trigger.** `BEFORE INSERT` on `audit_log`, `SECURITY DEFINER`, `SET search_path = pg_catalog, public`, so it chains **every** writer (`record_auth_event`, `trading_app`, and the future `tradeapi.audit.write`). It refuses a supplied `chain_seq`, `prev_hash` or `hash`, and refuses `details` containing a non-integer JSON number (no floats; money goes in as strings). `UPDATE` and `DELETE` stay ungranted to every application role.
4. **Existing rows (genesis and backfill).** The upgrade takes `LOCK TABLE audit_log IN ACCESS EXCLUSIVE MODE`, chains existing rows in `id` order (they were written serially in practice; the order is recorded, not inferred later), sets `NOT NULL`, initialises `audit_chain_head`, then inserts one row `action = 'audit.chain.genesis'`, `actor = 'migration'`, `details = {"backfilled_rows": N, "first_id": ..., "last_id": ...}`. Documented limit: rows written before the migration are attested from the migration onward; earlier tampering is not detectable.
5. **`actor_user_id` integrity (review note on #40).** Add `FOREIGN KEY (actor_user_id) REFERENCES users (id)`. The upgrade first counts rows whose `actor_user_id` matches no user and **aborts with that count** rather than guessing. `record_auth_event` is replaced (`CREATE OR REPLACE`, same signature and grants): when `app.user_id` is set and `actor_user_id` is not NULL, they must be equal, otherwise it raises. NULL stays allowed (failed logins for unknown emails). Increment 1 checks every call site (`auth/routes.py`) against this rule.
6. **Verifier.** `python -m tradeapi.audit.verify` connects with the owner connection given in `DATABASE_URL` (superuser in compose and CI; never `api_login`). For each row in `chain_seq` order it fetches the stored columns and `audit_canonical(...)` of those stored values, recomputes the SHA-256 in Python, and checks the link, contiguous `chain_seq` from 1, and that `audit_chain_head` equals the last row. Exit 0 = intact; exit 1 prints the first broken `chain_seq` and the reason (edited, missing, reordered, head mismatch); exit 2 = cannot connect or not migrated. It prints no `details` content.
7. **Out of scope, unchanged:** RLS read policies (the "platform owner sees all" read in the multi-user section needs its own decision under ADR-012 and is not built here); external anchoring of the head hash (S7-04); the `tradeapi.audit.write` writer for non-auth events (built by the first ticket that needs one, through the same trigger).

### Contracts

| Change | Detail |
|---|---|
| `audit_log` columns | `chain_seq BIGINT NOT NULL UNIQUE`, `prev_hash BYTEA NOT NULL`, `hash BYTEA NOT NULL` (NOT NULL set after the backfill) |
| `audit_log` FK | `actor_user_id REFERENCES users (id)` |
| `audit_chain_head` | One row (`CHECK` on a constant key), owned by the table owner, no grants |
| Functions | `audit_canonical(...)` IMMUTABLE; `audit_chain()` trigger function; `record_auth_event` replaced as decision 5 |
| Grants | Unchanged for `api_app` and `trading_app` on `audit_log`; none on the new table |
| Downgrade | Drops the trigger, functions, `audit_chain_head`, the FK and the three columns; restores the 0003 `record_auth_event` body exactly. **Drops chain data** (critical) |

### Failure modes

| Failure | Required behaviour |
|---|---|
| Insert while another insert holds the head lock | Waits; the chain stays linear (concurrency test) |
| Insert that sets `chain_seq`, `prev_hash` or `hash` | Refused |
| `details` with a float | Refused (the auth path never sends one) |
| `actor_user_id` unknown, or not the session user when `app.user_id` is set | Refused |
| Superuser UPDATE, DELETE or reorder | Verifier exits 1 at the first affected row |
| Superuser deletes the last row | Verifier exits 1 (head mismatch) |
| Superuser rewrites the whole chain and the head | Not detectable here (documented); S7-04 anchoring mitigates |
| Dangling `actor_user_id` at upgrade | Migration aborts with the count; nothing changes |
| Trigger error during an auth event | The auth request fails closed (500 with the standard error body); no unaudited auth action completes |

### Implementation increments
1. Migration with database tests: chain verifies after N inserts by `api_app` (via `record_auth_event`) and by `trading_app`; supplied hash columns refused; floats refused; FK and the session-match rule; backfill of pre-existing rows plus the genesis row; abort on a dangling `actor_user_id`; round trip to the previous head.
2. Verifier with tests for each tamper case (UPDATE of `details`, UPDATE of `actor_user_id`, DELETE in the middle, DELETE of the last row, swapped `chain_seq`) as the superuser, each reported at the right `chain_seq`.
3. Concurrency: 50 parallel inserts from separate connections; the chain verifies and `chain_seq` is contiguous.
4. Docs: DATABASE_ARCHITECTURE (columns, trigger, limits), SECURITY_CONTROLS (tamper evidence), RUNBOOK (running the verifier), progress register, BACKLOG.

### Migration and backward compatibility
Additive for writers: `record_auth_event` keeps its signature, and `trading_app` inserts work unchanged. Existing rows are backfilled in the migration. The downgrade removes the chain (data loss of the hash columns only).

### Test commands
```sh
uv sync --frozen
uv run ruff check . && uv run ruff format --check .
uv run mypy
uv run pytest -q
DATABASE_URL=postgresql+psycopg://<owner>:<pw>@127.0.0.1:5432/<db> REQUIRE_DB=1 uv run pytest -q db/tests api/tests
DATABASE_URL=postgresql+psycopg://<owner>:<pw>@127.0.0.1:5432/<db> uv run python -m tradeapi.audit.verify
python .github/scripts/governance_check.py && pre-commit run --all-files
```

### Evidence artefacts
CI run link with the `database` job green; the names of the tamper, backfill and concurrency tests; a local verifier run on a database with S2-03 auth rows (exit code and row count only).

### Rollback
Revert the PR and run the downgrade. The chain columns are lost; the audit rows themselves are kept.

## Objective
Make `audit_log` tamper-evident: each row stores the hash of the previous row, computed in the database, with a verifier that detects any edit, deletion or reorder.

## Business justification
Grants stop the application from editing history (S1-05), but a database superuser could. A chain makes tampering detectable, which matters for incident reports and the external review.

## Technical requirements
- Migration `0005_audit_hash_chain` (planned number; 0003 is taken by `0003_auth_hardening`) adds `chain_seq`, `prev_hash` and `hash` and a BEFORE INSERT trigger: `hash = sha256(prev_hash || audit_canonical(row))`. It serialises inserts with a row lock on `audit_chain_head` (decisions 1 to 3).
- Canonical form: the SQL function `audit_canonical` (decision 2), UTC ISO timestamps with microseconds, no floats (the trigger rejects them).
- `python -m tradeapi.audit.verify` walks the chain and reports the first broken link.
- The trigger chains every writer (`record_auth_event`, `trading_app`, and a future `tradeapi.audit.write`); see decision 3.
- Existing rows are backfilled and a genesis row is written (decision 4).


## Multi-user requirements (ADR-012, A27)
- Every audit row records the actor `user_id` and the `account_id` (NULL for platform events). Both columns already exist (0002); this ticket adds the FK on `actor_user_id`, the session-match rule (decision 5) and covers both in the hash.
- One global chain covers all accounts, so tampering anywhere is detectable. Reads stay filtered by the existing row-level security policy; a cross-account read for the platform owner is out of scope (decision 7).

## Implementation scope
**In:** migration, trigger, backfill, `record_auth_event` hardening, verifier, verification in the existing CI `database` job.
**Out:** external anchoring of the head hash (S7-04); RLS read-policy changes; the generic `tradeapi.audit.write` writer.

## Files or components
`db/migrations/versions/0005_audit_hash_chain.py` (planned number), `api/src/tradeapi/audit/verify.py`, tests (full list under Ticket control).

## Dependencies
S2-02, S2-03.

## Security considerations
A superuser could recompute the whole chain. The limitation is documented; daily head-hash anchoring is the mitigation in S7-04.

## Testing requirements
- Database tests: insert N rows and the chain verifies.
- Tampering cases, each detected at the right row: an UPDATE as superuser, a DELETE as superuser, and a reorder.
- Concurrency: 50 parallel inserts and the chain is still valid.
- An UPDATE of `actor_user_id` on a stored row breaks the chain at that row (review note on #40).
- Backfill: rows written before the migration are chained, followed by the genesis row; a dangling `actor_user_id` aborts the upgrade.

## Acceptance criteria
- The verifier detects each tamper case, including a changed `actor_user_id` and deletion of the last row.
- `api_app` and `trading_app` still cannot UPDATE or DELETE `audit_log`, and have no privilege on `audit_chain_head`.
- `record_auth_event` refuses an unknown `actor_user_id`, and one that differs from `app.user_id` when that is set.
- Existing rows are chained by the migration; 50 concurrent inserts leave a valid chain.

## Definition of done
Global definition of done, with `database` job evidence.

## Documentation updates
`docs/architecture/DATABASE_ARCHITECTURE.md`, `docs/security/SECURITY_CONTROLS.md`.

## Pull request expectations
Branch `feat/40-audit-chain`. Critical (SECURITY DEFINER function replaced; downgrade drops columns): draft PR, detailed review, the owner merges.

## Risks and rollback
The trigger adds insert latency (acceptable at audit volume). Downgrade drops the trigger, functions, head table, FK and columns, and restores the 0003 `record_auth_event`.
