# [TD-08] RBAC probes for ledger, orders, balances and exchange keys

| Field | Value |
|---|---|
| ID | TD-08 |
| Phase | 2: Backend and owner dashboard (technical debt from the PR #137 review) |
| State | **READY** (marked by the owner, 7 Dec 2026, A38 second batch). Refined 7 Dec 2026 (PR #146) |
| GitHub | #141 |
| Labels | `priority:medium`, `type:testing`, `area:backend` |
| Depends on | S2-04 (DONE, PR #137) |
| Requirements | FR-02, NEW-8, CLAUDE.md cross-account rule |

## Objective
Prove at the HTTP and database level that a platform admin and another account's user cannot read an account's capital ledger, and fix the rule that later tables (orders, balances, exchange keys) join the probes in the PR that creates them.

## Ticket control (full standard, EXECUTION_PROTOCOL.md section 6)

Refined by Claude Web on 7 Dec 2026 against `main` at `17b0320`.

| Item | Value |
|---|---|
| Branch | `test/141-rbac-ledger-probes` |
| Owner approvals | Before starting: none. Before merging: non-critical (tests and docs only; **no grant, policy or migration change**): self-merge when CI is green, the branch is current and Claude Web's review recommends the merge. If a fix to a grant or policy turns out to be needed, stop: that is a critical migration and goes to the owner |
| Migration | None |
| Files (hypotheses) | `api/tests/rbac/test_matrix.py` (probe handler and `check_probe_data`), `db/tests/test_isolation.py`; ticket files of S2-14, S4-10, S4-12 and S4-13 (one acceptance line each, see below); `docs/progress-register.md` |
| Facts from the code | `capital_ledger` has `account_id NOT NULL`, forced RLS with policy `account_isolation` (0002). `api_app` has **no** SELECT on `capital_ledger` (0002 grants it `accounts, halt_state, alembic_version, candles` and `audit_log`); only `trading_app` has SELECT, INSERT. Orders, balances and exchange-key tables do not exist yet |

### Decisions
1. HTTP probes (`api_app`): seed ledger rows for the actor's own account and for another account (as the table owner in the fixture). The account probe and the platform probe each attempt `SELECT account_id FROM capital_ledger`; the expected result today is **permission denied** in both scopes, asserted explicitly (SQLSTATE 42501). If a future grant gives `api_app` SELECT, the test must be changed to assert "own account only" for account scope and "nothing" for platform scope; a comment says so.
2. Database test (`trading_app`, `REQUIRE_DB=1`): with `app.account_id` set to account A, only A's ledger rows are visible; with B, only B's; with the setting unset, none.
3. Add to the acceptance criteria of S2-14 (keys), S4-10 (orders), S4-12 (reconciler balances) and S4-13 (ledger) one line: "The new per-account tables join the RBAC probes and the cross-account database test in this PR (TD-08)".

### Test commands
```sh
REQUIRE_DB=1 uv run pytest -q api/tests/rbac db/tests/test_isolation.py
uv run ruff check . && uv run mypy && uv run pytest -q
python .github/scripts/governance_check.py
```

### Acceptance criteria
- The platform and other-account probes read no ledger row (permission denied today, asserted).
- `trading_app` sees only the active account's ledger rows; none without an account set.
- The four later tickets carry the TD-08 acceptance line.

### Evidence artefacts
CI run link (`database` job).

### Rollback
Revert the PR.
