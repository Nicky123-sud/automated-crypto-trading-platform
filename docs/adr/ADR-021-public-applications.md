# ADR-021 Anyone may apply for an account; the platform owner decides about each one

**Status:** Direction approved by the owner on 29 Dec 2026, 17:06 UTC: on the decision card "Who should be able to create an account?" the owner chose "Anyone applies, you approve" (register A86). The details below are Provisional until the owner merges the pull request that carries this record (S2-28 step 1, #500). It is a document only: no code, no migration, and nothing is switched on by merging it.

**Amends** ADR-012, point 7 ("Onboarding is invite-only. There is no public sign-up in v1."). Every other point of ADR-012 stays, above all: each person's own exchange account, nothing pooled or held (1), isolation in the database (3), and the conditions for anybody else's real money (8).

**Context.**
- Today the only way in is an invitation. The platform owner types an address, gets a one-time link and sends it. The login and the account are made only when the person accepts it (S2-13a).
- The owner wants people to be able to ask, and to keep the decision about each of them.
- An open form is the first public route that stores something and sends email. The card said that the public brings legal duties and more risk of attack, and that it should not go live before the lawyer agrees.

**Decision.**
1. **An application is a request, not an account.** A public page, `/apply`, takes an email address and a name for the account, and nothing else: no password, exchange key, identity paper or free text. An applicant has no user, account, session, role or data access of any kind.
2. **The address is confirmed first.** The page sends a one-time link to it (the mail sender of S6-18, #499). Only a confirmed application reaches the platform owner. An unconfirmed one is deleted after 24 hours.
3. **The platform owner decides**, in the admin view, with the security key and a typed phrase, for one application at a time. There is no automatic approval, and no platform administrator can decide.
4. **Approving sends an ordinary invitation.** Everything after that is the existing path: 72 hours, one use, own password and authenticator, an account that starts halted. So there is one place where logins are made, not two. An approved person may use practice mode only.
5. **The page gives nothing away (A50).** Its answer is the same, and takes the same work, for a new, repeated, registered, invited or refused address. Only the mailbox itself learns more: if the address already has a login, its email says that and holds no link to apply.
6. **Limits.** Per client address, per email address (one email in 24 hours, whatever happens), and a ceiling on open applications. At the ceiling the page says that applications are paused. If the limits cannot be read, the route refuses. No outside captcha service without the owner's approval.
7. **Personal data.** Address and name are encrypted with a key of the application's own, wrapped like a user's (TD-07). A refused application is deleted 30 days after the refusal, an approved one when its invitation is used, withdrawn or has run out. The audit log keeps the decision without address or name. Erasure covers applications. The 30 days are a proposal: the lawyer may change them, and the privacy notice must say the same.
8. **A switch, off by default.** Only the server's configuration can turn it on; no page and no role can. While it is off, the route refuses and stores nothing, and the page says that accounts are by invitation.

**Before the switch is turned on for a public address**, all three are recorded:
- the security review of this change passed (S7-06, S7-07);
- the lawyer agreed to applications from the public, and to the terms, privacy notice and risk notice (#101, #304, O22);
- the owner said so in writing. Merging this record or the code is not that approval.

**Options.**

| Option | For | Against |
|---|---|---|
| (a) Invitations only, as today | Smallest attack surface | People cannot ask; the owner must know every address beforehand |
| (b) **Anyone applies, the owner approves (chosen)** | The owner keeps every decision; strangers get no access | A public form, email to unknown addresses, personal data of people who never join |
| (c) Open sign-up | Least work for the owner | Unknown people inside the system at once; the largest legal and security burden. Not chosen |

Two smaller choices inside (b):
- *Make a disabled user at once, enable it on approval:* rejected. Every check would have to know a third kind of user, and one mistake would let an applicant in.
- *Let the applicant choose a password on the form:* rejected. The platform would hold sign-in details of people who were never let in.

**Consequences.**
- The threat model gets a row for the public route (B-38) before the code, and the change is in the scope of the security review and the penetration test.
- "Invite-only" in CLAUDE.md, the master specification and the requirements stays true while the switch is off. Those texts change with the pull request that turns it on.
- The website's sentence about access is in one place and changes at the same moment (S2-27).
- Approving a person starts no bot. One bot for each account is separate work (S4-25, #330).
- Going back: turn the switch off. Invitations keep working, and waiting applications run out by the same deletion rules.

**Evidence needed from the code (S2-28 step 2).** Identical answers and timing for the five kinds of address; each limit and the ceiling; deletion on time; an applicant refused on every signed-in route; approve and refuse at the same moment have one winner; with the switch off nothing is stored; the whole path in a browser with the local mailbox.
