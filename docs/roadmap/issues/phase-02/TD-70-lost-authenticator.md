# [TD-70] A user who lost their authenticator can get back in safely

| Field | Value |
|---|---|
| ID | TD-70 |
| Phase | 2: Backend and owner dashboard |
| State | **SPEC**, filed 28 Dec 2026 after the owner asked what is still missing. Not READY: Claude Web refines it against the code and marks it READY |
| GitHub | #450 |
| Labels | `priority:medium`, `type:feature`, `area:backend`, `area:frontend` |
| Depends on | TD-54 (#381, DONE) |
| Requirements | FR-01, NFR-03 |

## Objective
A user without their authenticator app gets a new one after the platform owner has checked who they are.

## Business justification
A lost phone locks a user out of their account. They could then not stop their own bot.

## Background
TD-54 built the one-time link for a forgotten password and left a lost authenticator out. VERIFIED on 28 Dec 2026: only the platform owner's own login can be reset, with `.\afrikafx.cmd owner --reset`.

## Detailed instructions
1. Decide the way with the owner: a one-time link as in TD-54, printed recovery codes, or both. Write it as a short decision first.
2. Build it with a security key step by the platform owner, a short life and a single use.
3. End every session of that user, record it in the activity log, and show the user that it happened.

## Scope
**In:** Users other than the platform owner.
**Out:** Email delivery; a lost security key; a reset of the platform owner from the browser. Any live mode, production credential or host, real money, risk-limit change or cloud spend.

## Files or components (hypotheses until refined)
`api/src/tradeapi/auth/`, `api/src/tradeapi/admin/`, `web/src/features/password-reset/`

## Dependencies
TD-54 (#381, DONE).

## Security considerations
This is the way an attacker would try to get past the second factor. The password alone must never be enough, and the link must never replace the owner's check of the person.

## Testing requirements
- Expired, used and foreign links; two at once; an old code after the change.
- Every session ends; the log holds who allowed it.

## Acceptance criteria
- [ ] No single stolen item gives access.
- [ ] A user is back in with a new authenticator, and the old one no longer works.

## Definition of done
`docs/quality/DEFINITION_OF_DONE.md`, with evidence from real runs and a progress register entry.

## Documentation updates
SECURITY_CONTROLS, THREAT_MODEL, RUN_IN_BROWSER.

## Deliverables
The change, its tests and the documents above.

## Pull request requirements
Its own small draft PR from the template, every section filled.

## Risks and rollback
High if done badly. Until it exists the owner disables the user and invites them again.

## Owner approvals
Critical: sign-in. The owner chooses the way and gives "merge N". Filing this issue authorises nothing (A25).
