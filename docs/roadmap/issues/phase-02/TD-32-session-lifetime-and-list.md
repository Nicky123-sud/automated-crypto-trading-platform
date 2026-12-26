# [TD-32] Session lifetime and session listing (ASVS V3 finding of S2-12 Part A)

| Field | Value |
|---|---|
| ID | TD-32 |
| Phase | 2: Backend and owner dashboard (security follow-up) |
| State | **IN REVIEW** (25 Dec 2026). Scope approved by the owner (A67); built, see Evidence. The owner's "merge N" is needed |
| GitHub | #255 |
| Labels | `type:security`, `priority:medium`, `area:backend` |
| Depends on | S2-03, S2-12 Part A |
| Requirements | NFR-03; OWASP ASVS 4.0.3 L2 3.3.2, 3.3.4 |

## Finding (by class)
Account-view sessions last up to 7 days with no idle timeout, beyond the ASVS L2 re-authentication rule; users cannot list their active sessions or end the other ones. Evidence: `docs/reports/SECURITY_REPORTS/phase-02-review.md`, V3.

## Scope, approved by the owner (A67; batch 11e, D1; critical: auth)
To meet ASVS L2 3.3.2 and 3.3.4 exactly:
- Account-view sessions end after **12 hours absolute and 30 minutes idle**; the admin context keeps 12 h; a pending login keeps 5 min. The idle time is tracked server-side (Redis or a `last_seen_at` column; a migration only if needed, with the next free number).
- `GET /api/v1/auth/sessions`: the caller's own sessions (created, last seen, user-agent class, a current flag; no token and no full IP).
- `DELETE /api/v1/auth/sessions/{id}`: own sessions only, with a cross-user test.
- Disabling a user ends every session at once.
- The code reads the lifetimes from settings, with these values as the maximums. The screen comes after #181.

## Acceptance criteria (when approved)
ASVS 3.3.2 and 3.3.4 pass in a re-run of the phase-02 review checklist; tests for the absolute and idle limits, the listing (own sessions only) and the deletion (another user's session is not found).

## Rollback
Revert; lifetimes return to the current values.

## Decisions made while building
1. **The idle limit covers the admin view too.** A67 names the account view; an admin view without an idle limit would be the weaker of the two, and ASVS 3.3.2 makes no such exception. The admin view keeps its 12 hours.
2. **A page that refreshes itself is not use.** The dashboard asks the API every few seconds, so an unattended page would never be idle. The browser marks those requests (`X-Background`), and only the others move the last-used time. A change always counts as use. Leaving the mark out only extends the caller's own session, up to the 12 hours.
3. **Last used is a column, not Redis,** so the limit holds when Redis is empty. The database writes its own time, whatever the API sends, refuses a start in the future, and refuses a session longer than 12 hours.
4. The 12 hours run from the sign-in. Switching the account or the view replaces the session and keeps that time, so a switch never extends it.

## Evidence (25 Dec 2026)

| Criterion | Where |
|---|---|
| ASVS 3.3.2: 12 hours absolute, 30 minutes idle, both views | `api/tests/auth/test_session_lifetime.py`; `db/tests/test_isolation.py::test_no_session_can_last_longer_than_twelve_hours`, `::test_the_last_use_is_always_the_databases_own_time`, `::test_a_new_session_cannot_start_in_the_future` |
| Sessions from before the change are cut to 12 hours | `db/tests/test_migrations.py::test_a_seven_day_session_is_cut_to_twelve_hours_by_the_migration` |
| ASVS 3.3.4: own list, end another session; another user's session is "not found" | `api/tests/auth/test_session_lifetime.py`, `web/e2e/sessions.spec.ts` |
| Disabling a user ends every session | `::test_disabling_a_user_ends_every_session`, and migration 0008's own tests |
| Settings can only shorten the limits | `::test_the_settings_can_only_shorten_the_limits` |
