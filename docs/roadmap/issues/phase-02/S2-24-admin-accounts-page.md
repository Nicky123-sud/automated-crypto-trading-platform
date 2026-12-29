# [S2-24] Admin view: a page with every trading account, and switching one off or on

| Field | Value |
|---|---|
| ID | S2-24 |
| Phase | 2: Backend and owner dashboard |
| State | **REFINED**, filed 29 Dec 2026 (owner's request for a complete admin side). READY once Claude Web marks it |
| GitHub | #490 |
| Labels | `priority:high`, `type:feature`, `area:backend`, `area:frontend` |
| Depends on | S2-13a (DONE), S2-13b (#110, DONE), TD-64 (#454, DONE) |
| Requirements | FR-02, ADR-012, A27 |

## Objective
The platform owner sees every trading account in one list and can switch an account off or on, without calling the API by hand.

## Business justification
Switching an account off is the platform owner's way to stop one person's trading for good. The API can do it, but no page does.

## Background
VERIFIED at `0d24a6b`: `PATCH /api/v1/platform/accounts/{account_id}` disables and enables an account behind a security key (`platform.account.disable`, `platform.account.enable`). No file under `web/src` calls it, and no route lists the accounts for the platform owner; `GET /api/v1/halt/all` gives only halts. The Users page (`/users`) works on people, not on accounts.

## Detailed instructions
1. Add `GET /api/v1/platform/accounts` (`platform_owner` only): account id, name, owner's email where it can still be opened, status, whether it is halted and at which level, and when it was made. Follow the pattern of `platform_halts` (migration 0042): a function that checks the actor itself.
2. Add the page **Accounts** to the admin menu, with the shared table and all of its states (loading, empty, unavailable).
3. Add **Switch off** and **Switch on**, each with the existing step-up and its typed phrase. Before switching off, say what happens: the account is halted and new entries stop. Before switching on, say that the halt stays until it is cleared on the Emergency stop page.
4. Check in the code, before writing the text, what happens to open positions and protective stops of an account that is switched off, and say exactly that.

## Scope
**In:** the steps above, their tests and documents.
**Out:** Balances, orders, positions or keys of any account; totals across accounts; changing limits; creating accounts without an invitation (#110). Any live mode, production credential or host, real money, testnet order, risk-limit change or cloud spend.

## Files or components (hypotheses until refined against the code)
`api/src/tradeapi/admin/`, `db/migrations/versions/` (next free number), `web/src/features/accounts/` (new), `web/src/features/shell/nav.ts`, `web/src/api/security.ts`

## Dependencies
S2-13a (DONE), S2-13b (#110, DONE), TD-64 (#454, DONE).

## Security considerations
ADR-012: the platform owner never sees another account's balance, orders or key here. A platform admin and an account owner get 403. Row-level security stays as it is; the new function returns only the listed columns. Every change is audited (already so).

## Testing requirements
- The permission matrix covers the new route for all six roles.
- The answer contains no balance, order or key field.
- Switch off, switch on, twice the same, unknown account, wrong or old security-key proof.
- A browser test of the page with made-up answers, phone and desktop.

## Acceptance criteria
- [ ] Every account is listed with its status and halt.
- [ ] The platform owner can switch an account off and on in the browser.
- [ ] No other role can read the list or change a status.

## Definition of done
`docs/quality/DEFINITION_OF_DONE.md`, with evidence from real runs and a progress register entry.

## Documentation updates
SECURITY_CONTROLS, SYSTEM_ARCHITECTURE endpoint table, THREAT_MODEL, RUN_IN_BROWSER.

## Deliverables
The change, its tests and the documents above.

## Pull request requirements
Its own small draft PR from the template, every section filled.

## Risks and rollback
Medium: it can stop somebody's trading. Revert the page and the read; the API stays as it is today.

## Owner approvals
Critical: access rights and a migration with a new function and grant. The owner's "merge N". Filing this issue authorises nothing (A25).
