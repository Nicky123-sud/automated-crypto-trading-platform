# [TD-57] A screen to set the practice account's starting balance

| Field | Value |
|---|---|
| ID | TD-57 |
| Phase | 2: Backend and owner dashboard |
| State | **IN REVIEW**. READY by Claude Web, 25 Dec 2026, under the owner's completion directive of 24 Dec 2026 |
| GitHub | #386 |
| Labels | `priority:high`, `type:feature`, `area:frontend` |
| Depends on | S2-05b (#221, PR #375); TD-41 (#322: the API needs the admin view); S4-03 (#61, DONE: the API) |
| Requirements | FR-03, NEW-6; owner directive of 24 Dec 2026 (run the whole system locally) |

## Objective
The platform owner sets the practice account's starting balance in the dashboard, once, confirmed with a security key.

## Business justification
Without a starting balance the risk service refuses every practice entry and the practice account's service does not start (TD-56, #383). Today the balance can be set only by calling the API by hand with a signed security-key proof, which nobody can reasonably do.

## Background
`POST /api/v1/capital/starting` is built and tested (S4-03). It needs the platform owner, in the admin view, with a step-up `capital.starting.set` bound to the account, the amount and the label. It works once per account; a later change is the capital-change procedure (S9-01). The practice books begin only when the balance equals the practice bot's own wallet, `dry_run_wallet` in `engine/config/config.dry-run.json` (ADR-017). Another amount could not be corrected afterwards, and the practice account would never start.

## Detailed instructions
1. A page in the admin view, listed only there. It explains what the balance is and that it can be set once.
2. The person chooses one of their own accounts. The amount is the practice bot's own wallet, shown, not typed: no other amount works. The label is always `simulated`.
3. The confirmation dialog (S2-05b) shows the account, its ID, the amount, the resulting floor (90%) and that it is pretend money.
4. After success say what comes next: run the start command again. After `already_set` say that it is set and cannot be changed here.

## Scope
**In:** the page, its menu entry, tests, the guide. **Out:** any API, database, risk-engine or limit change; the label `testnet`; the floor ratchet; changing a balance (S9-01); clearing a halt; real money, which has no path here.

## Files or components
`web/src/features/practice-balance/`, `web/src/app/(app)/practice-balance/page.tsx`, `web/src/api/security.ts`, `web/src/features/security-keys/stepup.ts`, `web/src/features/shell/`, `web/e2e/`, `docs/operations/RUN_IN_BROWSER.md`.

## Security considerations
The API decides everything: role, view, proof and "once". The browser shows only the caller's own accounts. The amount travels as a decimal string (NEW-6).

## Testing requirements
- Unit: the exact payload; the amount equals `dry_run_wallet` in the committed bot configuration; each refusal in words; nothing offered outside the admin view.
- Browser, against the real API: the platform owner sets it with a software security key, and a second attempt is refused.

## Acceptance criteria
- [ ] The platform owner sets a practice balance in the dashboard with a security key, and the API records it with the label `simulated`.
- [ ] A second attempt changes nothing and says so.
- [ ] No amount can be sent that differs from the practice bot's wallet.
- [ ] A person without the platform role is not offered the page.

## Definition of done
`docs/quality/DEFINITION_OF_DONE.md`.

## Documentation updates
`RUN_IN_BROWSER.md`, `BROWSER_TESTS.md`, the backlog, the progress register.

## Deliverables
The page, its tests and the guide.

## Pull request requirements
Its own PR. Critical (capital, S2-05 step-up): the owner's "merge N".

## Risks and rollback
A balance set for the wrong account cannot be moved; the dialog therefore names the account and its ID. Rollback: revert; a balance already set stays.

## Owner approvals
The owner's "merge N".
