# [TD-70] A user who lost their authenticator can get back in safely

| Field | Value |
|---|---|
| ID | TD-70 |
| Phase | 2: Backend and owner dashboard |
| State | **READY** (marked by Claude Web on 28 Dec 2026), built and reviewed the same day; the owner approved the merge |
| GitHub | #450 |
| Labels | `priority:medium`, `type:feature`, `type:security`, `area:backend`, `area:frontend` |
| Depends on | TD-54 (#381, DONE) |
| Requirements | FR-01, NFR-03, A39, A50 |

## Objective
A user without their authenticator app gets a new one after the platform owner has checked who they are.

## Business justification
A lost or broken phone locks a user out of their account for good, and today nobody can undo that without losing the account.

## Background (each statement checked in the code)
- Signing in always needs the password and an authenticator code. The link of TD-54 needs a code as well, so it cannot help here.
- An authenticator is written in two places only: when an invitation is accepted, and by the command `bootstrap_owner` for the platform owner (`.\afrikafx.cmd owner --reset`). There is no way to replace the one of any other user, not even for a person who still has the old one and buys a new phone.
- **"Disable the user and invite them again" does not work**, although the first text of this ticket said so. An invitation for an email that already has a user ends as `email_taken` (0009). Only erasing the user frees the email. That cannot be undone, and the person then starts with a new, empty account.
- The locked-out person cannot sign in to stop their bot. A session that is still open keeps working until it ends (12 hours, or 30 minutes without use), and stopping needs their security key, not a code. Without a session the platform owner can stop it: disabling the account sets its halt (L2, 0008), and a platform stop halts everyone.
- Someone who gets hold of a login **without** a registered security key can register a key of their own with one authenticator code, and can then approve everything. With an active key, a new key needs the old one first. So a new authenticator is the most powerful thing that can be handed out for a login that has no key yet.
- Lost security keys have their own way back already: `bootstrap_owner webauthn-reset --email`, on the owner's computer, for any user (RUNBOOK).

## Detailed instructions
1. **Making the link.** `POST /api/v1/platform/users/{id}/authenticator-reset`: platform owner, admin view, a step-up of its own (`platform.user.totp_reset`, phrase `RESET AUTHENTICATOR`) bound to the user id. As in TD-54: a 256-bit token shown once and stored as its HMAC, one open link per user, a new link replaces the earlier one. Refused for a platform owner, a disabled and an erased user. It works for **1 hour** (a proposal, shorter than TD-54's 24 hours because it replaces a factor; the owner accepts it by merging).
2. **The dialog tells the platform owner what to check first**, before the key is asked: speak to the person by a way you already know, not one given in the request; never act on an email or a message alone.
3. **Using the link.** A public page like `/reset`: the token comes after the `#`, leaves the address at once and is kept in memory only. The person gives their email and **current password**, and, if the login has an active security key, **confirms with that key**. Only then does the page show the new authenticator secret, once. The change happens when the person types a code from the new app. Until then the old authenticator keeps working and nothing is replaced.
4. The challenge of the security key is bound to a session today, and there is none here. It has to be bound to the open link instead. The existing binding for signed-in users does not change.
5. One transaction: the new secret replaces the old one, the last used time step is cleared, the link is used up, and every session and remembered device of the user ends. The person is not signed in; they sign in with the new app. The user's lock (`auth_lock_user`) is taken first, as for every sign-in change.
6. Every refusal is the same answer after the same work (A50), under the sign-in throttle. The fifth wrong try ends the link.
7. **A password link and an authenticator link never exist together for one user.** Making one ends the other, and neither can be made within 24 hours after the other was used. Otherwise two links in the same hands would give the whole login to whoever holds them. A person who lost both waits a day between the two steps.
8. Any change of the password, and disabling or erasing the user, ends the open link (a trigger, as in 0032).
9. Making, using and refusing a link are audited without token, email, secret, code or password. After the next sign-in the user sees that the authenticator was changed, and when.
10. The sign-in page says at the code step: "Lost your authenticator? Ask the person who invited you."

## Scope
**In:** users other than the platform owner; one migration, two routes, one page, one button on the Users page.
**Out:** email or SMS; a lost security key (its command exists); the platform owner's own reset from the browser; any way to skip the code; changing the authenticator while the old one still works (worth a small ticket of its own, for people who buy a new phone). No live mode, production credential or host, real money, risk-limit change or cloud spend.

## Files or components
A migration in the pattern of 0032; `api/src/tradeapi/admin/` (next to `password_reset.py`); `api/src/tradeapi/auth/`; `api/src/tradeapi/owner/stepup.py` and `ceremony` (the challenge bound to a link); `web/src/features/password-reset/` or a neighbour, and the Users page.

## Dependencies
All merged.

## Security considerations
This is the way an attacker would try to get past the second factor.

| Someone has only | What stops them |
|---|---|
| the link | the password, and the security key |
| the password | the link needs the platform owner and their key |
| the link and the password | the user's security key. **For a login without a key, only the platform owner's check of the person** |
| the platform owner's login and key | the user's password and key; the audit log and the notice show it |

## Testing requirements
- Database: only `api_app` may call the functions; one use under two calls at once; expiry by the database clock; a newer link ends the older; the password link and this one exclude each other, one second before and after 24 hours.
- API: every refusal is byte-identical; wrong password, wrong, missing and foreign key, wrong code; the fifth wrong try; an old code after the change; a code used twice; sessions and devices end; the throttle; the permission matrix.
- The secret is shown only after password and key, and is found in no log, audit row or address.
- Browser, with a real software key: lost, link, new authenticator, sign in; the old app is refused.

## Acceptance criteria
- [ ] No single stolen item gives access: neither the link, nor the password, nor a session.
- [ ] A user is back in with a new authenticator and the same account, and the old one no longer works.
- [ ] A login with a security key cannot be given a new authenticator without that key.
- [ ] Only the platform owner, with their security key, can make the link.
- [ ] The log holds who allowed it and when, and the user is told.

## Definition of done
`docs/quality/DEFINITION_OF_DONE.md`, with evidence from real runs and a progress register entry.

## Documentation updates
SECURITY_CONTROLS, THREAT_MODEL, RUNBOOK (what to check before making a link), RUN_IN_BROWSER, DATABASE_ARCHITECTURE, a decision register row with the owner's two answers.

## Deliverables
The change, its tests and the documents above.

## Pull request requirements
Its own draft PR from the template, every section filled.

## Risks and rollback
High if done badly. To roll back, revert the change; the downgrade drops the table and open links stop working. Until it exists there is no way back that keeps the account.

## Two choices for the owner
**Answered by the owner on 28 Dec 2026 (A77): a one-time link from the platform owner, and yes, their own security key as well.** The choices as they were asked:

**1. How does a person get back in?**
- **A one-time link from you (recommended).** The same way you chose for forgotten passwords: you check who the person is and make the link with your security key. Nothing has to be kept safe beforehand.
- Printed recovery codes. Each person gets a list of codes when they join and keeps it on paper. They need nobody, but whoever finds the paper and knows the password is in, and people who already joined have no list.
- Both. The most convenient, with two ways to protect.

**2. Must the person also use their own security key, if they have one?**
- **Yes (recommended).** A tricked platform owner is then not enough to give a login away. A person who lost the phone and the key needs the existing command on your computer first.
- No. Your check of the person and their password are enough. That is quicker for someone whose key was lost with the phone, but one mistake then opens the login.

## Owner approvals
Critical: sign-in and a migration. The owner chooses and gives "merge N". Filing or refining this ticket authorises nothing (A25).
