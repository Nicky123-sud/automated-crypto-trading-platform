# [S2-28] Anyone may apply for an account; nobody gets in before the platform owner approves

| Field | Value |
|---|---|
| ID | S2-28 |
| Phase | 2: Backend and owner dashboard |
| State | **READY for step 1 only, the ADR** (marked by Claude Web on 29 Dec 2026). The code becomes READY once the owner has merged that ADR and #490, #491, #492 and #499 are in. The switch stays off (see "Before it goes live") |
| GitHub | #500 |
| Labels | `priority:high`, `type:feature`, `type:security`, `area:backend`, `area:frontend` |
| Depends on | S2-24 (#490), S2-25 (#491), S2-26 (#492), S6-18 (#499, the mail sender) |
| Requirements | FR-01, FR-02, NFR-03, ADR-012 (point 7 changes), A27, A50, O22 |

## Objective
A person without an invitation can apply for an account on a public page. They get no login and no access until the platform owner approves them.

## Business justification
The owner wants people to be able to ask for an account themselves, and to keep the decision about each one.

## Background
**Decision (owner).** On 29 Dec 2026 (17:06 UTC) the owner chose "Anyone applies, you approve" on a decision card asking "Who should be able to create an account?" The card said beside it that joining by the public brings legal duties and more attack risk, that it should not go live before the lawyer agrees, and that it means new work and a security review. It changes "onboarding is invite-only" and "there is no public sign-up in v1" (ADR-012, point 7; A27). Everything else in ADR-012 stays: each person's own exchange account, no pooled or held money, and point 8 for real money.

VERIFIED at `0d24a6b`: the only way in is an invitation (`POST /api/v1/platform/invitations`, then `/invite`), which makes the login and the account when it is accepted. Nothing public takes an application.

## Detailed instructions
1. **First, an ADR** (ADR-021) that amends ADR-012 point 7, with a decision register row and an update of the threat model. The owner approves it by merging. No code before that.
2. **Apply** (`/apply`, public): email address and the name for the account. No password, no exchange key, no identity papers, no free text. The page says that an application is not an account, that the platform never holds money, and links the risk notice and the privacy notice.
3. **Check the email:** a one-time link through the S6-18 sender. Only a confirmed application reaches the platform owner. An unconfirmed one is deleted after 24 hours.
4. **The same answer always** (A50): the page never tells whether an address already has a login, an application or a refusal.
5. **Limits:** per IP, per address, and a ceiling on open applications. At the ceiling the page says that applications are paused. No outside captcha service without the owner's approval.
6. **Decide:** a list in the admin view with **Approve** and **Refuse**, each with the security key and a typed phrase, and a card on the admin home. Approving sends an ordinary invitation, so the person makes their password and authenticator on the existing `/invite` page. Until then no user, account, session or row-level access exists.
7. **Personal data:** address and name are encrypted like a user's; refused applications are deleted after 30 days (a proposal; the privacy notice must say the same). Erasure covers applications.
8. **A switch, off by default,** that only the server's configuration can turn on. While it is off, `/apply` says that accounts are by invitation, and the route refuses.

## Before it goes live
The switch stays off on any public address until all of these are recorded:
- [ ] The security review of this change passed (S7-06 #98 and S7-07 #99 include it).
- [ ] The lawyer agreed to applications from the public, and to the terms, privacy notice and risk notice (#101, #304, O22).
- [ ] The owner said in writing to turn it on.

An approved applicant may use practice mode only. Real money for anyone but the owner still needs ADR-012 point 8.

## Scope
**In:** the steps above, one migration, tests and documents.
**Out:** automatic approval, identity checks (KYC), payment or fees, sign-in with Google or others, advertising. Any live mode, production credential or host, real money, risk-limit change or cloud spend.

## Files or components (hypotheses until refined against the code)
`docs/adr/`, `api/src/tradeapi/applications/` (new), `api/src/tradeapi/owner/stepup.py`, `db/migrations/versions/` (next free number), `web/src/app/apply/` (new), `web/src/features/applications/` (new), `web/src/proxy.ts`

## Dependencies
S2-24 (#490), S2-25 (#491), S2-26 (#492) and S6-18 (#499) to build it; the list above to switch it on.

## Security considerations
- A new public route that writes to the database and sends email: flooding, mailing strangers, address probing and stored script in the name are each covered by a limit or a check, and a test.
- An applicant is not a user: no session, no role, no read. The permission matrix proves it.
- Only the platform owner decides; approving needs the security key. Audited without address or name.
- One running bot per account does not exist yet (#330); approving many people must not start bots.

## Testing requirements
- New, repeated, already registered, refused and invited addresses: identical answers and no difference in time.
- Each limit, the ceiling, the expiry and the deletion after refusal.
- An applicant, confirmed or not, is refused on every signed-in route.
- Approve and refuse at the same moment: exactly one wins.
- With the switch off, the route refuses and stores nothing.
- Browser: apply, confirm from the local mailbox, approve, accept, sign in; phone and desktop; accessibility.

## Acceptance criteria
- [ ] The ADR is merged by the owner.
- [ ] A person can apply and confirm their email, and has no access before approval.
- [ ] The platform owner can approve or refuse in the admin view.
- [ ] The switch is off by default, and a test proves it.

## Definition of done
`docs/quality/DEFINITION_OF_DONE.md`, with evidence from real runs and a progress register entry. Switching it on is a separate step with its own approval.

## Documentation updates
ADR, decision register, THREAT_MODEL, SECURITY_CONTROLS, SYSTEM_ARCHITECTURE endpoint table, RUNBOOK, data map (#304).

## Deliverables
The ADR, the change, its tests and the documents above.

## Pull request requirements
The ADR in its own pull request, then small draft PRs from the template, every section filled.

## Risks and rollback
High: it opens the platform to strangers. Turn the switch off; invitations keep working.

## Owner approvals
Critical (architecture, sign-in, a migration): the owner's "merge N" for the ADR and for each change. Going live needs the separate approval above. Filing this issue authorises nothing (A25).
