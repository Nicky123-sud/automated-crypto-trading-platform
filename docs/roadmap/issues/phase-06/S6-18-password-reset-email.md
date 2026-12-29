# [S6-18] Forgotten password: the person asks for a reset link and gets it by email

| Field | Value |
|---|---|
| ID | S6-18 |
| Phase | 6: Paper trading and operational monitoring |
| State | **READY** to build and test with the local mailbox (marked by Claude Web on 29 Dec 2026). Sending real email stays off until the owner approves the service |
| GitHub | #499 |
| Labels | `priority:high`, `type:feature`, `type:security`, `area:backend`, `area:frontend` |
| Depends on | TD-54 (#381, DONE). To send real email: S6-01 (#83), the domain (S6-17, #494) and the owner's approval of the email service |
| Requirements | FR-01, NFR-03, A50, ASVS 2.5.x |

## Objective
Before the platform goes online, a person who forgot their password can ask for a reset link on the sign-in page and receives it by email, without waiting for the platform owner.

## Business justification
Today only the platform owner can make a reset link and must hand it over. A person who forgets their password while the owner is away stays locked out.

## Background
**Decision (owner, 29 Dec 2026, 16:59 UTC, project chat).** Asked "Automatic emails would need an email service. Do you want that added before going online?", the owner answered "yes sure". This changes the choice of 25 Dec 2026 recorded in TD-54 (a link from the platform owner, no link by email, no self-service). It approves the feature, not an email account and not a cost. The decision register row comes with the pull request that builds this.

VERIFIED at `0d24a6b`: `api/src/tradeapi/admin/password_reset.py` makes the link (256-bit token, stored only as an HMAC, one use, 24 hours, a new link replaces the old one) and `POST /api/v1/auth/reset-password` uses it. Setting the new password also needs the email and a fresh authenticator code, and five wrong codes end the link. The code sends no email anywhere.

**Email service, prices read on 29 Dec 2026.**

| Service | Cost | For this use |
|---|---|---|
| **Amazon SES, pay as you go (recommended)** | $0.10 per 1,000 emails, no monthly fee ([prices](https://aws.amazon.com/ses/pricing/)) | Same AWS account as the platform (#83), so sending can use a role instead of a stored key. Already the choice of S6-04 for alerts |
| Resend, free plan | $0 up to 3,000 emails a month and 100 a day; then $20 a month ([prices](https://resend.com/pricing.md)) | Quick to set up, but one more company, a stored key, and it keeps data for 30 days |

## Detailed instructions
1. `POST /api/v1/auth/forgot-password` (public, CSRF): takes an email address. The answer is always the same, in the same time, whether or not the address has a login (A50): "If this address has a login, a link is on its way."
2. For a real, active user it makes the same kind of link as TD-54, but valid for **30 minutes** (a proposal; the owner accepts it by merging). Nothing is made for a disabled or erased user, or for the platform owner, who keeps the `owner --reset` command.
3. Making and sending happen after the answer, outside the request, so that neither the time nor an error tells anything. The raw token is never written to the database or a log in readable form: if the job between the answer and the email is stored, the token in it is encrypted and removed after sending.
4. Limits: per address, per IP and in total per day. Asking again within a few minutes sends nothing new and does not end the first link. A link the platform owner made is never replaced by this route.
5. The link's address comes from the configured origin, never from the request. The token stays behind the `#`.
6. `reset-password` does not change: email, new password (leaked ones refused) and a fresh authenticator code are still needed. The email alone never opens an account.
7. After a password change, send a short email saying that it happened, with no link in it.
8. The mail sender sits behind an interface: a local mailbox file for development and tests, and SES for the deployed platform. It is **off until the owner configures it**; while it is off, the sign-in page keeps today's words ("Ask the person who invited you for a reset link").
9. The sign-in page gets **Forgot password?**; the platform owner's link on the Users page stays for people whose email does not work.

## Scope
**In:** the steps above, one migration if needed (0054), tests and documents.
**Out:** opening an account with an email service, or any cost; a lost authenticator (TD-70 stays with the platform owner); marketing email; invitations by email. Any live mode, production credential or host, real money, risk-limit change or cloud spend.

## Files or components (hypotheses until refined against the code)
`api/src/tradeapi/auth/`, `api/src/tradeapi/admin/password_reset.py`, `api/src/tradeapi/mail/` (new), `web/src/features/password-reset/`, `web/src/app/login/`, `infra/compose/`

## Dependencies
TD-54 (#381, DONE) to build it. To switch it on: S6-01 (#83), the domain (S6-17, #494) with SPF, DKIM and DMARC records, and the owner's approval of the service.

## Security considerations
- At least as strong as today: somebody who can read the person's mailbox still needs their authenticator.
- Address probing, flooding a mailbox and ending somebody's valid link are each covered by a limit and a test.
- The email holds no name, balance or account detail. The service sees the address and the link, which is why the link is short-lived and never enough alone.
- No sending key in Git or in GitHub Actions; on AWS a role that may only send, from one address.
- Every request, sending and use is audited without the address or the token.

## Testing requirements
- Known, unknown, disabled, erased and platform-owner addresses: identical answers, and the time does not depend on which.
- Each limit; a second request; a request while a platform owner's link is open.
- A forged `Host` header does not change the link.
- The token appears in no log, audit row or plain database column.
- Mail service down: same answer, an alert for the platform owner, no crash.
- Browser: forgotten, email from the local mailbox, new password, code, sign in.

## Acceptance criteria
- [ ] A person resets their password with the emailed link and their authenticator, without the platform owner.
- [ ] Nobody can learn from the page whether an address has a login.
- [ ] A link without the right authenticator code changes nothing.
- [ ] Before going online: one real email arrives from the owner's domain (needs the approvals above).

## Definition of done
`docs/quality/DEFINITION_OF_DONE.md`, with evidence from real runs and a progress register entry.

## Documentation updates
SECURITY_CONTROLS, THREAT_MODEL, RUNBOOK, SECRETS_MANAGEMENT, decision register, endpoint table in SYSTEM_ARCHITECTURE.

## Deliverables
The change, its tests and the documents above.

## Pull request requirements
Its own small draft PR from the template, every section filled.

## Risks and rollback
Medium: a new public route next to sign-in. Switch the sender off; the platform owner's link keeps working.

## Owner approvals
Critical (sign-in, and a migration if needed): the owner's "merge N". Separately: the email service account and its cost. Filing this issue authorises nothing (A25).
