# [S2-03] Password and TOTP login, lockout, rate limits, sessions

| Field | Value |
|---|---|
| ID | S2-03 |
| Phase | 2: Backend and owner dashboard |
| State | SPEC: Phase 2 is approved (A26). Claude Web refines this ticket to the full standard (docs/EXECUTION_PROTOCOL.md, section 6) before it can be READY |
| GitHub | #37 (published 3 Dec 2026, A25; Phase 2 approved, A26) |
| Labels | `priority:critical`, `type:security`, `area:backend` |
| Depends on | S2-02; argon2-cffi and pyotp approved in the tooling inventory |
| Requirements | FR-01, NFR-03, NEW-8 |

## Objective
Implement login with email, password (Argon2id) and TOTP, account lockout, rate limiting and server-side sessions held in secure cookies.

## Business justification
The dashboard will later control halts and approve live configuration; a weak login is a direct path to the capital.

## Technical requirements
- Endpoints:
  - `POST /api/v1/auth/login` (email, password): returns a pending-2FA token;
  - `POST /api/v1/auth/totp` (code): creates a session in the Viewer context;
  - `POST /api/v1/auth/logout`;
  - `POST /api/v1/auth/context`: switches to Admin (re-enter TOTP). The Owner context is S2-05.
- Argon2id with OWASP-recommended parameters, recorded in code.
- Lockout after 5 failures in 15 minutes per account, with exponential backoff. Per-IP rate limit on the auth endpoints.
- Constant-time comparisons; identical responses for an unknown user and a wrong password.
- Cookies: `__Host-` prefix, Secure, HttpOnly, SameSite=Strict. CSRF double-submit token on state-changing requests.
- Session lifetimes: Viewer 7 days, Admin 12 hours (blueprint).
- Owner bootstrap: a CLI `python -m tradeapi.bootstrap_owner` run once locally. It prints a TOTP provisioning URI to the terminal only and never logs it.
- Every login success, failure, lockout and context switch is written to the audit log.


## Multi-user requirements (ADR-012, A27)
- Users join only by invitation (S2-13); there is no public sign-up endpoint. The platform owner is created with the bootstrap CLI.
- After TOTP, the session's `active_account_id` is the user's only account, or the one they choose from their memberships (`POST /api/v1/auth/account`). Switching account re-checks membership and is audited.
- Lockout, rate limits and audit apply per user. One user's lockout never affects another user.
- Responses never reveal whether an email belongs to a registered user.

## Implementation scope
**In:** endpoints, hashing, TOTP, lockout, rate limits, sessions, CSRF, bootstrap CLI.
**Out:** WebAuthn (S2-05). Password reset by email is not in v1: the single owner resets via the bootstrap CLI.

## Files or components
`api/src/tradeapi/auth/{routes,passwords,totp,sessions,csrf,ratelimit}.py`, `api/src/tradeapi/bootstrap_owner.py`, `api/tests/auth/`.

## Dependencies
S2-02.

## Security considerations
Brute force, credential stuffing, session fixation (rotate the session on login and on context switch), CSRF, timing attacks and user enumeration. Secrets never appear in logs.

## Testing requirements
- Unit tests: hashing, TOTP drift window (±1 step), lockout counter, CSRF validation, enumeration-safe responses.
- Integration tests against the database: full login flow, session expiry, logout revocation, rate limit hit, and audit entries written.

## Acceptance criteria
- A wrong TOTP is refused.
- The 6th wrong password in 15 minutes locks the account.
- An expired session is refused.
- Every auth event appears in `audit_log`.
- No secret appears in captured logs.

## Definition of done
Global definition of done. The owner has bootstrapped and logged in locally (evidence with no secret shown).

## Documentation updates
`docs/security/SECURITY_CONTROLS.md` (auth controls), `docs/development/DEVELOPMENT_SETUP.md` (bootstrap), progress register.

## Pull request expectations
Branch `feat/<issue>-login`. Security-critical: the PR states that external review (O7) is still pending.

## Risks and rollback
A lockout could block the owner; recovery is the bootstrap CLI with database access. Rollback: revert the PR; no data loss.
