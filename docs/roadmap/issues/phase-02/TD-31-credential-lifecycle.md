# [TD-31] Credential lifecycle (ASVS V2 finding of S2-12 Part A)

| Field | Value |
|---|---|
| ID | TD-31 |
| Phase | 2: Backend and owner dashboard (security follow-up) |
| State | **Part A IN REVIEW** (25 Dec 2026; scope approved by the owner, 24 Dec 2026, A66). Parts B and C still need their own approvals |
| GitHub | #254 |
| Labels | `type:security`, `priority:medium`, `area:backend` |
| Depends on | S2-03, S2-12 Part A |
| Requirements | NFR-03; OWASP ASVS 4.0.3 L2 2.1.5, 2.1.6, 2.1.7, 2.2.3, 2.8.5 |

## Finding (by class)
Gaps in the credential lifecycle that ASVS L2 requires: no password change for a signed-in user; no screening against breached or common passwords; no notification to the holder of changes to authentication details or of a reused TOTP code. Evidence: `docs/reports/SECURITY_REPORTS/phase-02-review.md`, V2.

## Scope (batch 11e, D2; critical: auth). Part A approved (A66); Parts B and C: OWNER DECISION REQUIRED
- **Part A: password change.** It needs the current password and a fresh TOTP code; it ends every other session of the user (ASVS 3.3.3) and is audited.
- **Part B: breached and common-password screening, offline only** (no network call). It needs a word list, which is a new third-party data file, so the owner must approve its source and licence first.
- **Part C: notifications** of authentication changes and of a replayed TOTP code. No delivery channel exists until S6-04, so until then a "security events since your last sign-in" list is returned at login and shown after #181.

Parts B and C wait for their own approvals.

## Acceptance criteria (when approved)
Each part's ASVS items pass in a re-run of the phase-02 review checklist, with tests for every refusal and audit row; no new dependency or data file without the owner's approval.

### Evidence, Part A (25 Dec 2026)
| Item | Evidence |
|---|---|
| Current password and a fresh code are both needed; one answer for either mistake | `api/tests/auth/test_password_change.py::test_a_wrong_password_and_a_wrong_code_get_one_answer_and_change_nothing`, `::test_a_used_code_is_refused` |
| Every other session ends (ASVS 3.3.3), and this one is never lengthened | `::test_every_other_session_ends_and_this_browser_stays_signed_in` |
| Audited, without any password | `::test_the_change_is_audited_without_any_password` |
| Guessing is slowed; of two changes at once one succeeds | `::test_guessing_the_current_password_is_slowed_like_a_sign_in`, `::test_of_two_changes_at_once_exactly_one_succeeds` |
| Only one's own password, in the database too | `db/tests/test_users_lookup.py::test_a_password_change_is_refused_and_changes_nothing` |
| In the browser | `web/e2e/password.spec.ts`, on the Settings page (S2-23, #380) |

## Rollback
Revert each part's PR.
