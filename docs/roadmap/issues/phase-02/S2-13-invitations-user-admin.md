# [S2-13] Invitations and user administration (multi-user)

| Field | Value |
|---|---|
| ID | S2-13 |
| Phase | 2: Backend and owner dashboard |
| State | REFINED (8 Dec 2026). READY when the owner names it in the Claude Code prompt (A38) |
| GitHub | #110 (published 3 Dec 2026; Phase 2 approved, A26) |
| Labels | `priority:critical`, `type:feature`, `type:security`, `area:backend`, `area:frontend` |
| Depends on | S2-04, S2-05 (both DONE); TD-03 (#127) and TD-10 (#161) first: stack on them while unmerged |
| Requirements | NEW-8 (multi-user, ADR-012), FR-01, FR-02 |

## Ticket control (full standard, EXECUTION_PROTOCOL.md section 6)

Refined by Claude Web on 8 Dec 2026 against `main` at `5836ef0`.

**Split (8 Dec 2026):** this ticket is now **S2-13a, the API and database only**. The screens (invitation form, acceptance flow, users list) move to **S2-13b**, after S2-05b, because the acceptance flow and every owner action need the hardware-key screens that S2-05b builds. Tests use simulated authenticators (the owner's 7 Dec decision for S2-05).

| Item | Value |
|---|---|
| Branch | `feat/110-invitations-api` |
| Owner approvals | Before starting: none. Before merging: **critical** (auth, RLS/grant migration, A34 and #125): the owner's "merge N" |
| New dependencies | None |
| Migration | Yes: the next free revision at implementation time (`0007` today; if another batch PR lands one first, renumber before merge). Only what the code needs: for example an `account_display_name` on `invitations`, and SECURITY DEFINER functions for the writes |
| Files (hypotheses, checked against `main` at `5836ef0`) | new `api/src/tradeapi/accounts/{routes,store}.py`, `api/src/tradeapi/app.py`, `api/src/tradeapi/auth/audit.py` (new actions), `api/src/tradeapi/owner/stepup.py` (reuse `step_up`), `db/migrations/versions/0007_*.py`, `api/tests/accounts/`, `api/tests/rbac/test_matrix.py`, `db/tests/test_isolation.py`, `api/openapi.json` |
| Facts from the code | `invitations` exists since 0002 (`email_hash`, `token_hash` unique, `invited_by`, `account_role`, `expires_at`, `used_at`); 0003 revoked INSERT/UPDATE on `invitations` and `account_memberships` from `api_app`; `users.disabled_at` and `accounts.status` exist; owner step-up is `step_up("<action>")` in `owner/stepup.py` |

### Decisions (refinement)
1. **Writes go through narrow SECURITY DEFINER functions** with a fixed `search_path` (the `record_auth_event` pattern), never by granting `api_app` INSERT or UPDATE again.
2. **Invitations are for new account owners only.** A viewer is always an existing user granted by the account owner (`POST /api/v1/accounts/{own}/viewers`). The invitation stores the new account's display name.
3. **Token:** 256-bit from `secrets`, shown once, stored as its HMAC (the existing `token_hash`), compared in constant time, single use (`used_at` set in the same transaction that creates the user), 72-hour expiry, and the `/auth` rate limit applies.
4. **Step-up:** inviting and disabling or enabling users need the platform owner's step-up; granting or revoking a viewer needs the account owner's step-up (the account owner registers a key during acceptance).
5. **Disabling** a user revokes every session in the same transaction; disabling an account also sets that account's halt (`halt_state` row for the account) and never clears it.
6. **O22:** invited users may use testnet and paper only until O22 is settled; nothing in this ticket enables live trading.

### Failure modes
| Failure | Behaviour |
|---|---|
| Expired, used, unknown or tampered token | 400 with one generic message; audited; nothing created |
| Two acceptances race for one token | Exactly one succeeds (row lock or unique update); the other gets the generic refusal |
| Redis down (rate limit) | 503, as for all `/auth` routes |
| Step-up missing or wrong | 403, audited, nothing changed |

### Tests
Unit (token lifecycle), database (functions only reachable as intended, RLS, cross-account), API (invite, accept, sign in, see only the new own account, viewer grant and revoke, disable ends sessions on the next request), RBAC matrix entries, captured logs with no token or email.

### Test commands
```sh
uv run ruff check . && uv run ruff format --check . && uv run mypy && uv run pytest -q
DATABASE_URL=postgresql+psycopg://<owner>:<pw>@127.0.0.1:5432/<db> REQUIRE_DB=1 uv run pytest -q db/tests api/tests
python .github/scripts/governance_check.py
```

### Acceptance criteria (S2-13a)
The API criteria below, proved by tests: an invited user creates a login and sees only their own empty account; a reused or expired token is refused and audited; a disabled user's next request gets 401; the cross-account tests pass. The screen criteria move to S2-13b.

### Evidence artefacts
CI run link; migration up and down output from the `database` job; test names.

### Rollback
Revert the PR; the migration's downgrade restores the previous grants and drops what it added.

## S2-13b: screens (refined 8 Dec 2026, after S2-05b)

Refined by Claude Web on 8 Dec 2026 against `main` at `41c510d`. Starts only after S2-05b is merged (the screens use its step-up dialog); until then it is queued, not blocked on a decision.

| Item | Value |
|---|---|
| Branch | `feat/110-invitation-screens` |
| Owner approvals | Before merging: **critical** (auth screens, A34 and #125): the owner's "merge N". Real-data rule: every value comes from the real API; no demo data shown as live |
| Migration, new dependencies | None |
| Files (hypotheses) | `web/app/(auth)/accept-invitation/`, `web/app/(owner)/users/`, `web/src/features/users/`, `web/src/api/schema.ts` (regenerated from `api/openapi.json`), web tests, Playwright specs (S2-11) |

Scope: invitation form (owner and admin, step-up), acceptance screen (password, TOTP enrolment, no account-existence disclosure, A50), users list with status and disable action (step-up), and an **erase user** action that calls the TD-07 erasure path with step-up, a typed confirmation phrase and the A48 wording (financial and legally required records are kept; retention periods are pending legal review). Phone-first layout, labels live / testnet / simulated / unavailable, accessible dialogs. Tests: component tests, then Playwright with a virtual authenticator for the step-up path. Acceptance: an invited user completes acceptance in the browser; a viewer sees none of the owner actions; the erase action refuses without step-up and a mismatched phrase.

### Evidence (25 Dec 2026)
| Criterion | Evidence |
|---|---|
| An invited user completes acceptance in the browser and sees an empty account of their own | `web/e2e/invitations.keys.spec.ts`, first test |
| A reused or expired token is refused and audited | The same test (reused, another email); `api/tests/admin` for expiry and the audit row |
| A disabled user's next request gets 401 | The same test |
| A viewer sees none of the owner actions | The second test; `invitations.test.tsx` |
| Erasing refuses without step-up and with a wrong phrase | The first test |
| Backend returns nothing: no number appears | `invitations.test.tsx`, "shows no number when the API answers nothing" |

Built on the shell and the step-up dialog. The joining page shows the authenticator key as text: a QR picture would need a new package. Files: `web/src/features/invitations/`, `web/src/app/invite/`, `web/src/app/(app)/users/`.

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
