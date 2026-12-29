# [TD-31] Credential lifecycle (ASVS V2 finding of S2-12 Part A)

| Field | Value |
|---|---|
| ID | TD-31 |
| Phase | 2: Backend and owner dashboard (security follow-up) |
| State | **Part A DONE** (PR #403, `5c57fbb`; A66). Parts B and C: **READY** (marked by Claude Web on 29 Dec 2026, after the owner's "Build both", A82). Both are built, each in its own change, and each waits for review and the owner's "merge N" |
| GitHub | #254 |
| Labels | `type:security`, `priority:medium`, `area:backend` |
| Depends on | S2-03, S2-12 Part A |
| Requirements | NFR-03; OWASP ASVS 4.0.3 L2 2.1.5, 2.1.6, 2.1.7, 2.2.3, 2.8.5 |

## Finding (by class)
Gaps in the credential lifecycle that ASVS L2 requires: no password change for a signed-in user; no screening against breached or common passwords; no notification to the holder of changes to authentication details or of a reused TOTP code. Evidence: `docs/reports/SECURITY_REPORTS/phase-02-review.md`, V2.

## Scope (batch 11e, D2; critical: auth). Part A approved (A66); Parts B and C approved (A82)
- **Part A: password change.** It needs the current password and a fresh TOTP code; it ends every other session of the user (ASVS 3.3.3) and is audited.
- **Part C: telling the person** and **Part B: refusing leaked passwords.** The refined text is below (29 Dec 2026).

Each part has its own PR and needs its own "merge N".

## Part C: tell the person when their sign-in changes (proposal)

### What the code does today (read at `2650344b`)
- Every such event is already in the audit log with the person's id: password changed (`auth.password.changed`) or replaced with a link (`auth.password.reset`); a security key registered, revoked, all keys reset, or perhaps copied (`auth.webauthn.registered`, `.revoked`, `.recovery_reset`, `.sign_count_regression`).
- **The person cannot see them.** They are platform events. The Activity page shows only events of the account; only the platform owner's admin view shows these.
- **The bell cannot simply take them over.** An alert belongs to an account, so everybody who may look at that account would see another person's sign-in events. The bell is also hidden in the admin view. The new notices have to belong to the person.
- **A used code is not told apart from a wrong one.** `matching_step` answers "no" for both. A code is checked in five places: sign-in, the admin view, the password change, the password link and the first security key.
- A replaced authenticator is shown since #450, in the shell and in Settings.

### The smallest version
1. One database function returns the signed-in person's own notices: a fixed list of kinds and the time, from the audit log, for the last 90 days and at most 50. No address, key name, code or other person. One index on `audit_log` for it.
2. `check_totp` says when a code was right but already used. The five places write that into the audit row they already write. The answer to the caller stays the same as for a wrong code (A50).
3. Kinds: password changed, password replaced with a link, security key added, key removed, all keys reset, a key may have been copied, a used code was presented again.
4. The bell adds the person's unseen notices to its number, in the admin view as well. The Notifications page gets a part "Your sign-in" above the account's alerts, with the words "If this was not you, end your other sessions, change your password and tell the person who invited you".
5. "Mark as seen" stores one time for each person. The notices stay in the list; nothing is deleted. Two limits: somebody who has taken over the login can mark them as seen, so the number on the bell goes, and 50 newer notices push an older one off the list. The audit log keeps every event.

**Left out:** what #450 already shows; email, Telegram and push; failed sign-ins; a sign-in from a new device.

### Limits, said plainly
- It tells the person **at their next sign-in**, not at once. Somebody who does not sign in learns nothing. ASVS 4.0.3 speaks of notifications that are "sent". So 2.2.3, 2.5.5 and 2.8.5 would be "pass with a condition", which the reviewer decides, not a clean pass. A message outside the app needs a channel, and those stay off.
- A used code can also be the person's own: the form sent twice, or two windows within 30 seconds. The text must say so.
- At sign-in, a code is only looked at after the right password. There the notice therefore also means that somebody may know the password.

### Work and tests
One migration, one read and one "seen" route, the bell and the page. Critical (sign-in, a migration).
- Another person's notices are never returned, not even to a viewer of the same account or to the platform owner through this route.
- Each kind appears after the real action. A wrong code creates no notice. A used one does, in each of the five places, with an answer that is byte for byte the same.
- "Seen" removes the number, never the entry. An erased person's notices are not returned.

## Part B: refuse leaked passwords, offline only (proposal)

### What the standard asks
- **ASVS 4.0.3, 2.1.7:** passwords "submitted during account registration, login, and password change" are checked "against a set of breached passwords either locally (such as the top 1,000 or 10,000 most common passwords which match the system's password policy) or using an external API"; a breached one must be replaced.
- **ASVS 5.0, 6.2.4 (Level 1):** at least the top 3,000 that match the policy, at registration and change. **6.2.12 (Level 2):** "a set of breached passwords", also without sign-in.
- **"Which match the policy" decides everything here.** Our minimum is 12 characters, and most entries of the usual lists are shorter.

### Offline sources, measured on 29 Dec 2026
Downloaded to a temporary folder outside the repository, counted and compared with the tag. The SecLists files are those of release `2026.2`, commit `145f1f45ba7bc5fd6b3966d3a79bf95654deb20e`.

| Source | Licence | File | Entries | **12 characters or more** | As 8-byte hashes |
|---|---|---|---|---|---|
| Django's list | BSD-3-Clause (the project's) | 0.16 MB | 19,640 | **190**: too few | |
| SecLists, NCSC 100k | MIT (the collection) | 0.8 MB | 99,839 | **1,212**: below ASVS 5.0's 3,000 | |
| **SecLists, `xato-net-10-million-passwords-1000000.txt`** | MIT (the collection) | 8.6 MB | 999,999 | **46,296** | **0.37 MB** |
| SecLists, `Pwdb_top-1000000.txt` | MIT (the collection) | 8.8 MB | 1,000,000 | 31,116 | 0.25 MB |
| SecLists, `Pwdb_top-10000000.txt` | MIT (the collection) | 94 MB | 10,000,000 | 722,208; 262 look like email addresses | 5.8 MB |
| Have I Been Pwned, full download | No licence or attribution required, by its own page | Hashes only. Very large: the size was NOT VERIFIED (its server is not reachable from here) | Hundreds of millions, by its own page | Cannot be told from a hash | Not possible in the repository |

The MIT licence covers the collection. The passwords themselves come from old leaks, as in every list of this kind.

### Recommendation: the `xato-net` list with one million entries
It has more than four times the 10,000 that ASVS 4.0.3 names, a documented origin (published in 2015 by a security researcher), no email address by our count, and it stays small. 615 of its entries are 12 to 14 digits and could be telephone numbers, one more reason to store hashes only. The much larger list adds passwords that few people use, and it holds personal data.

**How it would be pinned**
- Source: the release commit above and the SHA-256 of the file: `424a3e03a17df0a2bc2b3ca749d81b04e79d59cb7aeec8876a5a3f308d0caf51`.
- A small script of ours keeps the entries with 12 characters or more and writes the first 8 bytes of each one's SHA-256, sorted. Only that file of 0.37 MB would enter the repository, **never a readable password**. A test holds its own SHA-256, and anyone can build it again from the source.
- No new package and no network call, neither at run time nor in the image build. The file gets its entry in the tooling inventory.

### Where it is checked
- When a password is **set**, in all four places: accepting an invitation, the password change, the password link, and the owner's command on the computer. The API decides; the page only shows the answer: "This password is on a public list of leaked passwords. Choose another one."
- The check runs only after the invitation, link or current password was right, so nobody can use the page to test passwords.
- The typed password is compared as it is and in small letters.
- **At sign-in** see choice 3.
- Nothing about it is logged except that a password was refused, without which one.

### Limit
A list of 46,296 cannot know every leaked password. The page must keep saying that a password may still have leaked.

## The owner's choices (answered on 29 Dec 2026: the recommended one in all three, A82)

**1. Part C: how is a person told?**
- **Inside the app, at the next sign-in (recommended).** No outside service, and nothing to configure. The person learns of it only when they sign in.
- Wait until a message channel is switched on, and build both then. Until then nobody is told anything.
- Leave it out for now, in writing. The ASVS finding stays open.

**2. Part B: which list?**
- **The list with 46,296 usable entries (recommended).** 0.37 MB in the repository, as hashes only.
- The larger one with 722,208. It refuses more, takes 5.8 MB, comes from a list with some email addresses in it (also as hashes only), and its origin is less well documented.
- Have I Been Pwned on your computer. The most complete, but a very large download that you must renew yourself, and CI cannot test against it.

**3. Part B: what happens to a password that is already in use and on the list?**
- **Tell the person after sign-in, and ask them to change it (recommended).** Nobody is locked out. This meets ASVS 5.0; ASVS 4.0.3 wants the change to be forced.
- Force the change at the next sign-in. Stricter and closer to 4.0.3, but one more step in the most sensitive route.
- Check new passwords only.

Choosing approves the design. Each PR still needs the owner's "merge N".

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

### Evidence, Part B (29 Dec 2026)
| Item | Evidence |
|---|---|
| The list is the pinned one, sorted, 46,296 entries; the API does not start with another | `api/tests/auth/test_leaked_unit.py` |
| Refused at a change, a reset link and an invitation, and nothing is used up: the link, the invitation and the code stay good | `api/tests/admin/test_leaked_passwords.py::test_a_change_to_a_leaked_password_changes_nothing_and_the_code_stays_good`, `::test_a_reset_link_survives_a_leaked_password`, `::test_an_invitation_survives_a_leaked_password` |
| Refused by the owner's command | `api/tests/auth/test_bootstrap_input.py::test_a_leaked_password_is_refused_and_never_printed` |
| The list is asked last, so a wrong password, code, link or invitation gets the answer it always got | `::test_the_list_is_not_asked_before_the_password_and_the_code_are_right`, `::test_a_bad_reset_link_never_answers_about_the_list` |
| Never logged which password | the first test above |
| A person who uses one signs in, is told on every page, and is not told after the change | `::test_a_person_who_uses_one_signs_in_and_is_told_until_it_is_changed`, `web/e2e/matrix/leaked-password.spec.ts` |

### Evidence, Part C (29 Dec 2026)
| Item | Evidence |
|---|---|
| Only one's own: not to a viewer of the same account, the platform owner, another person or a request without a user | `db/tests/test_sign_in_notices.py::test_nobody_sees_the_notices_of_another_person`, `api/tests/admin/test_sign_in_notices.py::test_the_persons_own_changes_are_told_and_nobody_elses` |
| The API can use the two functions only, never the table or the inner function | `db/tests/test_sign_in_notices.py::test_the_api_reaches_neither_the_table_nor_the_inner_function` |
| Password changed, password link, key added and key removed appear after the real action | `api/tests/admin/test_sign_in_notices.py::test_the_persons_own_changes_are_told_and_nobody_elses`, `::test_a_password_link_is_told_at_the_next_sign_in`, `::test_a_removed_key_is_told` |
| All keys reset, and a key that may have been copied | From the audit row only: `db/tests/test_sign_in_notices.py::test_every_kind_is_named_and_everything_else_left_out` |
| A wrong code gives no notice; a used one does, in all five places, with the same status, body and headers (apart from the request id) | `api/tests/admin/test_sign_in_notices.py::test_a_used_code_is_told_and_answered_like_a_wrong_one`, `::test_a_used_code_with_a_password_link_is_told_too` |
| "Seen" empties the number and never the list, moves forward only, and what came later stays unseen | `db/tests/test_sign_in_notices.py::test_seen_moves_forward_only_and_removes_nothing`, `api/tests/admin/test_sign_in_notices.py::test_seen_empties_the_number_and_never_the_list` |
| 90 days, 50 notices, at most 10 of used codes; none for an erased or disabled person | `db/tests/test_sign_in_notices.py::test_the_list_ends_after_ninety_days_and_fifty_notices`, `::test_many_used_codes_do_not_push_the_others_out`, `::test_an_erased_or_disabled_person_has_none` |
| The bell and the page, in both views | `web/e2e/matrix/sign-in-notices.spec.ts`, `web/src/features/notifications/Notifications.test.tsx` |

Not covered: `bootstrap_owner --reset` (the owner's own command on the server) replaces the password and the authenticator without a notice. The person who runs it is the person it would tell.

## Rollback
Revert each part's PR.
