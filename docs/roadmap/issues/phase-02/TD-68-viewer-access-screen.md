# [TD-68] A screen to give and take back read-only access to an account

| Field | Value |
|---|---|
| ID | TD-68 |
| Phase | 2: Backend and owner dashboard |
| State | **READY** (marked by Claude Web on 28 Dec 2026), built and reviewed the same day; the owner approved the merge |
| GitHub | #448 |
| Labels | `priority:medium`, `type:feature`, `area:frontend` |
| Depends on | S2-13a (DONE), S2-13b (#110, DONE) |
| Requirements | FR-02, ADR-012 |

## Objective
An account owner can let another existing user look at their account, and end that at any time.

## Business justification
The right exists since S2-13a, but it can be used only by calling the API by hand.

## Background
VERIFIED on 28 Dec 2026: `POST /api/v1/accounts/{account_id}/viewers` grants and revokes with a security key. No page calls it, and no read lists who has access now.

Decision of the owner, 8 Dec 2026: giving access never tells whether an address has a login. A list of memberships would tell exactly that, so the list holds what the account owner gave: each address and since when.

## Detailed instructions
1. Add a read for the account owner: who may look, and since when.
2. Add the list, "give access" and "end access" to the settings, each with the security key.
3. Say plainly that a viewer sees balances and trades and can change nothing.

## Scope
**In:** The list read, the page, tests.
**Out:** New roles; access to keys; inviting somebody who has no login. Any live mode, production credential or host, real money, risk-limit change or cloud spend.

## Files or components (hypotheses until refined)
`api/src/tradeapi/admin/routes.py`, `web/src/features/settings/`

## Dependencies
S2-13a (DONE), S2-13b (#110, DONE).

## Security considerations
The answer to an unknown email address must not tell whether that person has a login. Only the account's own list is ever returned.

## Testing requirements
- Grant, revoke, twice the same, unknown user, another account.
- A viewer whose access ended is refused on the next request.

## Acceptance criteria
- [x] The owner of an account can see, give and end access without the API.
- [x] A viewer can change nothing, tested on every changing route.

## Definition of done
`docs/quality/DEFINITION_OF_DONE.md`, with evidence from real runs and a progress register entry.

## Documentation updates
SECURITY_CONTROLS, SYSTEM_ARCHITECTURE endpoint table.

## Deliverables
The change, its tests and the documents above.

## Pull request requirements
Its own small draft PR from the template, every section filled.

## Risks and rollback
Medium: it shows balances to another person. Revert the page; the API stays.

## Owner approvals
Critical: access rights. The owner's "merge N". Filing this issue authorises nothing (A25).
