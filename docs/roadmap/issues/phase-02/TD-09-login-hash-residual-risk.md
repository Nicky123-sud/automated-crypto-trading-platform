# [TD-09] SECURITY_CONTROLS: residual risk of the login hash lookup

| Field | Value |
|---|---|
| ID | TD-09 |
| Phase | 2: Backend and owner dashboard (from the PR #137 review) |
| State | **READY** (marked by the owner, 7 Dec 2026, A38 second batch). Refined 7 Dec 2026 (PR #146) |
| GitHub | #142 |
| Labels | `priority:low`, `type:security`, `type:documentation` |
| Depends on | S2-04 (DONE, PR #137) |
| Requirements | NFR-03 |

## Objective
Record one residual risk in `docs/security/SECURITY_CONTROLS.md`: a fully compromised API process can still fetch the password hash for an email it already knows.

## Ticket control (full standard, EXECUTION_PROTOCOL.md section 6)

| Item | Value |
|---|---|
| Branch | `docs/142-login-hash-residual-risk` |
| Owner approvals | None. Docs-only and not a governance document: self-merge under A38 when CI is green and the branch is current |
| Files | `docs/security/SECURITY_CONTROLS.md` (residual-risk section; create the heading if absent), `docs/progress-register.md` |
| Facts from the code | Migration 0004 grants `api_app` EXECUTE on `auth_user_by_email(text)` and `auth_user_by_id(uuid)`; `auth_user_by_email` returns the Argon2id hash so the app can verify a password. `api_app` sets `app.user_id` itself |

### Content (one entry)
Risk; why it cannot be removed while hashing happens in the app; limiting controls (no bulk read of `users`, one email per call, Argon2id parameters, login rate limits and lockout, TOTP as second factor, hardware-key step-up for owner actions after S2-05); a pointer to the external security review (A7, O7) to examine it; and the option of moving verification into the database or a separate auth service, not planned.

### Test commands
```sh
python .github/scripts/governance_check.py
```

### Acceptance criteria
Entry present; governance checks pass.

### Rollback
Revert the PR.
