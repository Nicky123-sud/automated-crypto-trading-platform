# [S2-25] Admin view: see open invitations and withdraw one

| Field | Value |
|---|---|
| ID | S2-25 |
| Phase | 2: Backend and owner dashboard |
| State | **REFINED**, filed 29 Dec 2026 (owner's request for a complete admin side). READY once Claude Web marks it |
| GitHub | #491 |
| Labels | `priority:medium`, `type:feature`, `type:security`, `area:backend`, `area:frontend` |
| Depends on | S2-13b (#110, DONE) |
| Requirements | FR-02, ADR-012 |

## Objective
The platform owner sees which invitations are still open and can withdraw one that was sent by mistake.

## Business justification
An invitation sent to the wrong person cannot be taken back today; it works until it is used or runs out.

## Background
VERIFIED at `0d24a6b`: `POST /api/v1/platform/invitations` makes an invitation and shows its link once. No route lists or withdraws one. The database keeps only a keyed hash of the invited address, and the pending account name, encrypted, until the invitation is used or runs out (at most 72 hours).

## Detailed instructions
1. Add `GET /api/v1/platform/invitations`: id, the pending account name, when it was made, when it runs out. Open ones only. The address is not stored, so the page says so; do not start storing it.
2. Add `POST /api/v1/platform/invitations/{id}/withdraw` with step-up (new action, phrase WITHDRAW INVITATION). It makes the token useless at once and clears the pending name.
3. Show the list under the invitation form on the Users page, with **Withdraw** on each line.
4. Accepting a withdrawn invitation gives the same answer as an unknown one.

## Scope
**In:** the steps above, their tests and documents.
**Out:** Sending email; storing the invited address; public sign-up; new roles. Any live mode, production credential or host, real money, testnet order, risk-limit change or cloud spend.

## Files or components (hypotheses until refined against the code)
`api/src/tradeapi/admin/`, `api/src/tradeapi/owner/stepup.py`, `db/migrations/versions/` (next free number), `web/src/features/invitations/`

## Dependencies
S2-13b (#110, DONE).

## Security considerations
The token and the link are never shown again. A withdrawal and an acceptance at the same moment: exactly one wins, decided under a row lock. Both routes are `platform_owner` only and the withdrawal is audited.

## Testing requirements
- Withdraw, then accept: refused with the same answer as an unknown link.
- Withdraw and accept at the same time: one wins.
- Withdraw a used, an expired and an unknown invitation.
- The permission matrix covers both routes.

## Acceptance criteria
- [ ] Open invitations are listed with their end time.
- [ ] A withdrawn invitation cannot be used.
- [ ] No answer holds a token or an email address.

## Definition of done
`docs/quality/DEFINITION_OF_DONE.md`, with evidence from real runs and a progress register entry.

## Documentation updates
SECURITY_CONTROLS, SYSTEM_ARCHITECTURE endpoint table, THREAT_MODEL.

## Deliverables
The change, its tests and the documents above.

## Pull request requirements
Its own small draft PR from the template, every section filled.

## Risks and rollback
Low. Revert the page and the routes; invitations still run out by themselves.

## Owner approvals
Critical: sign-in and access rights, and a migration. The owner's "merge N". Filing this issue authorises nothing (A25).
