# [TD-32] Session lifetime and session listing (ASVS V3 finding of S2-12 Part A)

| Field | Value |
|---|---|
| ID | TD-32 |
| Phase | 2: Backend and owner dashboard (security follow-up) |
| State | **Proposed scope, OWNER DECISION REQUIRED.** Nothing here is READY until the owner writes "approve #255 scope" |
| GitHub | #255 |
| Labels | `type:security`, `priority:medium`, `area:backend` |
| Depends on | S2-03, S2-12 Part A |
| Requirements | NFR-03; OWASP ASVS 4.0.3 L2 3.3.2, 3.3.4 |

## Finding (by class)
Account-view sessions last up to 7 days with no idle timeout, beyond the ASVS L2 re-authentication rule; users cannot list their active sessions or end the other ones. Evidence: `docs/reports/SECURITY_REPORTS/phase-02-review.md`, V3.

## Proposed scope, OWNER DECISION REQUIRED (batch 11e, D1; critical: auth)
Recommended, to meet ASVS L2 3.3.2 and 3.3.4 exactly:
- Account-view sessions end after **12 hours absolute and 30 minutes idle**; the admin context keeps 12 h; a pending login keeps 5 min. The idle time is tracked server-side (Redis or a `last_seen_at` column; a migration only if needed, with the next free number).
- `GET /api/v1/auth/sessions`: the caller's own sessions (created, last seen, user-agent class, a current flag; no token and no full IP).
- `DELETE /api/v1/auth/sessions/{id}`: own sessions only, with a cross-user test.
- Disabling a user ends every session at once.
- The owner may choose other lifetimes; the code reads them from settings, with these values as the maximums. The screen comes after #181.

Starts only on "approve #255 scope".

## Acceptance criteria (when approved)
ASVS 3.3.2 and 3.3.4 pass in a re-run of the phase-02 review checklist; tests for the absolute and idle limits, the listing (own sessions only) and the deletion (another user's session is not found).

## Rollback
Revert; lifetimes return to the current values.
