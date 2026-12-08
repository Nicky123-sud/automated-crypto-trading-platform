# [TD-12] Login hardening follow-ups from the TD-03 and S2-13a review

| Field | Value |
|---|---|
| ID | TD-12 |
| Phase | 2: Backend and owner dashboard (technical debt from Claude Web's re-review of #169 and #171, 8 Dec 2026) |
| State | REFINED (8 Dec 2026). READY when the owner names it in the Claude Code prompt (A38) |
| GitHub | #176 (not READY until the owner names it) |
| Labels | `priority:medium`, `type:security`, `area:backend` |
| Depends on | TD-03 (#169, merged), S2-13a (#171, merged) |
| Requirements | NFR-03, NEW-8 |

## Ticket control (full standard, EXECUTION_PROTOCOL.md section 6)

Refined by Claude Web on 8 Dec 2026 against `main` at `41c510d`.

| Item | Value |
|---|---|
| Branch | `fix/176-login-hardening` |
| Owner approvals | Before starting: none. Before merging: **critical** (auth, A34 and #125): the owner's "merge N". The A49 and A50 protections must stay as merged: no unauthenticated lockout, no account-existence disclosure |
| Migration | None preferred. If one is truly needed, the next free revision (`0010` today) and a downgrade; say why in the PR |
| New dependencies | None |
| Files (hypotheses) | `api/src/tradeapi/client_ip.py`, `api/src/tradeapi/auth/throttle.py`, `api/src/tradeapi/auth/routes.py`, `api/src/tradeapi/auth/audit.py`, `api/src/tradeapi/accounts/`, `api/tests/auth/`, `docs/security/` |

## Objective
Close three LOW findings from the review without changing what the owner approved.

## Technical requirements
1. **IPv6 /64 grouping.** Before an address is hashed for the (email, address) pair and the per-address limit, reduce an IPv6 address to its /64 prefix. IPv4 stays exact. Tests: two addresses in one /64 share a counter; two /64s do not; IPv4-mapped IPv6 is treated as IPv4.
2. **Pending TOTP session.** After 5 wrong TOTP codes on one `pending_totp` session, revoke that session so the user must supply the password again (which is itself throttled). Count failures from the existing `login_attempts` rows since the session started; do not add a column unless that is impossible. A correct code on the fifth try still succeeds; the response and timing for a revoked session match an expired one (no new disclosure).
3. **Audit flood.** Write `auth.login.throttled` and `auth.invitation.refused` rows at most once per (scope, subject hash) per 15-minute window, with a count of suppressed events carried in the next row's details. No raw email, address or token in the details. The throttle itself is unchanged; only the audit rows are limited, so a flood cannot grow the audit chain without bound.

## Out of scope
Changing the delay schedule, the device cookie, the invitation flow, or any limit value. Any change that would let an unauthenticated user lock out another person (A49).

## Testing requirements
Tests for each numbered item (they fail on `main` first); a regression test that an unauthenticated attacker still cannot lock a victim out; the existing TD-03 and S2-13a suites pass unchanged; coverage gates as before.

## Acceptance criteria
The three behaviours above, proved by tests; no new log line carries an email, address or token; audit rows for a 1,000-request flood number at most the window cap.

## Documentation
`docs/security/` (login throttling section), progress register.

## Risks and rollback
Over-aggressive /64 grouping can share a delay between neighbours on one network (a nuisance, not a bypass). Revert the PR to roll back.
