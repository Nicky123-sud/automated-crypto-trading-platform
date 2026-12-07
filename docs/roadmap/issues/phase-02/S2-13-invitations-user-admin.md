# [S2-13] Invitations and user administration (multi-user)

| Field | Value |
|---|---|
| ID | S2-13 |
| Phase | 2: Backend and owner dashboard |
| State | SPEC: Phase 2 is approved (A26). Claude Web refines this ticket to the full standard (docs/EXECUTION_PROTOCOL.md, section 6) before it can be READY |
| GitHub | #110 (published 3 Dec 2026; Phase 2 approved, A26) |
| Labels | `priority:critical`, `type:feature`, `type:security`, `area:backend`, `area:frontend` |
| Depends on | S2-04, S2-05 |
| Requirements | NEW-8 (multi-user, ADR-012), FR-01, FR-02 |

## Objective
Let the platform owner invite a person to the platform. The invited person creates their own login (password, TOTP, hardware key) and gets their own trading account. Let the platform owner disable a user or account.

## Business justification
Other people will use the platform for their own trading (A27). Invite-only onboarding (ADR-012) keeps control of who joins, and needs no public sign-up surface to attack.

## Technical requirements
- `POST /api/v1/platform/invitations` (platform owner, with step-up): takes an email and an account role.
  - Creates a single-use token (256-bit random), stored hashed, which expires after 72 hours.
  - The invitation link is shown once to the platform owner. Email delivery comes later (S6 alerts); until then the owner sends the link themselves.
- `POST /api/v1/auth/accept-invitation`: token, password, TOTP enrolment and hardware-key registration.
  - Creates the user, a new account (for the `account_owner` role) and the membership.
  - The token is consumed atomically.
- `POST /api/v1/accounts/{own}/viewers`: an account owner, with step-up, grants or revokes read-only access to their own account for an existing user.
- `PATCH /api/v1/platform/users/{id}` (platform owner, with step-up): disable or enable a user. Disabling revokes all of their sessions at once.
- Disabling an account also sets that account's halt.
- Web: an invitation screen for the platform owner, the acceptance flow, and a users list showing status only, with no balances.
- Every action is audited with its actor and account.

## Implementation scope
**In:** invitations, acceptance, viewer grants, disable and enable, the screens, tests.
**Out:** email delivery, self-service sign-up (excluded by ADR-012), exchange keys (S2-14).

## Files or components
`api/src/tradeapi/accounts/`, `api/tests/accounts/`, `web/app/(platform)/users/`, `web/app/invite/`.

## Dependencies
S2-04 (RBAC with scopes), S2-05 (step-up).

## Security considerations
- No fabricated or demonstration values presented as live account data (owner rule, 7 Dec 2026; see Acceptance criteria).
- Invitation tokens: hashed, single-use, expiring, constant-time lookup, rate-limited.
- Acceptance cannot attach the new user to an existing account other than the one the invitation names.
- The users list shows no other user's financial data.
- Real emails never appear in tests or fixtures (public repository).

## Testing requirements
- Unit tests:
  - token lifecycle: valid, expired, reused and tampered tokens;
  - an expired or reused token creates nothing.
- Integration: invite, accept, log in, see only your own account.
- Matrix: only the platform owner can invite or disable.
- Revocation: disabling a user ends their live sessions within one request.
- e2e: two invited users cannot see each other's accounts.

## Acceptance criteria
- **Owner rule (7 Dec 2026, 15:22 UTC): real data only.** Every metric, balance, price and status shown comes from an actual backend interface. No fabricated or demonstration value is ever shown as live account data. Where no data exists the screen shows an explicit empty or "no data" state; sample data, only where unavoidable, is visibly labelled as sample and never styled or worded as live. Every value carries its source label (live, testnet, simulated/dry-run, unavailable). A test proves that with the backend returning nothing, no number appears.
- An invited user can create their login and sees an empty account of their own.
- A reused or expired token is refused, and the refusal is audited.
- A disabled user's next request fails with 401.
- Cross-account tests pass.

## Definition of done
Global definition of done ([DEFINITION_OF_DONE.md](../../../quality/DEFINITION_OF_DONE.md)).

## Documentation updates
`docs/security/SECURITY_CONTROLS.md` (onboarding), `docs/operations/RUNBOOK.md` (how to invite and disable a user), progress register.

## Pull request expectations
Branch `feat/<issue>-invitations`; detailed review (auth and security).

## Risks and rollback
Medium: onboarding is an auth surface. Rollback: revert the PR. Accounts already created stay, disabled.
