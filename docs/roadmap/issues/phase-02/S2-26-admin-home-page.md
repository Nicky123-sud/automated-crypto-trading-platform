# [S2-26] Admin view: a home page that shows the state of the whole platform

| Field | Value |
|---|---|
| ID | S2-26 |
| Phase | 2: Backend and owner dashboard |
| State | **READY after S2-24 and S2-25 are merged** (marked by Claude Web on 29 Dec 2026). Filed 29 Dec 2026 on the owner's request |
| GitHub | #492 |
| Labels | `priority:high`, `type:feature`, `area:backend`, `area:frontend` |
| Depends on | S2-24 (accounts list), S2-25 (open invitations); S6-16 (#334) parts A and B (DONE); TD-64 (#454, DONE) |
| Requirements | FR-02, FR-28, ADR-012, A27 |

## Objective
Opening the admin view answers one question first: is anything wrong on the platform, and where do I act?

## Business justification
The admin view has working pages (users, practice balance, halts, activity, health, research) but no page that brings them together, so the platform owner must open each one to know that all is well.

## Background
VERIFIED at `0d24a6b`: `/` renders the account's Overview in both views; the code has no admin version of it. `/notifications` is for the account view only (`nav.ts`), although alerts about the machine are meant for the platform owner alone (`tradeapi/alerts/routes.py`), who must switch to their own account to read them.

## Detailed instructions
1. In the admin view, `/` shows the platform home. The account view keeps today's Overview, unchanged.
2. Cards, each from an existing read and each a link to its page: halts (platform, and how many accounts), service health, alerts about the machine, users (active, disabled), accounts (active, switched off), open invitations, and the last ten platform activities.
3. Add a read of the machine alerts for the admin view (`platform_owner` only) with the existing words, and acknowledging one there.
4. Something wrong comes first and in words, never by colour alone. A card whose read failed says "unavailable", never zero.
5. On first start, when there are no other users, say what to do next instead of showing empty cards.

## Scope
**In:** the steps above, their tests and documents.
**Out:** Balances, profit, orders or positions; any total across accounts; alerts of another person's account; the cloud operations dashboard (#301). Any live mode, production credential or host, real money, testnet order, risk-limit change or cloud spend.

## Files or components (hypotheses until refined against the code)
`web/src/app/(app)/page.tsx`, `web/src/features/admin-home/` (new), `web/src/features/shell/nav.ts`, `api/src/tradeapi/alerts/`

## Dependencies
S2-24 (accounts list), S2-25 (open invitations); S6-16 (#334) parts A and B (DONE); TD-64 (#454, DONE).

## Security considerations
Counts of accounts and halts are allowed; money never is. An account's own alerts stay with that account (ADR-012). A platform admin who is not the owner sees only the cards whose routes allow that role.

## Testing requirements
- One failed read leaves the other cards working and is shown as unavailable.
- No money field reaches the page.
- Switching between the account and the admin view leaves nothing of the other on screen.
- Permission matrix for the new alert reads; browser test on phone and desktop; accessibility check.

## Acceptance criteria
- [ ] The admin view opens on the platform home, with every card from a real read.
- [ ] A halt, a stopped service and an unread machine alert are each visible there without a click.
- [ ] The account Overview is unchanged.

## Definition of done
`docs/quality/DEFINITION_OF_DONE.md`, with evidence from real runs and a progress register entry.

## Documentation updates
SYSTEM_ARCHITECTURE endpoint table, SECURITY_CONTROLS, DESIGN_SYSTEM (screen list), RUN_IN_BROWSER.

## Deliverables
The change, its tests and the documents above.

## Pull request requirements
Its own small draft PR from the template, every section filled.

## Risks and rollback
Low to medium: mostly reading. Revert the page; every card's own page stays.

## Owner approvals
Critical for the new alert route (access rights). The owner's "merge N". Filing this issue authorises nothing (A25).
