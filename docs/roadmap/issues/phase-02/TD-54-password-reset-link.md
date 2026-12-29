# [TD-54] Forgotten password: a one-time link from the platform owner

| Field | Value |
|---|---|
| ID | TD-54 |
| Phase | 2: Backend and owner dashboard |
| State | **DONE** (PR #407, `29b637f`) |
| GitHub | #381 |
| Labels | `priority:medium`, `type:feature`, `type:security`, `area:backend`, `area:frontend` |
| Depends on | TD-31 Part A (#254), S2-13b (#110) |
| Requirements | FR-01, ADR-012, A50; OWASP ASVS 4.0.3 L2 2.5.1 to 2.5.6 |

## Objective
A person who forgot their password sets a new one with a link the platform owner creates, and still needs their authenticator code.

## Business justification
Only the platform owner can recover a login today, with a command on their own computer. Anyone else who forgets their password is locked out for good.

## Background
VERIFIED on 25 Dec 2026: `bootstrap_owner --reset` works for the platform owner only. The invitation (S2-13a) already has every part this needs: a 256-bit token shown once and stored as an HMAC, one use, an expiry, and one answer for every refusal.

The owner chose this over a link by email (it needs an email service, S6-04) and over no reset page.

**Changed on 29 Dec 2026:** the owner wants the link sent by email before the platform goes online. That is S6-18 (#499); the link described here stays as the second way.

## Detailed instructions
1. `POST /api/v1/platform/users/{id}/password-reset`: platform owner, admin view, step-up `platform.user.password_reset` (phrase RESET PASSWORD) bound to the user id. It answers the link once. A new link replaces the user's earlier one. Refused for a platform owner (they use the command), a disabled user and an erased user.
2. The link works once and for **24 hours** (a proposal: shorter than an invitation's 72 hours, because the login already exists; the owner accepts it by merging).
3. `POST /api/v1/auth/reset-password`: public. Token, email, new password, authenticator code. Unknown, used, expired or replaced token, another email and a wrong code all get one identical answer after the same work (A50). It is throttled like a sign-in.
4. The fifth wrong code ends the link, so that a stolen link cannot be used to try codes for a day.
5. A success replaces the password, uses up the link, and ends every session and remembered device of that user, in one transaction. It does not sign the person in.
6. `/reset` page: like `/invite`, the token comes after the `#`, leaves the address at once and is kept in memory only.
7. The Users page gains "Reset password". The sign-in page says: "Forgot your password? Ask the person who invited you for a reset link."

## Scope
**In:** the steps above and one migration. **Out:** a lost authenticator, email delivery, self-service requests.

## Security considerations
- The link alone is not enough: the email and a fresh code are needed too.
- Creating and using a link are both audited, without token, email or password.
- The platform owner never learns the new password.

## Testing requirements
- Database: only `api_app` may call the functions; one use under two calls at once; expiry; a second link ends the first.
- API: every refusal is byte-identical; sessions and devices end; the throttle; the permission matrix.
- Browser: forgotten, link, new password, sign in; the old password is refused.

## Acceptance criteria
- [ ] A person with the link, their email and their authenticator sets a new password and signs in with it.
- [ ] The same link a second time, and a link without the right code, are refused with the same words.
- [ ] Only the platform owner, with a security key, can create a link.

### Evidence (25 Dec 2026, local)
| Criterion | Evidence |
|---|---|
| New password with link, email and code | `api/tests/admin/test_password_reset.py::test_the_link_sets_a_new_password_once_and_ends_every_session`; `web/e2e/password-reset.keys.spec.ts` |
| One use, and one answer for every refusal | `::test_every_refusal_is_the_same_and_changes_nothing` (seven cases, byte-identical), `::test_of_two_uses_at_once_exactly_one_succeeds` |
| Only the platform owner, with a security key | `::test_only_the_platform_owner_with_a_key_can_make_a_link`; `db/tests/test_password_resets.py` |

## Definition of done
`docs/quality/DEFINITION_OF_DONE.md`, with SECURITY_CONTROLS, RUNBOOK and a progress-register entry.

## Risks and rollback
Someone who takes over the platform owner's login and key could create a link, but still needs the person's authenticator. Rollback: revert; the migration's downgrade drops the table.

## Owner approvals
Critical (auth and a migration): the owner's "merge N".
