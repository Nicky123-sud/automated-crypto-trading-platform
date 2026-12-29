# Phase 2 completion report: backend and owner dashboard (S2-22, #295)

**DRAFT, 29 December 2026. Verdict today: AWAITING. The phase is not complete and nobody has signed it.**

| Item | Value |
|---|---|
| State read | GitHub and `main` at `2650344b`, 29 Dec 2026, about 05:40 UTC |
| Written by | Claude Code (cloud session). It is not an independent review |
| Basis | [PHASE_02_BACKEND_DASHBOARD.md](../roadmap/phases/PHASE_02_BACKEND_DASHBOARD.md), [ACCEPTANCE_CRITERIA.md](../project/ACCEPTANCE_CRITERIA.md) section 2, and the GitHub milestone |

Labels: **VERIFIED** means looked up for this report in the code, in a CI log or on GitHub. **NOT VERIFIED** means that no record was found. Approving this phase would never allow live trading, real money or testnet orders.

## 1. Verdict and reasons

Of 85 issues in the milestone, 77 are closed and 8 are open. One of the 8 is this report. The code of the phase is on `main` and its checks are green. The verdict is **awaiting**, not pass, because:

1. seven issues are open (section 4), and none of them is formally deferred by the owner;
2. one exit criterion, **the owner's sign-in on a phone**, has no record, and a local start cannot show it (section 2);
3. the external reviewer (O7) is not named, and the phase plan asks for that by phase exit.

It is not a fail: no exit criterion was tested and missed, and no critical defect of this phase is known.

## 2. Exit criteria

| Criterion | State | Evidence, or what is missing |
|---|---|---|
| The owner signs in with 2FA and sees live public prices on a phone | **NOT VERIFIED** | Sign-in and prices are tested in real browsers at phone width (`web/e2e/`), with test users. No record of the owner's own phone exists. The sign-in cookies need HTTPS away from `localhost`, and a local start has none |
| The same screen shows testnet or dry-run balances | Partly met | Dry-run (practice) balances are shown and labelled (`practice end-to-end` job). Testnet balances wait for a testnet key (#11) and for #326 of Phase 4 |
| Permission matrix tested for every endpoint and role | **Met (VERIFIED)** | `api/tests/rbac/test_matrix.py::test_matrix`; a route without a declared role stops the start (`api/tests/rbac/test_startup_check.py`) |
| Audit log append-only and hash-chained | **Met (VERIFIED)** | `db/tests/test_audit_chain.py`, `api/tests/test_audit_verify.py` |
| ZAP baseline without high findings | **Met (VERIFIED)** | Section 3: two scans, 0 failures |
| Trivy without fixable critical or high findings | **Met for our 7 images (VERIFIED)** | Section 3. The Freqtrade image has 13; the owner accepted them until its next release (#378) |
| Two users cannot see or affect each other's accounts | **Met (VERIFIED)** | `db/tests/test_isolation.py`, `api/tests/rbac/test_matrix.py`, `web/e2e/account-switch.spec.ts` |
| Threat model covers sign-in and tenant isolation | **Met (VERIFIED)** | [THREAT_MODEL.md](../security/THREAT_MODEL.md) sections 5 and 6 |
| All S2 issues closed with evidence | **Not met** | Section 4 |
| The owner approves Phase 3 | Given early | A29 and A37 allow development of later phases. They do not close this phase |

## 3. Results from one complete CI run

[Run 52453692755](https://github.com/Nicky123-sud/automated-crypto-trading-platform/actions/runs/52453692755) of PR #473, head `64cf505b`, 29 Dec 2026. The files of that head and of `main` at `2650344b` are identical (`git diff` is empty). Every job succeeded. The numbers below are copied from its logs.

| Check | Result |
|---|---|
| API tests | 2,158 passed; coverage 96.96% (gate 90%) |
| Database tests | 1,081 passed |
| Dashboard unit tests | 1,091 passed |
| Browser tests | Chromium 53, Firefox 52, with security keys 5, 5 and 6, pictures and accessibility 150: all passed |
| Shared, engine and governance tests | 5,071 passed, 76 skipped; `tradecore` coverage 99.41% (gate 95%). 72 of the skipped tests need a database and run in the other jobs; 4 place testnet orders and run only on the owner's machine |
| Ledger tests | 63 passed; coverage 98.54% (gate 95%) |
| Backtest, risk and ML tests | 575, 1,041 and 259 passed; coverage 98.42%, 98.83% and 100% (gates 95%, 80% and 90%) |
| Semgrep | 196 rules on 1,014 files: 0 findings |
| Python and JavaScript dependencies | No known vulnerabilities |
| gitleaks, Bandit | Passed. Bandit runs against a baseline that holds one judged point (migration 0009) |
| CodeQL | Passed. The list of alerts itself could not be read from here: NOT VERIFIED |
| Trivy | 0 fixable critical or high findings in each of our 7 images; 13 in the third-party Freqtrade image |
| ZAP, not signed in and signed in | 0 failures in both; 8 kinds and 3 kinds of warning |

## 4. What is open, and who can close it

| Issue | What exactly is missing | Who | Can the owner defer it? |
|---|---|---|---|
| #41 S2-07 price relay | A 24-hour run on the owner's computer that logs its reconnects. The run ends on 29 Dec 2026, 18:30 UTC (draft PR #459) | The laptop session writes the result down; a reviewer checks it | Yes. The relay is covered by recorded data in CI |
| #43 S2-09 dashboard foundation | The owner's own local sign-in, written down. All three criteria of the ticket have evidence in CI: sign-in against a real API, headers, install from the lock file | The owner, in one sentence with the date and commit; or the reviewer accepts the CI evidence | Not needed; this is the quickest one |
| #127 TD-03 limit for each visitor | The owner's word whether the two-address test of 28 Dec counts: the laptop was refused after 20 requests while a second address was still answered (draft PR #459) | The owner | Yes, until the platform runs behind a real proxy (S6-02) |
| #184 TD-15 item 4 | What Binance's testnet reports as `canWithdraw` for a real testnet key. No key exists yet (#11) | The owner makes the testnet key on their own machine | Yes, until the first testnet key. The strict refusal stays meanwhile |
| #254 TD-31 Parts B and C | Leaked passwords are not refused; a person is not told of every change to their sign-in. Both need the owner's choice first | The owner chooses, then it is built | Possible, but both are ASVS Level 2 items. Recommendation: do not defer them past the first invited user |
| #288 S2-15f accessibility | Step 1, 2, 4 and 5 of the [checklist](../development/ACCESSIBILITY_CHECKLIST.md) by a person. Step 3 (iPhone) needs HTTPS and may be recorded as "not done" | The owner, or a person they ask | Yes. The automatic checks stay required |
| #276 S2-15 design epic | Nothing of its own: it waits for #288 | Closes with #288 | With #288 |

**Not an open issue, but missing for the exit:**

| Item | What is missing | Who | Can the owner defer it? |
|---|---|---|---|
| Sign-in on a phone | The dashboard at an HTTPS address, then the owner's own check. No open ticket of this phase covers it | The owner decides where it belongs | Yes. Recommendation: move the phone check to Phase 6, where the address is planned (M16, S6-02) |
| O7 external reviewer | A name. The [package](SECURITY_REPORTS/external-review-package.md) is ready | The owner | Until G3 at the latest. It stays mandatory before real capital (A7) |
| Physical security key | The tests sign with a software key. No record of a physical key was found | The owner | Yes, planned for S6-02 |

## 5. Security findings of this phase

From [phase-02-review.md](SECURITY_REPORTS/phase-02-review.md), an internal review by the same AI that wrote much of the code:

| Finding | State |
|---|---|
| #255 session lifetime and list | Fixed (PR #385) |
| #382 response headers, password fields | Fixed (PR #399, #422) |
| #254 password change (ASVS 2.1.5, 2.1.6) | Fixed (PR #403) |
| #254 leaked passwords (2.1.7) | **Open**, Part B |
| #254 telling the person (2.2.3, 2.5.5, 2.8.5) | **Open**, Part C. A replaced authenticator is shown since PR #473 |
| #378 Freqtrade image, 13 findings | Accepted by the owner until its next release |

Accepted remaining risk, new in this phase: a login **without** a security key can be given a new authenticator by whoever has both the one-time link and the password. Only the platform owner's check of the person stands in between (THREAT_MODEL, RUNBOOK 8.2).

## 6. Defects and gaps of the record

- No open defect with the label critical is known in the milestone.
- The cause of one odd test failure in December (#232) was never found. The issue is closed and is to be opened again if it returns.
- The BACKLOG still says IN REVIEW or READY for work that is merged: TD-55, TD-61, TD-63 and TD-70. The register entry of TD-70 still says that its browser test has not run; it passed in the run of section 3.
- Not every ticket was compared again with every one of its criteria for this report. Section 7 shows where each one's evidence is. The closing reviews were made ticket by ticket at the time.

## 7. Every ticket

The commit is the one on `main`. The last column names tests that came with that commit or cover it today; each file exists on `main` and ran in section 3's run, unless it is a document.

| Ticket | Issue | Title | State | PR and commit | Evidence |
|---|---|---|---|---|---|
| S2-01 | [#35](https://github.com/Nicky123-sud/automated-crypto-trading-platform/issues/35) | API service skeleton: settings, logging, errors, health | Closed 2026-12-04 | [#112](https://github.com/Nicky123-sud/automated-crypto-trading-platform/pull/112) `644b923` | `api/tests/test_api_errors.py`, `api/tests/test_api_health.py`, `api/tests/test_api_logging.py` |
| S2-02 | [#36](https://github.com/Nicky123-sud/automated-crypto-trading-platform/issues/36) | Accounts, auth schema, row-level security and `api_app` role | Closed 2026-12-04 | [#116](https://github.com/Nicky123-sud/automated-crypto-trading-platform/pull/116) `84010b4` | `db/tests/test_isolation.py`, `db/tests/test_roles.py` |
| S2-03 | [#37](https://github.com/Nicky123-sud/automated-crypto-trading-platform/issues/37) | Password and TOTP login, lockout, rate limits, sessions | Closed 2026-12-07 | [#120](https://github.com/Nicky123-sud/automated-crypto-trading-platform/pull/120) `f6b8ec2` | `api/tests/auth/test_flow.py`, `api/tests/auth/test_totp.py`, `api/tests/auth/test_passwords.py` |
| S2-04 | [#38](https://github.com/Nicky123-sud/automated-crypto-trading-platform/issues/38) | RBAC with deny-by-default and permission-matrix tests | Closed 2026-12-07 | [#137](https://github.com/Nicky123-sud/automated-crypto-trading-platform/pull/137) `43675f8` | `api/tests/rbac/test_matrix.py`, `api/tests/rbac/test_roles.py`, `api/tests/test_api_errors.py` |
| S2-05 | [#39](https://github.com/Nicky123-sud/automated-crypto-trading-platform/issues/39) | Owner step-up with a hardware key (WebAuthn) | Closed 2026-12-07 | [#145](https://github.com/Nicky123-sud/automated-crypto-trading-platform/pull/145) `399f644` | `api/tests/owner/test_registration.py`, `api/tests/owner/test_revoke_and_recovery.py`, `api/tests/owner/test_stepup.py` |
| S2-05b | [#221](https://github.com/Nicky123-sud/automated-crypto-trading-platform/issues/221) | Hardware-key screens in the dashboard and virtual-authenticator E2E test | Closed 2026-12-25 | [#375](https://github.com/Nicky123-sud/automated-crypto-trading-platform/pull/375) `b95e3f6` | `web/e2e/security.keys.spec.ts`, `web/src/features/security-keys/SecurityKeys.test.tsx`, `web/src/features/security-keys/stepup.test.tsx` |
| S2-06 | [#40](https://github.com/Nicky123-sud/automated-crypto-trading-platform/issues/40) | Hash-chained audit log and verifier | Closed 2026-12-07 | [#138](https://github.com/Nicky123-sud/automated-crypto-trading-platform/pull/138) `813c498` | `api/tests/auth/test_audit_chain_api.py`, `api/tests/test_audit_verify.py`, `db/tests/test_audit_chain.py` |
| S2-07 | [#41](https://github.com/Nicky123-sud/automated-crypto-trading-platform/issues/41) | Public live-price relay through Redis | **Open** | [#153](https://github.com/Nicky123-sud/automated-crypto-trading-platform/pull/153) `5bc5396` | `api/tests/market/test_ws_prices.py`, `api/tests/rbac/test_matrix.py`, `api/tests/test_market_ws_unit.py` |
| S2-08 | [#42](https://github.com/Nicky123-sud/automated-crypto-trading-platform/issues/42) | Read-only market, portfolio and halt endpoints | Closed 2026-12-08 | [#158](https://github.com/Nicky123-sud/automated-crypto-trading-platform/pull/158) `b985d60` | `api/tests/read/test_read_db.py`, `api/tests/test_read_endpoints_unit.py` |
| S2-09 | [#43](https://github.com/Nicky123-sud/automated-crypto-trading-platform/issues/43) | Next.js dashboard foundation | **Open** | [#160](https://github.com/Nicky123-sud/automated-crypto-trading-platform/pull/160) `4a7773c` | `web/src/proxy.test.ts` (headers), `web/src/lint.test.ts`; sign-in in `web/e2e/` |
| S2-10 | [#44](https://github.com/Nicky123-sud/automated-crypto-trading-platform/issues/44) | Overview screens, phone-first | Closed 2026-12-10 | [#170](https://github.com/Nicky123-sud/automated-crypto-trading-platform/pull/170) `6a69693`, [#228](https://github.com/Nicky123-sud/automated-crypto-trading-platform/pull/228) `3d89a8c` | `web/src/features/overview/Overview.test.tsx`, `web/src/chart-csp.test.ts` |
| S2-11 | [#45](https://github.com/Nicky123-sud/automated-crypto-trading-platform/issues/45) | CI: web checks, Playwright, Trivy, ZAP | Closed 2026-12-25 | [#181](https://github.com/Nicky123-sud/automated-crypto-trading-platform/pull/181) `e07614d` | `web/e2e/` (first five files), `engine/tests/test_ci_scan_gates.py` |
| S2-12 | [#46](https://github.com/Nicky123-sud/automated-crypto-trading-platform/issues/46) | Auth threat-model update and phase security review | Closed 2026-12-26 | [#256](https://github.com/Nicky123-sud/automated-crypto-trading-platform/pull/256) `9f4c60e`, [#411](https://github.com/Nicky123-sud/automated-crypto-trading-platform/pull/411) `7612b93` | [phase-02-review.md](SECURITY_REPORTS/phase-02-review.md), THREAT_MODEL sections 5 and 6 |
| S2-13 | [#110](https://github.com/Nicky123-sud/automated-crypto-trading-platform/issues/110) | Invitations and user administration (multi-user) | Closed 2026-12-26 | [#171](https://github.com/Nicky123-sud/automated-crypto-trading-platform/pull/171) `b9026cb`, [#406](https://github.com/Nicky123-sud/automated-crypto-trading-platform/pull/406) `42c2cfc` | `api/tests/admin/test_invitations.py`, `db/tests/test_invitations.py`, `web/e2e/invitations.keys.spec.ts` |
| S2-14 | [#111](https://github.com/Nicky123-sud/automated-crypto-trading-platform/issues/111) | Per-user exchange key storage with permission check (multi-user) | Closed 2026-12-26 | [#180](https://github.com/Nicky123-sud/automated-crypto-trading-platform/pull/180) `8e40faf`, [#408](https://github.com/Nicky123-sud/automated-crypto-trading-platform/pull/408) `6b69db2` | `api/tests/keys/test_exchange_keys.py`, `db/tests/test_exchange_keys.py`, `web/e2e/exchange.keys.spec.ts` |
| S2-15 | [#276](https://github.com/Nicky123-sud/automated-crypto-trading-platform/issues/276) | AfrikaFX brand identity and design system for the dashboard | **Open** | [#206](https://github.com/Nicky123-sud/automated-crypto-trading-platform/pull/206) `ab60427` | Its sub-tickets below |
| S2-15a | [#281](https://github.com/Nicky123-sud/automated-crypto-trading-platform/issues/281) | AfrikaFX logo, favicon and app-icon assets | Closed 2026-12-26 | [#391](https://github.com/Nicky123-sud/automated-crypto-trading-platform/pull/391) `bab69c6` | `web/src/branding.test.ts`; the owner approved the logo on 25 Dec 2026 |
| S2-15b | [#279](https://github.com/Nicky123-sud/automated-crypto-trading-platform/issues/279) | Design tokens, dark and light themes, typography scale | Closed 2026-12-25 | [#371](https://github.com/Nicky123-sud/automated-crypto-trading-platform/pull/371) `f5c52da` | `web/src/design-tokens.test.ts` |
| S2-15b-2 | [#280](https://github.com/Nicky123-sud/automated-crypto-trading-platform/issues/280) | Inter and Space Grotesk fonts (OFL) served locally | Closed 2026-12-25 | [#371](https://github.com/Nicky123-sud/automated-crypto-trading-platform/pull/371) `f5c52da` | `web/src/fonts.test.ts` |
| S2-15c | [#284](https://github.com/Nicky123-sud/automated-crypto-trading-platform/issues/284) | Sign-in, sign-out and product naming | Closed 2026-12-26 | [#391](https://github.com/Nicky123-sud/automated-crypto-trading-platform/pull/391) `bab69c6` | `web/src/lib/brand.test.tsx` |
| S2-15d | [#287](https://github.com/Nicky123-sud/automated-crypto-trading-platform/issues/287) | Environment indicator pill in the top bar | Closed 2026-12-26 | [#402](https://github.com/Nicky123-sud/automated-crypto-trading-platform/pull/402) `9e36015` | `web/src/features/shell/environment.test.tsx` |
| S2-15e | [#285](https://github.com/Nicky123-sud/automated-crypto-trading-platform/issues/285) | Overview KPI cards and chart theming | Closed 2026-12-26 | [#393](https://github.com/Nicky123-sud/automated-crypto-trading-platform/pull/393) `d7ef79d` | `web/src/features/overview/figures.test.tsx` |
| S2-15f | [#288](https://github.com/Nicky123-sud/automated-crypto-trading-platform/issues/288) | Accessibility checks and visual-regression screenshots | **Open** | [#405](https://github.com/Nicky123-sud/automated-crypto-trading-platform/pull/405) `905e21a` | `web/e2e/matrix/accessibility.spec.ts`, `web/e2e/matrix/screens.spec.ts`, `web/src/fixtures-not-reachable.test.ts` |
| S2-15h | [#278](https://github.com/Nicky123-sud/automated-crypto-trading-platform/issues/278) | AfrikaFX brand guidelines, design-system and asset-register documents | Closed 2026-12-25 | [#368](https://github.com/Nicky123-sud/automated-crypto-trading-platform/pull/368) `4ebbdef` | Documents in `docs/brand/` |
| S2-15i | [#282](https://github.com/Nicky123-sud/automated-crypto-trading-platform/issues/282) | Shared dashboard components with all data states | Closed 2026-12-25 | [#373](https://github.com/Nicky123-sud/automated-crypto-trading-platform/pull/373) `52781d1` | `web/src/components/components.test.tsx` |
| S2-15j | [#283](https://github.com/Nicky123-sud/automated-crypto-trading-platform/issues/283) | App shell: sidebar, top bar and global halt banner | Closed 2026-12-25 | [#373](https://github.com/Nicky123-sud/automated-crypto-trading-platform/pull/373) `52781d1` | `web/e2e/shell.spec.ts` |
| S2-15k | [#286](https://github.com/Nicky123-sud/automated-crypto-trading-platform/issues/286) | Orders and Research screens on the design system | Closed 2026-12-26 | [#393](https://github.com/Nicky123-sud/automated-crypto-trading-platform/pull/393) `d7ef79d` | `web/src/features/orders/Orders.test.tsx`, `web/src/features/backtests/Backtests.test.tsx` |
| S2-16 | [#277](https://github.com/Nicky123-sud/automated-crypto-trading-platform/issues/277) | Authoritative trading environment and mode, verified server-side | Closed 2026-12-26 | [#372](https://github.com/Nicky123-sud/automated-crypto-trading-platform/pull/372) `c9bc183`, [#390](https://github.com/Nicky123-sud/automated-crypto-trading-platform/pull/390) `84694e9` | `api/tests/test_environment_unit.py`, `risk/tests/test_environment_refusal.py` |
| S2-17 | [#290](https://github.com/Nicky123-sud/automated-crypto-trading-platform/issues/290) | System health and bot-state reads, and the System Health page | Closed 2026-12-27 | [#345](https://github.com/Nicky123-sud/automated-crypto-trading-platform/pull/345) `f2821a7`, [#392](https://github.com/Nicky123-sud/automated-crypto-trading-platform/pull/392) `8776230`, [#434](https://github.com/Nicky123-sud/automated-crypto-trading-platform/pull/434) `7a72321` | `api/tests/test_system_unit.py`, `api/tests/test_bot_answer_forbidden_fields.py`, `web/src/features/system/SystemHealth.test.tsx` |
| S2-18 | [#291](https://github.com/Nicky123-sud/automated-crypto-trading-platform/issues/291) | Markets page (BTC, ETH and BNB prices and charts) | Closed 2026-12-26 | [#392](https://github.com/Nicky123-sud/automated-crypto-trading-platform/pull/392) `8776230` | `web/src/features/markets/Markets.test.tsx`, `web/e2e/market-pages.spec.ts` |
| S2-19 | [#292](https://github.com/Nicky123-sud/automated-crypto-trading-platform/issues/292) | Performance page from served metrics | Closed 2026-12-26 | [#392](https://github.com/Nicky123-sud/automated-crypto-trading-platform/pull/392) `8776230` | `web/src/features/performance/Performance.test.tsx`, `web/e2e/market-pages.spec.ts` |
| S2-20 | [#293](https://github.com/Nicky123-sud/automated-crypto-trading-platform/issues/293) | Strategies page: configuration versions and state (read-only) | Closed 2026-12-26 | [#402](https://github.com/Nicky123-sud/automated-crypto-trading-platform/pull/402) `9e36015` | `web/src/features/strategies/Strategies.test.tsx`, `web/e2e/strategies.spec.ts` |
| S2-21 | [#294](https://github.com/Nicky123-sud/automated-crypto-trading-platform/issues/294) | Activity log: audit read API and Activity Logs page | Closed 2026-12-26 | [#410](https://github.com/Nicky123-sud/automated-crypto-trading-platform/pull/410) `d3f0ec4` | `api/tests/audit/test_activity_routes.py`, `api/tests/audit/test_catalogue.py`, `web/e2e/activity.spec.ts` |
| S2-23 | [#380](https://github.com/Nicky123-sud/automated-crypto-trading-platform/issues/380) | Settings page for the signed-in person | Closed 2026-12-26 | [#403](https://github.com/Nicky123-sud/automated-crypto-trading-platform/pull/403) `5c57fbb` | `web/src/features/settings/settings.test.tsx`, `web/e2e/password.spec.ts` |
| TD-02 | [#113](https://github.com/Nicky123-sud/automated-crypto-trading-platform/issues/113) | Log redaction: secrets written as name=value in free text, and `signature` | Closed 2026-12-07 | [#157](https://github.com/Nicky123-sud/automated-crypto-trading-platform/pull/157) `8852eaf` | `api/tests/test_api_logging.py` |
| S2-03 prerequisite | [#115](https://github.com/Nicky123-sud/automated-crypto-trading-platform/issues/115) | Session lookup by token | Closed 2026-12-04 | [#116](https://github.com/Nicky123-sud/automated-crypto-trading-platform/pull/116) `84010b4` | `db/tests/test_isolation.py` (decision A28) |
| S3-01-F1 | [#122](https://github.com/Nicky123-sud/automated-crypto-trading-platform/issues/122) | Close a trade whose approved stop is missing (blocks S4-09) | Closed 2026-12-07 | [#133](https://github.com/Nicky123-sud/automated-crypto-trading-platform/pull/133) `00b1028` | `engine/tests/test_guard.py`, `engine/tests/test_strategy_guards.py` |
| TD-03 | [#127](https://github.com/Nicky123-sud/automated-crypto-trading-platform/issues/127) | Trusted-proxy client IP and per-email rate limit for /auth | **Open** | [#169](https://github.com/Nicky123-sud/automated-crypto-trading-platform/pull/169) `226ad02` | `api/tests/auth/test_client_rate_limits.py`, `api/tests/test_client_ip.py`, `web/src/server/forwarded-for.test.ts` |
| TD-06 | [#139](https://github.com/Nicky123-sud/automated-crypto-trading-platform/issues/139) | Audit chain lock contention: insert audit rows last and set lock_timeout | Closed 2026-12-08 | [#155](https://github.com/Nicky123-sud/automated-crypto-trading-platform/pull/155) `7226796` | `api/tests/auth/test_audit_lock_timeout.py`, `db/tests/test_audit_chain.py` |
| TD-07 | [#140](https://github.com/Nicky123-sud/automated-crypto-trading-platform/issues/140) | User erasure design: audit foreign key forbids deleting users (O22) | Closed 2026-12-10 | [#173](https://github.com/Nicky123-sud/automated-crypto-trading-platform/pull/173) `41c510d` | `api/tests/admin/test_erasure.py`, `db/tests/test_crypto_shredding.py` |
| TD-08 | [#141](https://github.com/Nicky123-sud/automated-crypto-trading-platform/issues/141) | RBAC probes for ledger, orders, balances and exchange keys | Closed 2026-12-08 | [#148](https://github.com/Nicky123-sud/automated-crypto-trading-platform/pull/148) `e67fe48` | `api/tests/rbac/test_matrix.py` |
| TD-09 | [#142](https://github.com/Nicky123-sud/automated-crypto-trading-platform/issues/142) | SECURITY_CONTROLS: residual risk of the login hash lookup | Closed 2026-12-07 | [#147](https://github.com/Nicky123-sud/automated-crypto-trading-platform/pull/147) `59ec1a5` | Document only: SECURITY_CONTROLS |
| TD-10 | [#161](https://github.com/Nicky123-sud/automated-crypto-trading-platform/issues/161) | Current-session endpoint for the dashboard | Closed 2026-12-08 | [#168](https://github.com/Nicky123-sud/automated-crypto-trading-platform/pull/168) `8c83918` | `api/tests/auth/test_current_session.py`, `web/src/api/client.test.ts`, `web/src/features/shell/Shell.test.tsx` |
| TD-11 | [#175](https://github.com/Nicky123-sud/automated-crypto-trading-platform/issues/175) | Live-price WebSocket through the dashboard's web server | Closed 2026-12-10 | [#178](https://github.com/Nicky123-sud/automated-crypto-trading-platform/pull/178) `3d842c4` | `api/tests/test_price_stream_display_only.py`, `web/src/server/ws-proxy.test.ts` |
| TD-12 | [#176](https://github.com/Nicky123-sud/automated-crypto-trading-platform/issues/176) | Login hardening follow-ups from the TD-03 and S2-13a review | Closed 2026-12-08 | [#179](https://github.com/Nicky123-sud/automated-crypto-trading-platform/pull/179) `2ba0107` | `api/tests/admin/test_invitations.py`, `api/tests/auth/test_audit_cap.py`, `api/tests/auth/test_flow.py` |
| TD-13 | [#182](https://github.com/Nicky123-sud/automated-crypto-trading-platform/issues/182) | Price endpoints must keep the stored source label (A40) | Closed 2026-12-09 | [#186](https://github.com/Nicky123-sud/automated-crypto-trading-platform/pull/186) `0dd5f6d` | `api/tests/test_market_ws_unit.py`, `api/tests/test_price_source_labels.py` |
| TD-14 | [#183](https://github.com/Nicky123-sud/automated-crypto-trading-platform/issues/183) | Fix fixable CRITICAL/HIGH image vulnerabilities found by Trivy | Closed 2026-12-25 | [#187](https://github.com/Nicky123-sud/automated-crypto-trading-platform/pull/187) `f66c7f9`, [#181](https://github.com/Nicky123-sud/automated-crypto-trading-platform/pull/181) `e07614d` | The `images` job: 0 fixable findings in our images |
| TD-15 | [#184](https://github.com/Nicky123-sud/automated-crypto-trading-platform/issues/184) | Follow-ups from the review of S2-14a and S2-11 | **Open** | [#242](https://github.com/Nicky123-sud/automated-crypto-trading-platform/pull/242) `b5aab39`, [#369](https://github.com/Nicky123-sud/automated-crypto-trading-platform/pull/369) `cf37803` | `api/tests/keys/test_exchange_keys.py`, `engine/tests/test_ci_scan_coverage.py` |
| TD-16 | [#188](https://github.com/Nicky123-sud/automated-crypto-trading-platform/issues/188) | Bump base-image digests when rebuilt Debian images appear (TD-14 follow-up) | Closed 2026-12-25 | [#181](https://github.com/Nicky123-sud/automated-crypto-trading-platform/pull/181) `e07614d` | The `images` job: 0 fixable findings in our images |
| TD-22 | [#201](https://github.com/Nicky123-sud/automated-crypto-trading-platform/issues/201) | Idempotent issue publishing: match by spec ID, read TD specs, dry run by default | Closed 2026-12-10 | [#202](https://github.com/Nicky123-sud/automated-crypto-trading-platform/pull/202) `8b16a88` | `engine/tests/test_publish_issues.py` |
| TD-23 | [#208](https://github.com/Nicky123-sud/automated-crypto-trading-platform/issues/208) | Overview: mobile key-metrics layout in two columns, no awkward word breaks | Closed 2026-12-25 | [#228](https://github.com/Nicky123-sud/automated-crypto-trading-platform/pull/228) `3d89a8c` | `web/src/features/overview/Overview.test.tsx` |
| TD-24 | [#209](https://github.com/Nicky123-sud/automated-crypto-trading-platform/issues/209) | Overview: use desktop screen width better | Closed 2026-12-25 | [#228](https://github.com/Nicky123-sud/automated-crypto-trading-platform/pull/228) `3d89a8c` | `web/src/features/overview/Overview.test.tsx` |
| TD-25 | [#210](https://github.com/Nicky123-sud/automated-crypto-trading-platform/issues/210) | Overview chart: replace the ambiguous "LIVE" label with "LIVE MARKET DATA" | Closed 2026-12-25 | [#228](https://github.com/Nicky123-sud/automated-crypto-trading-platform/pull/228) `3d89a8c` | `web/src/features/overview/Overview.test.tsx` |
| TD-26 | [#211](https://github.com/Nicky123-sud/automated-crypto-trading-platform/issues/211) | Overview: guard the unavailable-data behaviour (never fabricate values) and halt visibility | Closed 2026-12-25 | [#228](https://github.com/Nicky123-sud/automated-crypto-trading-platform/pull/228) `3d89a8c` | `web/src/features/overview/Overview.test.tsx` |
| TD-27 | [#222](https://github.com/Nicky123-sud/automated-crypto-trading-platform/issues/222) | Bandit scans all of the platform's Python code (engine, risk, backtest) | Closed 2026-12-10 | [#229](https://github.com/Nicky123-sud/automated-crypto-trading-platform/pull/229) `5a302cc` | The Bandit step of the `security` job |
| TD-28 | [#232](https://github.com/Nicky123-sud/automated-crypto-trading-platform/issues/232) | Deterministic lockout tests: one clock for rows and requests | Closed 2026-12-27 | [#240](https://github.com/Nicky123-sud/automated-crypto-trading-platform/pull/240) `badee17` | `api/tests/auth/test_no_lockout.py` |
| TD-31 | [#254](https://github.com/Nicky123-sud/automated-crypto-trading-platform/issues/254) | Credential lifecycle (ASVS V2 finding of S2-12 Part A) | **Open** | [#403](https://github.com/Nicky123-sud/automated-crypto-trading-platform/pull/403) `5c57fbb` | `api/tests/auth/test_password_change.py`, `db/tests/test_users_lookup.py`, `web/e2e/password.spec.ts` |
| TD-32 | [#255](https://github.com/Nicky123-sud/automated-crypto-trading-platform/issues/255) | Session lifetime and session listing (ASVS V3 finding of S2-12 Part A) | Closed 2026-12-26 | [#385](https://github.com/Nicky123-sud/automated-crypto-trading-platform/pull/385) `558cf04` | `api/tests/auth/test_session_lifetime.py`, `api/tests/auth/test_session_races.py`, `web/e2e/sessions.spec.ts` |
| TD-40 | [#321](https://github.com/Nicky123-sud/automated-crypto-trading-platform/issues/321) | Local stack passes the security-key, bot-connection and origin settings to the API | Closed 2026-12-24 | [#340](https://github.com/Nicky123-sud/automated-crypto-trading-platform/pull/340) `d975315` | `engine/tests/test_local_stack_tool.py` |
| TD-41 | [#322](https://github.com/Nicky123-sud/automated-crypto-trading-platform/issues/322) | Switch to the platform admin view in the dashboard | Closed 2026-12-26 | [#394](https://github.com/Nicky123-sud/automated-crypto-trading-platform/pull/394) `3a2fa15` | `api/tests/auth/test_current_session.py`, `web/e2e/admin-view.spec.ts`, `web/src/features/admin-view/ViewSwitch.test.tsx` |
| TD-43 | [#347](https://github.com/Nicky123-sud/automated-crypto-trading-platform/issues/347) | Free a closed page's live-price connection at once | Closed 2026-12-25 | [#370](https://github.com/Nicky123-sud/automated-crypto-trading-platform/pull/370) `6a148e4` | `api/tests/market/test_ws_prices_release.py`, `web/e2e/price-connection.spec.ts` |
| TD-52 | [#363](https://github.com/Nicky123-sud/automated-crypto-trading-platform/issues/363) | Scan the risk, marketfeed and practicefeed images as well | Closed 2026-12-25 | [#369](https://github.com/Nicky123-sud/automated-crypto-trading-platform/pull/369) `cf37803` | `engine/tests/test_ci_scan_coverage.py` |
| TD-54 | [#381](https://github.com/Nicky123-sud/automated-crypto-trading-platform/issues/381) | Forgotten password: a one-time link from the platform owner | Closed 2026-12-26 | [#407](https://github.com/Nicky123-sud/automated-crypto-trading-platform/pull/407) `29b637f` | `api/tests/admin/test_password_reset.py`, `db/tests/test_password_resets.py`, `web/e2e/password-reset.keys.spec.ts` |
| TD-55 | [#382](https://github.com/Nicky123-sud/automated-crypto-trading-platform/issues/382) | Response headers on API answers and static files, and password-field help | Closed 2026-12-27 | [#399](https://github.com/Nicky123-sud/automated-crypto-trading-platform/pull/399) `f2fdc38`, [#422](https://github.com/Nicky123-sud/automated-crypto-trading-platform/pull/422) `a177f1a` | `api/tests/rbac/test_matrix.py`, `web/src/server/response-rules.test.ts`, `web/e2e/password-fields.spec.ts` |
| TD-56 | [#383](https://github.com/Nicky123-sud/automated-crypto-trading-platform/issues/383) | The one-command start also runs and checks the practice account's service | Closed 2026-12-26 | [#384](https://github.com/Nicky123-sud/automated-crypto-trading-platform/pull/384) `2f5fb66` | `engine/tests/test_local_stack_tool.py` |
| TD-57 | [#386](https://github.com/Nicky123-sud/automated-crypto-trading-platform/issues/386) | A screen to set the practice account's starting balance | Closed 2026-12-26 | [#395](https://github.com/Nicky123-sud/automated-crypto-trading-platform/pull/395) `2d5df6b` | `web/e2e/practice-balance.keys.spec.ts`, `web/src/features/practice-balance/practice-balance.test.tsx` |
| TD-58 | [#387](https://github.com/Nicky123-sud/automated-crypto-trading-platform/issues/387) | Split the quality check so that its tests run side by side | Closed 2026-12-26 | [#388](https://github.com/Nicky123-sud/automated-crypto-trading-platform/pull/388) `7a282b2` | The CI run itself (section 3) |
| TD-59 | [#396](https://github.com/Nicky123-sud/automated-crypto-trading-platform/issues/396) | Split the browser check so that its tests run side by side | Closed 2026-12-26 | [#397](https://github.com/Nicky123-sud/automated-crypto-trading-platform/pull/397) `063818b` | `web/src/e2e-parts.test.ts` |
| TD-61 | [#417](https://github.com/Nicky123-sud/automated-crypto-trading-platform/issues/417) | A random request ID must not look like a card number to the ZAP check | Closed 2026-12-27 | [#418](https://github.com/Nicky123-sud/automated-crypto-trading-platform/pull/418) `d1bf979` | `api/tests/test_api_errors.py` |
| TD-63 | [#437](https://github.com/Nicky123-sud/automated-crypto-trading-platform/issues/437) | Run the pictures and accessibility checks as their own part of the browser check | Closed 2026-12-27 | [#439](https://github.com/Nicky123-sud/automated-crypto-trading-platform/pull/439) `951ea50` | The CI run itself (section 3) |
| TD-66 | [#446](https://github.com/Nicky123-sud/automated-crypto-trading-platform/issues/446) | The System Health page shows whether market data is current | Closed 2026-12-29 | [#465](https://github.com/Nicky123-sud/automated-crypto-trading-platform/pull/465) `a1eafaf` | `api/tests/read/test_market_data_db.py`, `web/src/features/system/marketData.test.tsx` |
| TD-68 | [#448](https://github.com/Nicky123-sud/automated-crypto-trading-platform/issues/448) | A screen to give and take back read-only access to an account | Closed 2026-12-29 | [#467](https://github.com/Nicky123-sud/automated-crypto-trading-platform/pull/467) `72787f5` | `api/tests/admin/test_viewer_list.py`, `db/tests/test_invitations.py`, `db/tests/test_viewer_access.py` |
| TD-70 | [#450](https://github.com/Nicky123-sud/automated-crypto-trading-platform/issues/450) | A user who lost their authenticator can get back in safely | Closed 2026-12-29 | [#473](https://github.com/Nicky123-sud/automated-crypto-trading-platform/pull/473) `2650344` | `api/tests/admin/test_authenticator_reset.py`, `api/tests/auth/test_current_session.py`, `db/tests/test_authenticator_resets.py` |
| TD-73 | [#453](https://github.com/Nicky123-sud/automated-crypto-trading-platform/issues/453) | Bring the status documents up to date, and scan the chaos scripts too | Closed 2026-12-29 | [#469](https://github.com/Nicky123-sud/automated-crypto-trading-platform/pull/469) `7c14662`, [#470](https://github.com/Nicky123-sud/automated-crypto-trading-platform/pull/470) `b2be1b1` | The Bandit step of the `security` job; documents |

### Governance and documents in the same milestone

| Issue | Title | State | PR and commit |
|---|---|---|---|
| [#123](https://github.com/Nicky123-sud/automated-crypto-trading-platform/issues/123) | Record A34 (conditional self-merge) and A35 (#122 authorised); S3-01 DONE in BACKLOG | Closed 2026-12-07 | [#124](https://github.com/Nicky123-sud/automated-crypto-trading-platform/pull/124) `054d769` |
| [#125](https://github.com/Nicky123-sud/automated-crypto-trading-platform/issues/125) | A34: widen the critical-change list and require Claude Web's merge recommendation | Closed 2026-12-07 | [#126](https://github.com/Nicky123-sud/automated-crypto-trading-platform/pull/126) `568a897` |
| [#128](https://github.com/Nicky123-sud/automated-crypto-trading-platform/issues/128) | Record A36 (real name, supersedes A31) and A37 (Phases 3 to 9 development authorised) | Closed 2026-12-07 | [#130](https://github.com/Nicky123-sud/automated-crypto-trading-platform/pull/130) `1723368` |
| [#131](https://github.com/Nicky123-sud/automated-crypto-trading-platform/issues/131) | Record A38: READY batches; continue past critical PRs (replaces stop-after-each-ticket) | Closed 2026-12-07 | [#132](https://github.com/Nicky123-sud/automated-crypto-trading-platform/pull/132) `15a9818` |
| [#204](https://github.com/Nicky123-sud/automated-crypto-trading-platform/issues/204) | Record A59 (parallel development and bulk merge of non-critical PRs) in the governance docs | Closed 2026-12-24 | [#270](https://github.com/Nicky123-sud/automated-crypto-trading-platform/pull/270) `077b215` |
| [#220](https://github.com/Nicky123-sud/automated-crypto-trading-platform/issues/220) | Docs: backlog sync before batch 9 | Closed 2026-12-11 | [#224](https://github.com/Nicky123-sud/automated-crypto-trading-platform/pull/224) `92f49d5` |
| [#231](https://github.com/Nicky123-sud/automated-crypto-trading-platform/issues/231) | Docs: backlog sync before batch 10 | Closed 2026-12-24 | [#270](https://github.com/Nicky123-sud/automated-crypto-trading-platform/pull/270) `077b215` |
| [#247](https://github.com/Nicky123-sud/automated-crypto-trading-platform/issues/247) | Docs: backlog sync before batch 11c | Closed 2026-12-14 | [#248](https://github.com/Nicky123-sud/automated-crypto-trading-platform/pull/248) `e69c452` |
| [#257](https://github.com/Nicky123-sud/automated-crypto-trading-platform/issues/257) | Docs: backlog sync before batch 11e | Closed 2026-12-14 | [#258](https://github.com/Nicky123-sud/automated-crypto-trading-platform/pull/258) `1e377dc` |
| [#275](https://github.com/Nicky123-sud/automated-crypto-trading-platform/issues/275) | Record A62 and sync every phase's specs and issues to GitHub | Closed 2026-12-27 | [#306](https://github.com/Nicky123-sud/automated-crypto-trading-platform/pull/306) `a1e4459` |

**Moved out:** S2-15g (#289, the name in authenticator apps) moved to Phase 8 by the owner (A70).

## 8. What would turn this into a pass

1. #41, #43, #127, #184, #288 and #276 closed, or deferred by the owner in writing, each by number.
2. #254 Parts B and C built, or deferred in writing.
3. A decision where the phone check belongs, and a name or a date for O7.
4. This report brought up to date with a new complete CI run.

## 9. Owner sign-off

| | |
|---|---|
| Decision (pass, fail, or pass with these deferrals) | |
| Deferred issues, by number | |
| Name and date | |
