# [S4-16] Orders and fills view (read-only)

| Field | Value |
|---|---|
| ID | S4-16 |
| Phase | 4: Risk and execution (gap D-1 from the AfrikaFX assessment) |
| State | Part A **DONE** (PR #265, `d51f879`, migration 0018). Part B **READY** (batch 13 step 4, Claude Web, 14 Dec 2026) |
| GitHub | #234 (published 11 Dec 2026 with `publish_phase_issues.sh`, batch 10 step 0) |
| Labels | `priority:high`, `type:feature`, `area:backend`, `area:frontend` |
| Depends on | S4-10 (#68, PR #219: the `orders`, `order_transitions` and `fills` tables, migration 0017) |
| Requirements | FR-19 (order tracking), A40 (every value labelled), A27 (per-account isolation) |

## Business outcome
An account owner sees the orders the platform placed for their account and every fill, newest first, each clearly labelled testnet or simulated. Nothing about another account, and nothing that could identify the exchange account, is ever shown.

## Scope
**Part A, read API:**
1. `GET /api/v1/accounts/{id}/orders` and `GET /api/v1/accounts/{id}/fills`: paged, newest first, read-only.
2. Row-level security on every table read; the existing account RBAC decides who may read (no new rule).
3. Each item carries `source`: `testnet` or `simulated`, never `live` (no live venue exists; A40).
4. Never returned: the client order id prefix or namespace, any key, host, signature or exchange account id. Exchange order ids are returned only if review confirms they identify nothing outside the order.
5. Regenerate `api/openapi.json` and `web/src/api/schema.ts`.

**Part B, the screen:** a phone-first list under the account (later ticket refinement).

## Out of scope
Positions and P&L (S4-13); placing, amending or cancelling anything; any other account's data.

## Prerequisites
S4-10 merged (Part A reads its tables). Claude Web marks Part A READY.

## Files likely affected (hypotheses until verified)
`api/src/tradeapi/orders/` (new routes and queries), `api/tests/orders/`, `api/openapi.json`, `web/src/api/schema.ts`; Part B: `web/src/features/orders/`.

## API and data contracts
Responses: `{ "items": [...], "next_cursor": string | null, "as_of": ... }`. Order item: id, pair, side, type, quantity and price as decimal strings, state, filled quantity, created and updated times, source label. Fill item: order id, quantity, price, fee and fee asset as decimal strings, time, source label. No migration expected; if one changes RLS, grants or roles, the PR becomes critical.

## Security and financial impact
Read-only. The risk is a cross-account leak or an identifying field; both are tested. Decimal strings only, never floats.

## Failure modes
- Not a member of the account, or the account does not exist: 404 (no existence oracle), as the other account routes do.
- The database unavailable: 503 with `unavailable`, never an empty list presented as "no orders".
- An unknown venue or source in a row: labelled `unavailable`, never `live`.

## Implementation steps
1. Queries under the session's account with RLS; cursor paging.
2. Routes, schemas and the OpenAPI regeneration.
3. Tests, including the cross-account probe.

## Migration and backward compatibility
None expected. New endpoints only.

## Tests
API tests: paging and order; the source label; another account's orders invisible (cross-account test); no forbidden field in any response (schema test); 404 for non-members; 503 path. Database tests only if a view or function is added.

## Test commands
`uv run --locked pytest api/tests -q` with the database; `pnpm --dir web exec tsc --noEmit` after the schema regeneration.

## Acceptance criteria
- Both endpoints are read-only, paged, newest first, and labelled `testnet` or `simulated`, never `live`.
- A cross-account test shows no row of another account.
- No client order id prefix, key, host or exchange account id in any response (tested).
- OpenAPI and the web schema regenerated; CI green; API coverage gate held.

## Evidence
CI run link; the cross-account and forbidden-field test names.

## Documentation
`docs/architecture/API_DESIGN.md` (or the API section that lists routes), the progress register.

## Rollback
Revert the PR; no data change.

## Part A refinement (batch 11e C1, 14 Dec 2026; facts checked in the code)
- **A grant is needed, so Part A is critical.** Migration 0017 grants SELECT on `orders`, `order_transitions` and `fills` to `trading_app` only; the API connects as `api_login` (member of `api_app`). Part A adds migration `0018_orders_read_api`: `GRANT SELECT ON orders, fills TO api_app` (not `order_transitions`; no write privilege; forced RLS unchanged). Per the ticket's own rule ("if one changes RLS, grants or roles, the PR becomes critical") the PR waits for the owner's "merge N". `db/tests/test_orders.py`'s privilege test is updated on purpose (the readers are now named per table) and a new test proves `api_app` sees only the session account's rows.
- **Who reads:** `account_viewer` (a viewer or the account owner, viewer context), the existing account RBAC. The account comes from the session; any other id is 404.
- **Paging:** keyset, newest first (`created_at`, `id` for orders; `filled_at`, `id` for fills), `limit` 1 to 100 (default 50), an opaque `cursor` (invalid: 422 `invalid_cursor`).
- **Source label:** the table only accepts the `binance-spot-testnet` venue (A46), so items are `testnet`; any other value is `unavailable`, never `live`. No dry-run (simulated) orders are recorded in these tables yet.
- **Never served (decided):** `client_order_id` (it carries the namespace), `source_id`, `exchange_order_id` and a fill's `trade_id` (exchange identifiers; not needed by the screen), transitions. The queries do not read them.
- **Database unavailable:** 503 `unavailable`.

## Part B: the screen, with #265 finding L2 (batch 13 step 4; Ticket control)

| Item | Content |
|---|---|
| Requirements | FR-19, A40, A27 |
| Outcome | On a phone, the signed-in user reads their own account's orders and fills, each value labelled |
| Scope | A phone-first read-only list of orders and fills using Part A's API; every value labelled testnet, simulated or unavailable (A40); no client order id, exchange order id or trade id shown; paging with Part A's cursor; empty and error states never invent values. #265 finding L2: a fill cursor whose id overflows bigint is 422, not 503 (test) |
| Out of scope | Finding L1 (column-level grant: TD-35 #266, critical, next batch); any grant; placing, amending or cancelling |
| Prerequisites | #265 merged (14 Dec, `d51f879`) |
| Files (hypotheses) | `web/src/features/orders/`, the account navigation, `api/src/tradeapi/orders/routes.py` (L2 only), tests |
| Contracts | Part A's API unchanged except the 422 |
| Security and financial | Read only. Non-critical |
| Failure modes | API 503: an error state, never an empty list. 404: "not found". Unknown source: `unavailable` |
| Steps | (a) L2 with its test; (b) data hooks; (c) the list and paging; (d) states |
| Migration | None |
| Tests | API test for L2; Vitest unit and component tests (labels, paging, empty, error, no identifying field); the Playwright case waits for #181 |
| Commands | `uv run pytest api/tests/orders -q` with the database; `pnpm --filter web test`; `pnpm --filter web exec tsc --noEmit` |
| Acceptance | As in scope; tests green |
| Evidence | CI run; a 390 px screenshot in the PR |
| Docs | This file, the register |
| Rollback | Revert |
| Owner approvals | Merge: the owner's "merge N" (non-critical) |
| Definition of done | The general DoD (docs/quality/DEFINITION_OF_DONE.md); CI green on the head commit with `main` merged in; the register entry |

## Owner approvals
Before starting: Claude Web marks the Part READY in a batch. Before merging: the owner's "merge N" (non-critical unless a migration changes RLS, grants or roles).

## Definition of done
The general DoD.
