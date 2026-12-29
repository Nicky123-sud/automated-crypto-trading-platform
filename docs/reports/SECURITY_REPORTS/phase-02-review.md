# Phase 2 internal security review, Part A: API and tenant isolation (S2-12, #46)

| Item | Value |
|---|---|
| Date | 14 Dec 2026 |
| Reviewer | Claude Code (internal review; **not** the independent review that A7 requires) |
| Scope | The backend surface merged on `main` at `1eddd46`: login, TOTP, the per-action WebAuthn step-up, sessions, invitations, exchange-key storage and submission, the audit hash chain, crypto-shredding, per-account RLS, RBAC, the login throttle and the no-lockout rule, the price endpoints and WebSocket relay, the risk service's caller authentication and approval contract |
| Not in scope (Part B) | The dashboard screens (S2-05b, S2-13b, S2-14b, after #181), their headers and CSP, the package for the external reviewer |
| Standard | OWASP ASVS 4.0.3, Level 2: V2 authentication, V3 session management, V4 access control (with the multi-tenant items of ADR-012), V7 errors and logging |
| Threat model | [THREAT_MODEL.md](../../security/THREAT_MODEL.md), section 5 (rows A-1 to A-30) |
| **O7 (external reviewer)** | **Not named.** O7 is Open in the decision register: "External independent code reviewer, must be external", due in Sprint 2. No reviewer has been named as of this review. External review stays mandatory before any real capital (A7) |

Each item is **pass**, **fail** or **N/A**, with evidence as `file::test` on `main`. A fail is filed as a `type:security` issue, described by class only (the repository is public). Nothing is fixed in this review.

## Summary

| Chapter | Pass | Fail | N/A |
|---|---|---|---|
| V2 Authentication | 20 | 5 | 8 |
| V3 Session management | 12 | 2 | 3 |
| V4 Access control (incl. multi-tenant) | 14 | 0 | 0 |
| V7 Errors and logging | 12 | 0 | 2 |

The table counts Part A as it was on 14 Dec 2026. Part B (25 Dec 2026) adds 16 rows: 11 pass, 4 fail, 1 N/A; and answers three V2 items: 1 pass, 2 fail.

Findings: **#254** (V2: 2.1.5, 2.1.6, 2.1.7, 2.2.3, 2.8.5) and **#255** (V3: 3.3.2, 3.3.4).

## V2 Authentication

| ASVS | Requirement (short) | Result | Evidence |
|---|---|---|---|
| 2.1.1 | Passwords at least 12 characters | pass | `MIN_PASSWORD_LENGTH = 12` (`api/src/tradeapi/auth/passwords.py`), enforced in the invitation acceptance model and in owner bootstrap |
| 2.1.2 | Passwords of 64 or more characters allowed | pass | `MAX_PASSWORD_LENGTH = 1024` |
| 2.1.3 | No truncation | pass | Argon2id over the full value; nothing truncates it (`api/tests/auth/test_passwords.py`) |
| 2.1.4 | Any printable Unicode allowed | pass | No character-class restriction in the acceptance model |
| 2.1.5 | Users can change their password | **fail** | No password-change route; #254. **Update, 25 Dec 2026 (TD-31 Part A): pass**, `api/tests/auth/test_password_change.py::test_the_new_password_works_and_the_old_one_does_not` |
| 2.1.6 | Change needs the current password | **fail** | Follows 2.1.5; #254. **Update, 25 Dec 2026 (TD-31 Part A): pass**, `api/tests/auth/test_password_change.py::test_a_wrong_password_and_a_wrong_code_get_one_answer_and_change_nothing` |
| 2.1.7 | Checked against breached passwords | **fail** | Not screened; #254. **Update, 29 Dec 2026 (TD-31 Part B, A82): pass with a condition.** Refused when set, `api/tests/admin/test_leaked_passwords.py::test_a_change_to_a_leaked_password_changes_nothing_and_the_code_stays_good`; one already in use is reported to the person after sign-in, not replaced by force as 4.0.3 asks (the owner's choice; the reviewer decides) |
| 2.1.8 | Strength meter | N/A | No password form in Part A (screens are Part B). **Part B: fail**: no meter; TD-55 (#382). **Update, 27 Dec 2026 (TD-55): pass**, `web/src/lib/passwordAdvice.test.ts`, `web/e2e/password-fields.spec.ts` |
| 2.1.9 | No composition rules | pass | Length only |
| 2.1.10 | No periodic rotation or history requirement | pass | None |
| 2.1.11 | Paste and password managers allowed | N/A | Screens are Part B. **Part B: pass**: nothing blocks paste, and every field names its purpose to password managers (`autoComplete`) |
| 2.1.12 | Masked password can be shown | N/A | Screens are Part B. **Part B: fail**: no way to show the typed password; TD-55 (#382). **Update, 27 Dec 2026 (TD-55): pass**, `web/e2e/password-fields.spec.ts` |
| 2.2.1 | Anti-automation against brute force and stuffing | pass | `api/tests/auth/test_throttle_rules.py::test_the_pair_delay_doubles_and_caps_at_one_hour`, `::test_one_address_guessing_many_emails_is_delayed`; `api/tests/auth/test_flow.py::test_rate_limit_per_ip_on_every_auth_route` |
| 2.2.2 | Weak authenticators (SMS, email) only as secondary | pass | TOTP and WebAuthn only; no SMS or email codes |
| 2.2.3 | Users notified after changes to authentication details | **fail** | Audited, but the holder is not notified; #254. **Update, 29 Dec 2026 (TD-31 Part C, A82): pass with a condition.** The person is told by the bell and on the Notifications page, `api/tests/admin/test_sign_in_notices.py`; in the app only, so at the next sign-in, and nothing is sent (the reviewer decides) |
| 2.3.1 | Initial passwords or codes random, short-lived | pass | Invitation tokens are 256-bit, stored as hashes and valid for 72 h; the user chooses the password at acceptance (`api/tests/admin/test_invitations.py::test_an_expired_token_is_refused_and_audited`) |
| 2.4.1 | Passwords stored with an approved one-way function | pass | Argon2id profile (`ARGON2_PROFILE`), `api/tests/auth/test_passwords.py` |
| 2.4.2 to 2.4.5 | Salt, iterations, pepper, PBKDF2 parameters | N/A | Argon2id with its own salt and cost parameters; PBKDF2 is not used |
| 2.5.1 to 2.5.7 | Password recovery | N/A | No self-service recovery; recovery is the owner's offline procedure (`docs/operations/RUNBOOK.md`); TD-04 and S2-05 cover the owner's own recovery. **Update, 25 Dec 2026 (TD-54, #381):** a link from the platform owner now exists. 2.5.2, 2.5.3, 2.5.4 and 2.5.6: **pass**, `api/tests/admin/test_password_reset.py`. 2.5.1: **pass with a condition**: the system sends nothing; the owner passes the link on privately, and it is useless without the authenticator code. 2.5.5 (the person is told of the change): **fail**, with 2.2.3 in #254 Part C; since 29 Dec 2026 **pass with a condition**, as 2.2.3. 2.5.7: N/A, a lost authenticator is not covered |
| 2.7.x | Out-of-band verifiers | N/A | None used |
| 2.8.1 | OTP has a defined lifetime | pass | 30 s step, one step either side: `api/tests/auth/test_totp.py::test_codes_within_one_step_are_accepted`, `::test_codes_outside_the_window_are_refused` |
| 2.8.3 | Approved algorithms for OTP | pass | RFC 6238: `api/tests/auth/test_totp.py::test_rfc_6238_known_answers` |
| 2.8.4 | An OTP is used only once | pass | `api/tests/auth/test_totp.py::test_a_used_step_or_an_earlier_one_is_refused`; `api/tests/auth/test_flow.py::test_a_replayed_code_is_refused` |
| 2.8.5 | Reuse is logged and the holder notified | **fail** | Refused and counted as a pair failure (`api/tests/auth/test_flow.py::test_totp_failures_count_as_pair_failures`), but no notification; #254. **Update, 29 Dec 2026 (TD-31 Part C, A82): pass with a condition.** A used code is written into the audit row and told to the person, with the same answer as a wrong one, `api/tests/admin/test_sign_in_notices.py::test_a_used_code_is_told_and_answered_like_a_wrong_one`; in the app only (the reviewer decides) |
| 2.8.6 | A physical OTP generator can be revoked | N/A | Applies to physical OTP devices; TOTP apps are re-enrolled through the owner's recovery procedure |
| 2.8.7 | Biometrics only with a physical factor | N/A | Not used |
| 2.9.1 | Cryptographic keys protected (WebAuthn) | pass | Private keys stay in the authenticator; the server stores public keys only (`db/tests/test_webauthn.py::test_credential_constraints`). Physical keys are verified in S6-02 |
| 2.9.2 | The challenge is at least 64 bits | pass | `db/tests/test_webauthn.py::test_challenge_sizes_are_enforced` |
| 2.9.3 | Approved algorithms; replay protection | pass | ES256 and EdDSA; challenge consumed once, sign count checked: `api/tests/owner/test_stepup.py::test_an_eddsa_key_works_too`, `::test_a_lower_sign_count_is_refused_and_audited_but_the_key_stays`; `db/tests/test_webauthn.py::test_a_challenge_is_consumed_once` |
| 2.10.1 | Service secrets are not unchanging defaults | pass | The risk-service key comes from the environment and must be 32 or more characters (`riskengine.auth.key_from_env`); `risk/tests/test_adversarial_auth.py::test_a_signature_made_with_another_key_is_refused` |
| 2.10.2 | No default credentials for services | pass | Database roles provisioned per deployment (`db/tests/test_isolation.py::test_api_login_role_attributes`) |
| 2.10.3 | Service passwords protected | pass | Environment only, never in Git (gitleaks; SECRETS_MANAGEMENT) |
| 2.10.4 | Secrets not in source code | pass | gitleaks pre-commit and CI; GitHub push protection (SECURITY_CONTROLS section 1) |

## V3 Session management

| ASVS | Requirement (short) | Result | Evidence |
|---|---|---|---|
| 3.1.1 | No session token in URLs | pass | Cookies only (`api/tests/auth/test_flow.py::test_signed_in_routes_need_a_session_cookie`) |
| 3.2.1 | New token at authentication | pass | `api/tests/auth/test_flow.py::test_full_login_with_one_account` |
| 3.2.2 | At least 64 bits of entropy | pass | 256 bits (`TOKEN_BYTES = 32`, `secrets.token_urlsafe`) |
| 3.2.3 | Stored in browser cookies with secure attributes | pass | `api/tests/auth/test_flow.py::test_full_login_with_one_account` (attributes asserted) |
| 3.2.4 | Approved generation | pass | `secrets` module |
| 3.3.1 | Logout invalidates the session | pass | `api/tests/auth/test_flow.py::test_logout_revokes_and_is_idempotent`; `api/tests/auth/test_current_session.py::test_a_logged_out_session_is_401` |
| 3.3.2 | Re-authentication within 12 h or after 30 min idle (L2) | **fail** | Account-view sessions last 7 days with no idle timeout (admin 12 h, pending 5 min); #255. **Update, 25 Dec 2026 (TD-32): pass**, `api/tests/auth/test_session_lifetime.py` |
| 3.3.3 | Other sessions ended after a password change | N/A | No password change (see 2.1.5, #254). **Update, 25 Dec 2026 (TD-31 Part A): pass**, `api/tests/auth/test_password_change.py::test_every_other_session_ends_and_this_browser_stays_signed_in` |
| 3.3.4 | Users can view and log out other sessions | **fail** | Not available; #255. **Update, 25 Dec 2026 (TD-32): pass**, same tests and `web/e2e/sessions.spec.ts` |
| 3.4.1 | `Secure` attribute | pass | `api/tests/auth/test_flow.py::test_full_login_with_one_account` |
| 3.4.2 | `HttpOnly` attribute | pass | Same test; the CSRF cookie alone is readable by design (`::test_csrf_cookie_is_readable_by_the_page`) |
| 3.4.3 | `SameSite` attribute | pass | `SameSite=Strict`, same test |
| 3.4.4 | `__Host-` prefix | pass | `__Host-session`, `__Host-pending` (`api/src/tradeapi/auth/cookies.py`) |
| 3.4.5 | Path set narrowly | pass | `path=/` on a host-only cookie (same test) |
| 3.5.1 to 3.5.3 | Token-based sessions (OAuth, JWT) | N/A | Not used |
| 3.6.x | Federated re-authentication | N/A | Not used |
| 3.7.1 | Re-authentication or step-up before sensitive actions | pass | Fresh TOTP for the admin context; a WebAuthn step-up for every owner action: `api/tests/auth/test_flow.py::test_admin_context_needs_a_fresh_code_and_rotates`; `api/tests/owner/test_stepup.py::test_without_a_step_up_the_action_is_refused` |

## V4 Access control, with the multi-tenant items (ADR-012, A27)

| ASVS / item | Requirement (short) | Result | Evidence |
|---|---|---|---|
| 4.1.1 | Enforced on a trusted server | pass | `api/tests/rbac/test_matrix.py::test_matrix` (every route x six principals x own/other account) |
| 4.1.2 | Attributes cannot be manipulated by users | pass | The account comes from the session only: `api/tests/auth/test_current_session.py::test_the_session_route_ignores_any_account_in_the_request` |
| 4.1.3 | Least privilege | pass | `db/tests/test_isolation.py::test_application_roles_cannot_bypass_rls_or_own_tables`, `::test_api_app_is_denied` |
| 4.1.5 | Fails securely | pass | `api/tests/auth/test_guards.py::test_redis_down_fails_closed_and_other_routes_are_unaffected`; `db/tests/test_isolation.py::test_malformed_account_setting_fails_closed` |
| 4.2.1 | Protection against direct object reference | pass | `api/tests/keys/test_exchange_keys.py::test_another_accounts_key_is_not_found`; `api/tests/read/test_read_db.py::test_another_accounts_halt_never_reaches_this_session` |
| 4.2.2 | CSRF protection | pass | `api/tests/auth/test_guards.py::test_csrf_double_submit`; `api/tests/auth/test_flow.py::test_csrf_is_checked_before_any_database_work` |
| 4.3.1 | Administrative interfaces use MFA | pass | Admin context needs a fresh TOTP; owner actions need a hardware key (`api/tests/auth/test_flow.py::test_admin_context_is_refused_without_a_platform_role`) |
| 4.3.2 | No directory browsing or metadata exposure | pass | API docs routes exist only when enabled outside production: `api/tests/rbac/test_startup_check.py::test_docs_routes_are_the_only_exception_and_only_when_enabled` |
| 4.3.3 | Extra authorisation for high-value actions | pass | `api/tests/owner/test_stepup.py::test_a_valid_step_up_authorises_the_action_once`; key submission `api/tests/keys/test_exchange_keys.py::test_a_key_without_step_up_is_refused` |
| MT-1 | Cross-account reads and writes | pass | `db/tests/test_isolation.py::test_sees_only_its_own_account`, `::test_cannot_insert_for_another_account`, `::test_cannot_update_or_delete_another_account`, `::test_cannot_move_a_row_to_another_account` |
| MT-2 | Key exposure between users | pass | `api/tests/keys/test_exchange_keys.py::test_decrypt_for_execution_refuses_another_accounts_context`, `::test_a_moved_ciphertext_does_not_open_in_another_account`; `db/tests/test_exchange_keys.py::test_another_accounts_key_cannot_be_reached` |
| MT-3 | RLS bypass | pass | `db/tests/test_isolation.py::test_every_account_table_has_forced_rls_and_a_policy`, `::test_application_roles_cannot_bypass_rls_or_own_tables` |
| MT-4 | Invitation abuse | pass | `api/tests/admin/test_invitations.py::test_a_reused_token_is_refused_and_audited`, `::test_a_step_up_for_one_email_cannot_invite_another`, `::test_two_invited_users_cannot_see_each_others_accounts` |
| MT-5 | Account switching | pass | `api/tests/auth/test_flow.py::test_switching_to_a_foreign_account_is_forbidden_and_changes_nothing`, `::test_membership_removed_after_login_is_forbidden` |

## V7 Errors and logging

| ASVS | Requirement (short) | Result | Evidence |
|---|---|---|---|
| 7.1.1 | No credentials or session tokens logged | pass | `api/tests/test_api_logging.py::test_every_sensitive_key_pattern_is_redacted`, `::test_header_mapping_is_redacted`; `api/tests/test_api_errors.py::test_authorization_header_never_reaches_the_log` |
| 7.1.2 | No other sensitive data logged | pass | `api/tests/auth/test_client_rate_limits.py::test_no_raw_address_or_email_is_logged`; `api/tests/owner/test_stepup.py::test_no_assertion_or_challenge_reaches_the_log`; `api/tests/admin/test_erasure.py::test_a_validation_error_never_echoes_personal_data` |
| 7.1.3 | Security events logged | pass | `api/tests/auth/test_flow.py::test_every_auth_event_is_audited_without_secrets` |
| 7.1.4 | Each event has what an investigation needs | pass | `api/tests/test_api_errors.py::test_access_log_line_has_required_fields`, `::test_generated_request_id_on_every_response` |
| 7.2.1 | Authentication decisions logged | pass | `api/tests/auth/test_flow.py::test_every_auth_event_is_audited_without_secrets`; `api/tests/auth/test_audit_chain_api.py::test_a_full_sign_in_is_chained_and_the_chain_verifies` |
| 7.2.2 | Access-control failures logged | pass | Every response, a 401 or 403 included, has an access-log line with its status and request id (`api/tests/test_api_errors.py::test_access_log_line_has_required_fields`); step-up refusals are audited (`api/tests/owner/test_stepup.py::test_assertion_checks_are_enforced`) |
| 7.3.1 | Encoding against log injection | pass | Structured JSON logs; route templates, not raw paths: `api/tests/test_api_errors.py::test_unmatched_route_logs_template_not_path`; `api/tests/test_api_logging.py::test_standard_library_records_are_json_and_redacted` |
| 7.3.3 | Security logs protected from change | pass | Hash-chained audit (`db/tests/test_audit_chain.py::test_application_roles_cannot_change_history_or_touch_the_head`); external anchoring is S7-04 (#249, unmerged) |
| 7.3.4 | Synchronised time source | N/A | A deployment property (S6); timestamps are the database clock, in UTC (`db/tests/test_audit_chain.py::test_the_time_is_rendered_in_utc_whatever_the_session_zone`) |
| 7.4.1 | A generic error message with an id | pass | `api/tests/test_api_errors.py::test_unhandled_exception_returns_internal_error_without_traceback`, `::test_framework_errors_use_the_error_model` |
| 7.4.2 | Exceptions handled consistently | pass | `api/tests/test_api_errors.py::test_framework_errors_use_the_error_model`, `::test_error_after_response_started_is_reraised` |
| 7.4.3 | A last-resort handler | pass | Same as 7.4.1 |
| 7.3.2 | Log files protected (storage) | N/A | Deployment (S6, CloudWatch); locally, container stdout |
| 7.1.x audit cap | Abuse cannot flood the audit | pass | `api/tests/auth/test_login_hardening.py::test_a_thousand_throttled_requests_write_one_audit_row` |

## Part B: the screens and the web server (25 Dec 2026)

Scope: the dashboard screens and the headers of the built web server, measured on one computer (production build, no TLS). Rows B-1 to B-30 of [THREAT_MODEL.md](../../security/THREAT_MODEL.md) section 6. Items marked N/A in Part A because they are about forms are answered in the V2 table above.

| ASVS | Requirement (short) | Result | Evidence |
|---|---|---|---|
| 5.3.3 | Output is escaped against XSS | pass | React escapes every value; raw HTML is refused by lint (`web/src/lint.test.ts`); CodeQL and ZAP run on every pull request |
| 8.2.1 | Answers with sensitive data are not cached | **fail** | Pages and sign-in answers are `no-store`; several other API answers carry no caching rule; TD-55 (#382). **Update, 27 Dec 2026 (TD-55): pass**, `api/tests/rbac/test_matrix.py::test_matrix` (every route, refused and allowed) |
| 8.2.2 | No sensitive data in browser storage | pass | `web/src/no-browser-storage.test.ts` |
| 8.3.1 | Sensitive data travels in the body, not the address | pass | Tokens after the `#` only, then in a body: `web/src/features/invitations/invitations.test.tsx`, `web/src/features/password-reset/reset.test.tsx` |
| 14.2.3 | Outside scripts and styles carry an integrity hash | N/A | Nothing is loaded from another origin; the fonts are served locally (`web/src/fonts.test.ts`) |
| 14.3.2 | Debug modes off in production | pass | API documents exist only in local mode: `api/tests/test_api_health.py::test_docs_are_disabled_outside_local` |
| 14.3.3 | No version details in headers | pass | Measured: neither server names itself |
| 14.4.1 | A content type with a safe character set | pass | Measured: `text/html; charset=utf-8`; JSON is UTF-8 by definition |
| 14.4.3 | A CSP that limits XSS | pass | `web/src/proxy.test.ts::never allows inline scripts, in any environment`, `::uses a fresh nonce for every request and passes it to the renderer` |
| 14.4.4 | `X-Content-Type-Options: nosniff` on every answer | **fail** | On pages; not on API answers or static files; TD-55 (#382). **Update, 27 Dec 2026 (TD-55): pass**, `api/tests/rbac/test_matrix.py::test_matrix`, and `web/scripts/check-forwarded-headers.mjs` through the built web server |
| 14.4.5 | HSTS on every answer | **fail** | On pages in production; not on API answers or static files; TD-55 (#382). **Update, 27 Dec 2026 (TD-55): pass**, `web/scripts/check-forwarded-headers.mjs` through the built web server |
| 14.4.6 | A suitable `Referrer-Policy` | pass | `no-referrer` on every page |
| 14.4.7 | Not framable by other sites | pass | `frame-ancestors 'none'` and `X-Frame-Options: DENY` |
| 14.5.1 | Only the HTTP methods in use are accepted | **fail** | The API answers 405; a page asked for with an unused method answers 500 instead; TD-55 (#382). **Update, 27 Dec 2026 (TD-55): pass**, `web/scripts/check-forwarded-headers.mjs`: 405 from the web server |
| 14.5.2 | The `Origin` header is not used for access control | pass | The session decides; `Origin` is an extra check on the WebSocket (`api/tests/market/test_ws_prices.py::test_a_signed_out_session_cannot_connect`) |
| 14.5.3 | CORS allows no untrusted origin | pass | No CORS header is ever sent; the API is same-origin only |

## Findings

| Issue | Class | Items | State |
|---|---|---|---|
| #254 | Gaps in the credential lifecycle (password change, breached-password screening, notification of changes and OTP reuse) | 2.1.5, 2.1.6, 2.1.7, 2.2.3, 2.8.5 | 2.1.5 and 2.1.6 fixed by TD-31 Part A (25 Dec 2026); 2.1.7, 2.2.3 and 2.8.5 built in Parts B and C (29 Dec 2026), each a pass with a condition for the reviewer |
| #255 | Session lifetime beyond the L2 re-authentication rule; no session listing | 3.3.2, 3.3.4 | Fixed by TD-32 (25 Dec 2026) |
| #382 | Headers missing on API answers and static files; no strength meter or "show" on password fields (Part B) | 2.1.8, 2.1.12, 8.2.1, 14.4.4, 14.4.5, 14.5.1 | Fixed by TD-55 (27 Dec 2026) |

Also open and already tracked (not new findings): attempts that fail the step-up count toward the key-submission limit until #242 merges (TD-15 item 1, #184); the strict approval-contract notations are #246 (TD-30); external audit anchors are #249 (S7-04 Part A); the halt re-check before an entry is sent is TD-21 (#217, with S4-09).

## Limits of this review
- It is an internal review by the same AI that wrote much of the code. It is not the independent review A7 requires, and it does not replace O7.
- It reads the code and cites tests; it is not a penetration test (S7-03).
- Physical hardware keys have not been exercised (S6-02); the WebAuthn evidence uses a software authenticator that signs for real.
