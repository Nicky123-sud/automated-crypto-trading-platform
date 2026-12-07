# [TD-06] Audit chain lock contention: insert audit rows last and set `lock_timeout`

| Field | Value |
|---|---|
| ID | TD-06 |
| Phase | 2: Backend and owner dashboard (technical debt from the review of PR #138, S2-06) |
| State | REFINED (7 Dec 2026). Not READY until Claude Web marks it READY |
| GitHub | #139 |
| Labels | `priority:high`, `type:security`, `area:backend` |
| Depends on | S2-06 (#40, DONE, PR #138). Must land before any Phase 3 or 4 engine code writes audit rows |
| Requirements | FR-31, NFR-01, NFR-06 |

## Ticket control (full standard, EXECUTION_PROTOCOL.md section 6)

Refined by Claude Web on 7 Dec 2026 against `main` at `813c498`.

| Item | Value |
|---|---|
| Branch | `fix/139-audit-lock-timeout` |
| Owner approvals | Before starting: none. Before merging: **critical** (auth code paths and database session settings, A34): the owner's "merge N" |
| Migration | None. `lock_timeout` is set per transaction (`SET LOCAL`), not by migration |
| Files (hypotheses, checked against `main` at `813c498`) | `api/src/tradeapi/auth/audit.py` (`record`), `api/src/tradeapi/auth/routes.py` (audit calls at about lines 238, 240, 278, 291, 293, 301, 328, 346, 378, 402, 419, 448), `api/src/tradeapi/db.py`, new `api/tests/auth/test_audit_lock_timeout.py`, `db/tests/test_audit_chain.py`, `docs/development/CODING_STANDARDS.md`, `docs/architecture/DATABASE_ARCHITECTURE.md` |
| Facts from the code | The `audit_chain` trigger (0005) takes `SELECT ... FOR UPDATE` on the one-row `audit_chain_head` until commit. `audit.record` runs `SELECT record_auth_event(...)` inside the caller's transaction; some routes write the audit row before other statements (for example the lockout paths). No `lock_timeout` or `statement_timeout` is set anywhere in `api/src` |

### Decisions
1. `audit.record` runs `SET LOCAL lock_timeout = '2s'` immediately before the audit insert (scoped to the transaction, so nothing leaks to pooled connections).
2. Each route reorders its statements so the audit insert is the **last** statement of the transaction. Where a later statement must depend on the audit, that is documented at the call site.
3. A lock timeout (`SQLSTATE 55P03`) fails closed: the transaction rolls back, the action is not taken, the API returns 503 with the standard error body and `Retry-After: 1`, and a structured log line `audit_lock_timeout` is written (no secrets).
4. The rule goes into CODING_STANDARDS: "audit rows are the last statement of a transaction; every audit-writing helper sets `lock_timeout`". Future engine writers (Phase 3 and 4) follow it; S4 tickets cite it.

### Failure modes
| Failure | Behaviour |
|---|---|
| Another transaction holds the chain head for more than 2 s | Second writer gets 55P03, rolls back, 503; nothing is half-done |
| Deadlock between audit and another lock | Not possible when audit is last; a deadlock test is not required, the ordering test is |
| Timeout during a lockout or failed-login audit | The request fails closed (503); the lockout counter is not left updated without its audit row |

### Implementation increments
1. Database test: hold the head lock in one connection; a second writer with `lock_timeout` 2 s fails with 55P03 within 3 s instead of hanging.
2. `audit.record` change and the route reordering; API test with a held head lock returns 503 and leaves no partial state.
3. Docs.

### Migration and backward compatibility
No schema change; behaviour only changes under contention.

### Test commands
```sh
uv run ruff check . && uv run ruff format --check . && uv run mypy && uv run pytest -q
DATABASE_URL=postgresql+psycopg://<owner>:<pw>@127.0.0.1:5432/<db> REQUIRE_DB=1 uv run pytest -q db/tests api/tests
python .github/scripts/governance_check.py
```

### Acceptance criteria
- Every audit-writing path sets `lock_timeout` and writes audit last (review plus a test per route family).
- The held-lock tests pass in CI (`database` job); no request hangs longer than about 3 s on the chain head.
- The chain stays linear and the verifier passes after the tests.

### Evidence artefacts
CI run link; names of the timeout tests.

### Rollback
Revert the PR.

## Objective
Stop one slow transaction from blocking every audit writer (logins, engine, halts).

## Background
Migration 0005's `audit_chain` trigger takes `SELECT ... FOR UPDATE` on the one-row `audit_chain_head` and holds it until commit. A transaction that inserts an audit row early and then does slow work blocks all other audit inserts. Writers that also take other locks in a different order can deadlock.

## Security and risk
Availability only. The chain stays linear; audit writes are never made optional.

## Definition of done
Global definition of done; CODING_STANDARDS rule recorded; progress register entry.
