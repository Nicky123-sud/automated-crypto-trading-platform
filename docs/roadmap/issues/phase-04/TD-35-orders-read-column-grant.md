# [TD-35] Orders read API: column-level grant and cursor range check

| Field | Value |
|---|---|
| ID | TD-35 |
| Phase | 4: Risk and execution (Claude Web critical review of PR #265, S4-16 Part A, 14 Dec 2026) |
| State | FILED (14 Dec 2026, spec only; critical: changes a grant). Do not implement until Claude Web marks it READY. Should be DONE before S4-16 Part B ships or a second account trades |
| GitHub | #266 (published 14 Dec 2026; created through the REST API because `gh issue create` is unavailable in the reviewer's session, same title, body, labels and milestone as `publish_phase_issues.sh 4 --apply`) |
| Labels | `priority:medium`, `type:security`, `area:backend` |
| Depends on | S4-16 Part A (#234, PR #265, migration 0018) |
| Requirements | A27 / ADR-012 (least privilege, per-account isolation), S4-16 "never served" list |

## Finding (by class)
Least privilege. Migration 0018 grants `api_app` `SELECT` on the whole `orders` and `fills` tables. The S4-16 "never served" fields (`orders.client_order_id`, `orders.source_id`, `orders.exchange_order_id`, `fills.trade_id`) are kept out of responses only by the query code and its tests, not by the database. A later query or a SQL-injection bug in the API could read them. Row-level security is unaffected (rows of other accounts stay invisible).

Second, smaller finding: `fill_cursor` accepts up to 19 digits, but values above 9,223,372,036,854,775,807 overflow `bigint`, so the database rejects them and the route answers 503 `unavailable` instead of 422 `invalid_cursor` (inferred from the code; fails closed, no leak).

## Scope
1. New migration (next free number): revoke 0018's table-level `SELECT` and grant column-level `SELECT` to `api_app` on exactly the columns the API reads: `orders (id, account_id, venue, pair, side, order_type, quantity, price, state, filled_quantity, created_at, updated_at)` and `fills (id, account_id, order_id, quantity, price, fee, fee_asset, filled_at)`. Check that the RLS policy expressions only need columns in these lists. Downgrade restores 0018's table grant exactly.
2. `db/tests/test_orders.py`: assert with `has_column_privilege` that `api_app` cannot read the four withheld columns and can read the listed ones; keep the existing no-write and forced-RLS assertions; `SELECT client_order_id FROM orders` as `api_app` is permission denied.
3. `fill_cursor`: refuse a key above `2**63 - 1` with 422 `invalid_cursor`; add the value to the invalid-cursor test cases.
4. No change to routes' responses, RBAC, RLS policies or other roles.

## Acceptance criteria
- `api_app` reads only the listed columns (database test); the four withheld columns are permission denied.
- All S4-16 Part A API tests still pass unchanged; the cross-account test still shows no other account's row.
- Downgrade round-trip test restores the previous schema shape exactly.
- A 19-digit cursor above the bigint range is 422 `invalid_cursor`, never 503.
- CI 11/11 green on the head commit; the owner's explicit "merge N" (critical: grant change).

## Rollback
Downgrade the migration (restores the table-level grant of 0018) and revert the route change.
