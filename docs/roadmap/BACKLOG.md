# Backlog and ticket states

The single list of every ticket and its state ([EXECUTION_PROTOCOL.md](../EXECUTION_PROTOCOL.md), section 2). **Claude Web marks tickets `READY` in batches, worked in dependency order within each workstream** (A29, 5 Dec 2026, started with a Phase 2 track and a Phase 3 research track; batches since A38, 7 Dec 2026; parallel workstreams and caps under A59). Claude Code works only on READY tickets.

Last updated: 24 Dec 2026 (owner's refresh of #270: DONE for #274 and #309 to #316 with commits; TD-38 and TD-39 added; Now table rewritten; the owner's decisions of 24 Dec are A64 to A71, #320). Before that, 15 Dec 2026 (batch 14 F1: #269, #271, #272 and #273 merged; batch 14 Now table; TD-36 READY; TD-37 held until A61 is in effect). Before that, 14 Dec 2026, evening (sync before batch 13, #231: DONE with commits for #246 `cfd4221`, #219 `1303026`, #258 `1e377dc`, #259 `848d9a4`, #260 `aad5027`, #263 `08bf31a`, #265 `d51f879`, #264 `94d8baf`; batch 13 Now table; parts READY for S3-12 Part C, S4-14 Part B, S4-06 Part A, S4-16 Part B, TD-33). Before that, 14 Dec 2026 (backlog sync before batch 11e, #257: DONE with commits for #244, #243, #236, #238, #239, #240, #237, #248, #241, #249, #250, #251, #256, #252, #253 and #242; S4-09 refined to the full standard and TD-21 folded in; S3-11 and S2-12 ticket files to the full standard; TD-31 and TD-32 proposed scopes; batch 11e Now table; A1.3 option A approved by the owner 14 Dec 13:11 UTC; TD-33 filed). Before that, 11 Dec 2026, midday (backlog sync before batch 11c, #247: refinements S7-01 Part A, S6-09 Part A, S7-04 Part A). Before that, 11 Dec 2026 (backlog sync before batch 10, #231: #224, S3-12, TD-18 to TD-20, S3-08, TD-27 and S3-06 DONE; refinements S4-04 Part A/B, S4-12 Part A/B, S5-09 Part A, S6-10 Part A; new S4-16, TD-28, TD-29; batch 10 Now table). Before that, 10 Dec 2026, evening (backlog sync before batch 9, #220: S4-03, S4-05, S3-05, S3-09a, S2-10, TD-22 DONE; TD-18 to TD-21 issues #214 to #217; S2-05b #221, TD-27 #222 and S3-12 #223 published; batch 9 Now table). Before that, 10 Dec 2026 (backlog sync before batch 8: S3-10, S4-02, TD-17, S4-07a and S3-04 DONE; earlier DONE rows corrected; S4-05 dependencies aligned with its header). Before that, 9 Dec 2026, evening (TD-18 to TD-21 filed from the review of PRs #193 and #194, specs only). Before that, 9 Dec 2026 (TD-12, TD-13, TD-11, S2-14a merged; TD-14 partly; TD-16 filed). Before that, 8 Dec 2026, night (review of PRs #178 to #181; TD-13, TD-14, TD-15 filed). Before that, 8 Dec 2026, evening (O4 resolved as option B, A53: S4-08 and S4-15 refined; fifth batch refined: TD-11, TD-12 (new, #176), TD-02, S2-14a, S2-13b; S2-14 split). Before that, 8 Dec 2026, 03:40 UTC (owner decisions A42 to A47: S3 storage, S2-11 tools, O12, O10, O18 testnet orders, no automatic merges; fourth batch refined: S2-11, S2-05b, S3-10, S3-04, S3-05, S3-09a, S3-06, S3-08, S3-11, S4-03, S4-05, S4-10, S4-11, S4-07b). Before that, 8 Dec 2026, morning (all nine batch PRs merged: #148 `e67fe48`, #149 `882feb8`, #153 `5bc5396`, #154 `5836ef0`, #155 `7226796`, #156 `6cf8279`, #158 `b985d60`, #159 `f9e9dad`, #160 `4a7773c`; third batch refined: TD-10, TD-03, S2-10, S2-13a, S4-02, S4-07a). Before that, 8 Dec 2026, early morning (Claude Web review of the nine batch PRs #148, #149, #153 to #156, #158 to #160: every batch ticket is IN REVIEW; TD-10 (#161) filed and refined; TD-03 (#127) refined with the dashboard hop; next Phase 2 batch proposed: fixes, TD-10, TD-03). Before that, 7 Dec 2026, late evening (S2-05, S4-01, TD-05 and TD-09 DONE: PRs #145, #151, #150, #147; TD-08 and TD-01 in review, PRs #148 and #149). Before that (second batch refined: TD-09, TD-08, S2-08, S2-09 (web packages approved by the owner), TD-01, TD-05, S3-03, S4-01; TD-08 and TD-09 ticket files added). Earlier the same day (S2-04 and S2-06 DONE, PRs #137 and #138; S2-05 REFINED after the owner's decision; S2-05b split out; S2-07, TD-02, TD-06, TD-04 and S3-02 REFINED; owner's real-data rule added to dashboard tickets). Update this file in the same PR as any state change.

## Now

State at `main` = `f2821a7` (25 Dec 2026). A47 stands: every PR waits for the owner's "merge N". A59 caps apply: at most three unmerged PRs per track. Earlier batches are in the git history of this file. The order below is the proposed order of work; it marks nothing READY.

| Order | Track | Scope | Issue | Critical | Start when |
|---|---|---|---|---|---|
| 1 | Backend | M19 probe script hardening (script and mocked tests only; the probe is not run) | #12 | Yes | In review (PR #343); its specification is in PR #206 |
| 2 | Backend | TD-39 cancel-on-halt follow-ups | #319 | Yes | In review (PR #354) |
| 3 | Backend | TD-38 caller-key wiring and account status | #318 | Yes | In review (PR #356) |
| 4 | Backend | S4-14 Part C adversarial tests | #72 | No (tests) | After 3 |
| 5 | Backend | TD-31 Part A, TD-32 and S7-02 Part A | #254, #255, #94 | Yes, except #94 | The owner's approvals are recorded (A66, A67 and A69, #320); each ticket is still to be refined and marked READY |
| 1 | Docs | Record A59 and A61 | #204 | Yes (governance doc) | After this PR merges |
| 2 | Frontend | S2-16a `GET /api/v1/environment` | #277 | No, unless it touches auth or roles | PR #206 merged |
| - | Backend | TD-37 confirm rate within the approval | #268 | Yes | A61 in effect |

| State | Tickets |
|---|---|
| **IN REVIEW (each waits for the owner's own "merge N")** | #306 phase sync and A62 (governance doc); #206 M19 package and AfrikaFX specs; #228 Overview follow-ups (screenshot review); #337 specs of #321 to #336; #343 M19 script; #354 TD-39; #355 A73 trial; #356 TD-38; #357 TD-46 |
| **Other open** | #205 (A59, to be superseded by the A61 recording PR); #308 (A63, replaced by A73, #339) |
| **Issues open on purpose** | #232 (TD-28 cause, NOT VERIFIED), #223 (sideways rule, owner), #57 (Phase 3 gate report; Playwright case after #181), #46 (Part B), #67, #68, #217 and #235 (owner-run testnet cases) |
| **WAITING** | None |
| **BLOCKED** | S4-11 (#69): the owner's M19 probe run. S4-12 Part B (#70): S4-11 and the owner's authorisation of the induced-difference run. S4-08 (#66) and S4-15 (#73): S4-10 and S4-11 runs. S4-06 Part B (#64): threshold values, after calibration and backtests. S4-13 Part B (#71): O1, kept unset by the owner |
| **Owner actions** | The merges above, one at a time; the #223 sideways rule after the study; naming O7; confirming the three queue items marked "probably resolved" (Phase 2 start, O14, A48 detail); M19 case authorisation; each `testnet_orders` run by name; the 24-hour recorder run and calibration; D-A; `PII_KEK` offline backup; the laptop checks (#41, #43, #127, #29, #2, #11) |
| Not authorised | Live mode, real money, production credentials or infrastructure, `terraform apply` and cloud spend, risk-limit or scope changes, any testnet order run (A46: only on the owner's machine with the owner's testnet key, never in CI, and only for runs the owner names) |

## Phase 1: Foundation and financial core (authorised, A19)

| Ticket | Issue / PR | State | Notes |
|---|---|---|---|
| S1-01 Governance baseline | #2 | BLOCKED | Closes through CO-1 |
| S1-02 Tooling | #3 / #14 | DONE | |
| S1-03 CI and scans | #4 / #16 | DONE | |
| S1-04 Local stack | #5 / #19 | DONE | |
| S1-05 Migrations | #6 / #21 | DONE | |
| S1-06 Money core and sizing | #7 / #17 | DONE | Runtime limit checks are Phase 4 |
| S1-07 Metrics | #8 / #18 | DONE | Deflated Sharpe is S3-05 |
| S1-08 Candles | #9 / #23 | DONE | Unit-test debt: TD-01 |
| S1-09 Recorder | #10 / #26 | DONE | 24 h evidence (run 47004145959, five segments) accepted under O19; PR #26 merged by the owner on 4 Dec 2026 (`07c183c`) |
| S1-10 Key checker | #11 / #22 | BLOCKED | Closes through CO-3 |
| S1-11 Spikes | #12 / #25 | BLOCKED | CO-4; CO-8 not authorised |
| S1-12 Terraform skeleton | #13 / #24 | DONE | Never applied |
| S1-13 Knowledge base | #27, #32 / #33 | DONE | CO-6; merged by the owner 3 Dec (PR #28 superseded) |
| #29 CodeQL alerts | #29 / #34 | BLOCKED | PR #34 merged 3 Dec (O20: fix-forward); the owner confirms both alerts closed |
| #30 Merge rule | #30 / #31 | DONE | CO-2 |

### Closeout tickets
| Ticket | State | Blocked by |
|---|---|---|
| [CO-1](../sprint-1/closeout/CO-1-governance-evidence.md) | BLOCKED | Owner actions |
| [CO-2](../sprint-1/closeout/CO-2-merge-governance-prs.md) | DONE | Owner merged PR #31 and PR #33 on 3 Dec |
| [CO-3](../sprint-1/closeout/CO-3-keycheck-testnet-run.md) | BLOCKED | The owner at their machine with a testnet key. Becomes READY again when S2-01 is not READY, or on the owner's request |
| [CO-4](../sprint-1/closeout/CO-4-m19-info-evidence.md) | REFINED | CO-3 |
| [CO-5](../sprint-1/closeout/CO-5-recorder-evidence.md) | DONE | O19 accepted; PR #26 merged on 4 Dec 2026 |
| [CO-6](../sprint-1/closeout/CO-6-knowledge-base-merge.md) | DONE | PR #33 merged 3 Dec |
| [CO-7](../sprint-1/closeout/CO-7-codeql-29.md) | BLOCKED | PR #34 merged; the owner confirms the alerts closed |
| [CO-8](../sprint-1/closeout/CO-8-m19-probe.md) | NOT AUTHORISED | O18 |
| [CO-9](../sprint-1/closeout/CO-9-phase-1-report.md) | BLOCKED | CO-1, CO-3, CO-4, CO-5, CO-7 |

## Phases 2 to 9

**Phase and issue sync (15 Dec 2026, #275, A62).** Every phase 2 to 9 ticket below has a GitHub issue in its phase milestone. Filed in this sync, all not READY: S2-15 epic #276 and S2-16 #277 (specs in PR #206), the AfrikaFX frontend tickets S2-15a to S2-15k (#278 to #289; S2-15g #289 moved to Phase 8 on 24 Dec 2026), screens and reads S2-17 to S2-21 (#290 to #294), phase completion reports S2-22 #295, S3-13 #296, S4-19 #299, S5-10 #300, S6-13 #303, risk and stop reads S4-17 #297, positions page S4-18 #298, observability S6-11 #301, notifications S6-12 #302, multi-user data protection S8-05 #304 and the go-live cutover runbook S8-06 #305. A62 approves development and readiness work only; gates, live trading, production, real money, cloud spend and testnet order runs keep their own approvals.

**Phase 2 is approved (A26, 3 Dec 2026)** and is multi-user from the start (A27, [ADR-012](../adr/ADR-012-multi-user-non-custodial.md)). Its tickets are refined one at a time before each becomes READY. **A29 (5 Dec 2026):** the Phase 3 research tickets S3-01 to S3-06 and S3-08 are approved to run as a parallel track once O15 and O16 are decided; S3-07, S3-09, S3-10, S3-11 and TD-01 keep their own gates. **A37 (7 Dec 2026): development of Phases 3 to 9 is authorised.** Tickets still become READY one per track, set by Claude Web, and each keeps its own "Depends on" (owner decisions, ADR approvals, G3 for Phase 8). Live steps, real money, cloud spend and order-generating testnet runs each still need the owner's separate written approval, and no gate is passed without its formal assessment. Each one has a GitHub issue (A25); the issue's existence does not authorise work. Each is a 16-field specification (`SPEC`). Claude Web refines it to the full standard before it can be READY (protocol, section 6). The order within a phase is the order of the table unless "Depends on" says otherwise. High-risk tickets are marked ⚠: they get a detailed review, and those touching risk, execution, keys or auth also need the external review before real capital (A7, O7).


### Phase 2: Backend and owner dashboard

| Ticket | Title | Priority | Depends on | Requirements |
|---|---|---|---|---|
| [S2-01](issues/phase-02/S2-01-api-service-skeleton.md) #35 | API service skeleton: settings, logging, errors, health | critical | Phase 1 complete; owner approval of Phase 2; FastAPI, Pydantic v2, pydantic-settings, SQLAlchemy 2 (async), asyncpg, structlog and uvicorn added to the tooling inventory and approved | NFR-03, NFR-10 |
| [S2-02](issues/phase-02/S2-02-auth-schema.md) #36 ✅ DONE (PR #116, `84010b4`) | Auth schema migration and `api_app` role | critical | S2-01 | FR-01, FR-02, NFR-03 |
| [S2-03](issues/phase-02/S2-03-password-totp-login.md) #37 ✅ DONE (PR #120, `f6b8ec2`) | Password and TOTP login, lockout, rate limits, sessions | critical | S2-02 (DONE); argon2-cffi, pyotp and cryptography approved by the merge of the READY PR | FR-01, NFR-03 |
| [#122](https://github.com/Nicky123-sud/automated-crypto-trading-platform/issues/122) ⚠ S3-01-F1 | Close a trade whose approved stop is missing (fail closed; blocks S4-09). **DONE** (PR #133, `00b1028`, 7 Dec 2026) | high | S3-01 (DONE); authorised by A35 (6 Dec 2026); READY set by Claude Web | ADR-003, ADR-009 |
| [S2-04](issues/phase-02/S2-04-rbac.md) ⚠ #38 | RBAC with deny-by-default and permission-matrix tests; `users` lookup functions (migration 0004). **DONE** (PR #137, `43675f8`, 7 Dec 2026) | critical | S2-03 | FR-02 |
| [S2-05](issues/phase-02/S2-05-owner-step-up.md) ⚠ #39 | Owner step-up with a hardware key (WebAuthn): API, database (migration 0006), several keys per user, revocation, simulated-authenticator tests. **DONE** (PR #145, `399f644`, 7 Dec 2026) | critical | S2-04 (DONE), S2-06 (DONE); `webauthn` approved by the owner (7 Dec 2026) | FR-01 (Provisional hardware-key step-up), NFR-03 |
| [S2-05b](issues/phase-02/S2-05b-step-up-web-ui.md) ⚠ #221 | Hardware-key screens and virtual-authenticator E2E test (split from S2-05). **IN REVIEW** (25 Dec): screens, dialog and browser test | high | S2-05, S2-09, S2-11 | FR-01, NFR-08 |
| [S2-06](issues/phase-02/S2-06-audit-hash-chain.md) ⚠ #40 | Hash-chained audit log and verifier (migration 0005 planned). **DONE** (PR #138, `813c498`, 7 Dec 2026) | critical | S2-02, S2-03 | FR-31 (Provisional: grants plus hash-chaining) |
| [S2-07](issues/phase-02/S2-07-live-price-relay.md) #41 | Public live-price relay through Redis. **DONE** (PR #153, `5bc5396`; issue open for the owner's 24-hour run) | high | S2-01; S1-09 recorder patterns | FR-05 (live prices by WebSocket) |
| [S2-08](issues/phase-02/S2-08-read-endpoints.md) #42 | Read-only market, portfolio and halt endpoints. **DONE** (PR #158, `b985d60`) | high | S2-04, S2-07 | FR-07, FR-08 (data), FR-09 (read only) |
| [S2-09](issues/phase-02/S2-09-web-foundation.md) #43 | Next.js dashboard foundation. **DONE** (PR #160, `4a7773c`; issue open for the owner's local login check) | high | S2-08; Next.js, React, TypeScript, ESLint, Vitest and openapi-typescript approved in the tooling inventory | FR-07, NFR-08 |
| [S2-10](issues/phase-02/S2-10-overview-screens.md) #44 | Overview screens, phone-first. **DONE** (PR #170, `6a69693`; chart: Lightweight Charts 5.3.0, approved by the owner 8 Dec); follow-ups TD-23 to TD-26 | high | S2-09, TD-10 | FR-07, FR-08 (view, partial), NFR-08 |
| [S2-11](issues/phase-02/S2-11-ci-web-e2e-dast.md) #45 | CI: web checks, Playwright, Trivy, ZAP. **DONE** (PR #181, `e07614d`) | critical | S2-09, S2-10; Trivy and OWASP ZAP pinned in the tooling inventory | NEW-5, NFR-10 |
| [S2-13](issues/phase-02/S2-13-invitations-user-admin.md) ⚠ #110 | Invitations and user administration (multi-user). Split: **S2-13a DONE** (PR #171, `b9026cb`); **S2-13b** (screens) built on `feat/110-invitation-screens`, waits for the owner's merge | critical | S2-04, S2-05 | NEW-8, FR-01, FR-02 |
| [TD-02](issues/phase-02/TD-02-free-text-log-redaction.md) #113 | Log redaction: name=value secrets in free text, and `signature`. **DONE** (PR #157, `8852eaf`) | high | S2-01 | NFR-03 |
| [TD-03](issues/phase-02/TD-03-trusted-proxy-client-ip.md) ⚠ #127 | Trusted-proxy client IP and per-email rate limit for `/api/v1/auth`. **DONE** (PR #169, `226ad02`; the issue waits for the owner's check) | medium | S2-03 (DONE); before S6-02 or any deployment behind a proxy | FR-01, NFR-03 |
| [TD-07](issues/phase-02/TD-07-crypto-shredding-erasure.md) ⚠ #140 | Personal-data erasure by crypto-shredding (A48, nine owner conditions). **DONE** (PR #173, `41c510d`) | critical | S2-06 (DONE), S2-13a; A48 | FR-01, FR-31, NEW-8, NFR-03 |
| [TD-06](issues/phase-02/TD-06-audit-lock-timeout.md) ⚠ #139 | Audit chain lock contention: audit rows last, `lock_timeout`. **DONE** (PR #155, `7226796`) | high | S2-06 (DONE); before engine code writes audit rows | FR-31, NFR-01 |
| [TD-08](issues/phase-02/TD-08-rbac-ledger-probes.md) #141 | RBAC probes for the capital ledger; later per-account tables join the probes. **DONE** (PR #148, `e67fe48`) | medium | S2-04 (DONE) | FR-02, NEW-8 |
| [TD-09](issues/phase-02/TD-09-login-hash-residual-risk.md) #142 | SECURITY_CONTROLS: residual risk of the login hash lookup. **DONE** (PR #147, `59ec1a5`) | low | S2-04 (DONE) | NFR-03 |
| [TD-10](issues/phase-02/TD-10-current-session-endpoint.md) ⚠ #161 | Current-session endpoint for the dashboard (proposed in PR #160). **DONE** (PR #168, `8c83918`) | high | S2-09 (#43, PR #160) | FR-01, FR-02, NEW-8 |
| [TD-11](issues/phase-02/TD-11-web-websocket-proxy.md) ⚠ #175 | Live-price WebSocket through the dashboard's web server (found with S2-10: the upgrade gets a 404, so prices poll). **DONE** (PR #178, `3d842c4`; pushed prices in the browser need S2-10 #170) | medium | S2-07, S2-09, TD-03 (#169) | FR-05, NFR-08 |
| [TD-12](issues/phase-02/TD-12-login-hardening-followups.md) ⚠ #176 | Login hardening follow-ups: IPv6 /64 grouping, revoke pending TOTP session after 5 bad codes, rate-limit throttle and refusal audit rows. **DONE** (PR #179, `2ba0107`) | medium | TD-03, S2-13a | NFR-03, NEW-8 |
| [TD-13](issues/phase-02/TD-13-price-source-labels.md) #182 | Price endpoints keep the stored source label; relay `public` maps to `live`, unknown to `unavailable` (A40 defect found by S2-11). **DONE** (PR #186, `0dd5f6d`) | high | S2-07, S2-08 | A40, FR-07 |
| [TD-14](issues/phase-02/TD-14-image-vulnerabilities.md) ⚠ #183 | Fix fixable CRITICAL/HIGH image vulnerabilities (base-image digests; remove npm and corepack from the web runtime). **DONE** (PR #187, `f66c7f9`: npm removed; the 12 Debian findings cleared by TD-16, PR #181) | high | S2-11 finding | NFR-03, A43 |
| [TD-15](issues/phase-02/TD-15-s2-14a-s2-11-followups.md) #184 | Follow-ups from the S2-14a and S2-11 review (count after step-up, authenticated ZAP, no Docker socket for Trivy, testnet `canWithdraw`). Item 1 **DONE** (PR #242, `b5aab39`, merged by the owner 14 Dec 2026); items 2 and 3 **IN REVIEW** with TD-52 (#363); item 4 waits for the first testnet key | low | S2-14a, S2-11 | NFR-03 |
| [TD-16](issues/phase-02/TD-16-base-image-digest-bump.md) ⚠ #188 | Bump base-image digests when rebuilt Debian images appear; Trivy must report 0 (A56). **DONE** (PR #181, `e07614d`) | high | TD-14 | NFR-03, A43 |
| [TD-22](issues/phase-02/TD-22-idempotent-issue-publishing.md) #201 | Idempotent issue publishing by spec ID. **DONE** (PR #202, `8b16a88`) | medium | None | A25 |
| [TD-23](issues/phase-02/TD-23-mobile-key-metrics-layout.md) #208 | Mobile key metrics in two columns. **IN REVIEW** (PR #228, grouped TD-23 to TD-26; waits for the owner's screenshot review) | medium | S2-10 | NFR-08 |
| [TD-24](issues/phase-02/TD-24-desktop-content-width.md) #209 | Better use of desktop width. **IN REVIEW** (PR #228, grouped TD-23 to TD-26; waits for the owner's screenshot review) | medium | S2-10 | NFR-08 |
| [TD-25](issues/phase-02/TD-25-live-market-data-label.md) #210 | Chart label "LIVE MARKET DATA"; tile badge on its own line (batch 10 review fix). **IN REVIEW** (PR #228, grouped TD-23 to TD-26; waits for the owner's screenshot review) | medium | S2-10 | A40 |
| [TD-26](issues/phase-02/TD-26-unavailable-data-regression-guard.md) #211 | Regression guard: no fabricated value when data is unavailable; HALTED always visible. **IN REVIEW** (PR #228, grouped TD-23 to TD-26; waits for the owner's screenshot review) | high | S2-10 | A40, NEW-7 |
| [TD-27](issues/phase-02/TD-27-bandit-full-coverage.md) ⚠ #222 | Bandit scans engine, risk and backtest too. **DONE** (PR #229, `5a302cc`) | high | None | NEW-5 |
| [TD-28](issues/phase-02/TD-28-deterministic-lockout-tests.md) #232 | Deterministic lockout tests: one clock for rows and requests. Per-test isolation **DONE** (PR #240, `badee17`); the cause of the one-off `assert 240 <= 60` stays **NOT VERIFIED** and #232 stays open (batch 11d analysis on #232; touch it only if a CI run fails the same way) | medium | S2-03, TD-03 | NFR-03 |
| [TD-31](issues/phase-02/TD-31-credential-lifecycle.md) #254 | ASVS V2 (S2-12 finding): credential lifecycle (password change, breached-password screening, notifications). **Part A IN REVIEW** (25 Dec 2026; scope approved, A66); Parts B and C need their own approvals (critical: auth) | medium | S2-03, S2-12 | NFR-03, ASVS 2.1.5-2.1.7, 2.2.3, 2.8.5 |
| [TD-32](issues/phase-02/TD-32-session-lifetime-and-list.md) #255 | ASVS V3 (S2-12 finding): session lifetime and session listing. **IN REVIEW** (25 Dec): 12 h maximum, 30 min idle (A67), list at `/sessions` (critical: auth) | medium | S2-03, S2-12 | NFR-03, ASVS 3.3.2, 3.3.4 |
| [TD-52](issues/phase-02/TD-52-scan-every-image.md) #363 | Scan the risk, marketfeed and practicefeed images as well (filed as TD-50; that ID belongs to #364). **IN REVIEW**, with TD-15 items 2 and 3 | medium | S2-11 | NFR-03, A43 |
| [TD-43](issues/phase-02/TD-43-price-socket-release.md) #347 | Free a closed page's live-price connection at once. **IN REVIEW** | low | S2-07 | FR-05 |
| [TD-57](issues/phase-02/TD-57-practice-starting-balance-screen.md) #386 | A screen to set the practice account's starting balance, once, with a security key. **IN REVIEW** (critical: capital) | high | #221, #322 | FR-03, NEW-6 |
| [TD-58](issues/phase-02/TD-58-quality-job-in-parallel.md) ⚠ #387 | Split the `quality` check so its tests run side by side. **IN REVIEW** | high | None | NFR-03 |
| [TD-59](issues/phase-02/TD-59-browser-check-in-parts.md) ⚠ #396 | Run the browser check (`e2e`) as parts side by side. **IN REVIEW** | high | TD-58 | NFR-03, A43 |
| [TD-61](issues/phase-02/TD-61-request-id-digits.md) #417 | A random request ID must not look like a card number to the ZAP check. **IN REVIEW** | medium | None | NFR-03, A43 |
| [S2-14](issues/phase-02/S2-14-user-exchange-key-storage.md) ⚠ #111 | Per-user exchange key storage with permission check. Split: **S2-14a DONE** (PR #180, `8e40faf`, testnet only); S2-14b (screen) **IN REVIEW** (25 Dec) | critical | S2-02, S2-05, S2-13, TD-02 | NEW-8, FR-03, FR-04, NFR-03 |
| [S2-12](issues/phase-02/S2-12-auth-threat-model-review.md) #46 | Auth and tenant-isolation threat-model update and phase security review. Part A (API and tenant isolation, ASVS L2 V2/V3/V4/V7) **DONE** (PR #256, `9f4c60e`; findings #254, #255). Part B (dashboard screens, headers and CSP, the package for O7) **IN REVIEW** (25 Dec 2026; finding #382); the package waits for the owner to name O7 | high | S2-01..S2-11, S2-13, S2-14 | NEW-5, NEW-8, A18 (preparation) |
| [S2-15](issues/phase-02/S2-15-afrikafx-branding.md) #276 | AfrikaFX brand identity and design system (epic; logo and palette updated for A74). **SPEC** (published 15 Dec 2026, #275) | medium | S2-15a to S2-15k | owner's brand direction; D1 to D3 (A74) |
| S2-16 (spec in PR #206) #277 | Authoritative trading environment and mode, verified server-side (spec in open PR #206). **SPEC** (published 15 Dec 2026, #275) | high | S2-08, S4-02, S4-07a (DONE) | S2-15 C5 |
| [S2-15h](issues/phase-02/S2-15h-brand-design-system-docs.md) #278 | AfrikaFX brand guidelines, design-system and asset-register documents. **IN REVIEW** (25 Dec 2026) | high | S2-15 (#206 merged, epic spec), owner decisions D1, D2 (15 Dec 2026, 15:07 UTC) and D3 (15:14 UTC) | Owner decisions D1 (logo Concept 2), D2 (15 Dec palette), D3 (logo and OFL font files may be committed to the public repository); the AfrikaFX design-system pro |
| [S2-15b](issues/phase-02/S2-15b-design-tokens-themes.md) #279 | Design tokens, dark and light themes, typography scale. **IN REVIEW** (25 Dec 2026) | high | S2-15h; PR #228 (TD-23 to TD-26, same Overview files) merged | the AfrikaFX design-system proposal pack of 15 Dec 2026 (project files, `proposals/2026-12-15-afrikafx-design-system/`, sections C, G.2 FE-1); D4 (dark default, |
| [S2-15b-2](issues/phase-02/S2-15b-2-brand-fonts.md) #280 | Inter and Space Grotesk fonts (OFL) served locally. **IN REVIEW** (25 Dec 2026) | medium | S2-15b; D3 (approved 15 Dec 2026, 15:14 UTC) | D3: only the original OFL font files, with `OFL.txt` and an asset-register entry; the AfrikaFX design-system proposal pack of 15 Dec 2026 (project files, `propo |
| [S2-15a](issues/phase-02/S2-15a-logo-assets.md) #281 | AfrikaFX logo, favicon and app-icon assets. **IN REVIEW** (25 Dec 2026) | medium | S2-15h; D3 (approved); the owner's sign-off on the final artwork after an optical-kerning pass | D1 (Concept 2), D3; the AfrikaFX design-system proposal pack of 15 Dec 2026 (project files, `proposals/2026-12-15-afrikafx-design-system/`, sections B, G.2, H.3 |
| [S2-15i](issues/phase-02/S2-15i-shared-components.md) #282 | Shared dashboard components with all data states. **IN REVIEW** (25 Dec 2026) | high | S2-15b | the AfrikaFX design-system proposal pack of 15 Dec 2026 (project files, `proposals/2026-12-15-afrikafx-design-system/`, sections D.4, E, F) |
| [S2-15j](issues/phase-02/S2-15j-app-shell-sidebar.md) #283 | App shell: sidebar, top bar and global halt banner. **IN REVIEW** (25 Dec 2026) | high | S2-15i | the AfrikaFX design-system proposal pack of 15 Dec 2026 (project files, `proposals/2026-12-15-afrikafx-design-system/`, sections D.1, D.3, G.2 FE-2); owner's 13 |
| [S2-15c](issues/phase-02/S2-15c-sign-in-naming.md) #284 | Sign-in, sign-out and product naming. **IN REVIEW** (25 Dec 2026) | medium | S2-15b (S2-15a for the stacked logo; text wordmark until then) | the AfrikaFX design-system proposal pack of 15 Dec 2026 (project files, `proposals/2026-12-15-afrikafx-design-system/`, sections B.1, G.2 FE-2) |
| [S2-15e](issues/phase-02/S2-15e-overview-theming.md) #285 | Overview KPI cards and chart theming. **IN REVIEW** (25 Dec 2026) | medium | S2-15j; PR #228 merged | the AfrikaFX design-system proposal pack of 15 Dec 2026 (project files, `proposals/2026-12-15-afrikafx-design-system/`, sections D.2, G.2 FE-2); D6 (omit KPIs t |
| [S2-15k](issues/phase-02/S2-15k-orders-research-screens.md) #286 | Orders and Research screens on the design system. **IN REVIEW** (25 Dec 2026) | medium | S2-15j; S4-16 Part B (#234) | the AfrikaFX design-system proposal pack of 15 Dec 2026 (project files, `proposals/2026-12-15-afrikafx-design-system/`, sections D.1, G.2 FE-3) |
| [S2-15d](issues/phase-02/S2-15d-environment-pill.md) #287 | Environment indicator pill in the top bar. **IN REVIEW** (25 Dec 2026) | high | S2-16a (`GET /api/v1/environment`), S2-15j | S2-15 C5 (owner, 10 Dec 2026): the backend is the authoritative source; the AfrikaFX design-system proposal pack of 15 Dec 2026 (project files, `proposals/2026- |
| [S2-15f](issues/phase-02/S2-15f-accessibility-visual-regression.md) #288 | Accessibility checks and visual-regression screenshots. **SPEC** (filed 15 Dec 2026, #275) | high | S2-11 (#45, PR #181: Playwright in CI), S2-15e, S2-15k | the AfrikaFX design-system proposal pack of 15 Dec 2026 (project files, `proposals/2026-12-15-afrikafx-design-system/`, sections F, H); D7 (axe yes) |
| [S2-17](issues/phase-02/S2-17-system-health-bot-state.md) #290 | System health and bot-state reads, and the System Health page. Part A (the reads and the Overview strip) **DONE** (PR #345, `f2821a7`); Part B (the page) **IN REVIEW** (25 Dec 2026) | high | S2-15j for the page; S4-09 (#67) for the engine heartbeat it reads, where merged | Pack D.1 (System Health, bot state UNVERIFIED in the top bar); A40 |
| [S2-18](issues/phase-02/S2-18-markets-page.md) #291 | Markets page (BTC, ETH and BNB prices and charts). **IN REVIEW** (25 Dec 2026) | medium | S2-15j | Pack D.1 (Markets, no backend change); A30 pairs; A40 |
| [S2-19](issues/phase-02/S2-19-performance-page.md) #292 | Performance page from served metrics. **IN REVIEW** (25 Dec 2026) | medium | S2-15j; S2-15i | Pack D.1 (Performance, metrics only); A40; FR-30 later through S7-05 |
| [S2-20](issues/phase-02/S2-20-strategies-page.md) #293 | Strategies page: configuration versions and state (read-only). **IN REVIEW** (25 Dec 2026) | medium | S2-15j; S3-09 (strategy configs, DONE on main); S4-06 (#64) for "not trading because" | Pack D.1 (Strategies); A40 (Research, Backtesting, Simulation, Dry-run, Testnet labels kept apart) |
| [S2-21](issues/phase-02/S2-21-activity-log-read.md) #294 | Activity log: audit read API and Activity Logs page. **IN REVIEW** (25 Dec): API and page | high | S2-06 (audit hash chain, DONE); S2-15j for the page | Pack D.1 (Activity Logs: audit chain is written but not readable); A27 (per-account isolation); FR-31 |
| [S2-22](issues/phase-02/S2-22-phase-2-completion-report.md) #295 | Phase 2 completion report. **SPEC** (filed 15 Dec 2026, #275) | high | Every Phase 2 ticket closed or explicitly deferred by the owner | CLAUDE.md (phase completion report in `docs/reports/`); Operating Constitution (a phase is not done because its issues are closed) |
| [S2-23](issues/phase-02/S2-23-settings-page.md) #380 | Settings page: change password and links to the security pages. **IN REVIEW** with TD-31 Part A (owner's request, 25 Dec 2026) | medium | TD-31 Part A, S2-05b, TD-32 | FR-01, ADR-012 |
| [TD-54](issues/phase-02/TD-54-password-reset-link.md) #381 | Forgotten password: a one-time link from the platform owner, plus the person's authenticator code (owner's choice, 25 Dec 2026). **IN REVIEW** (critical: auth, migration 0032) | medium | TD-31 Part A, S2-13b | FR-01, A50, ASVS 2.5.x |
| [TD-55](issues/phase-02/TD-55-response-headers-password-fields.md) #382 | Response headers on API answers and static files, and help in password fields (S2-12 Part B finding). **SPEC** (critical: security headers) | medium | S2-12 Part B | NFR-03, ASVS 2.1.8, 2.1.12, 8.2.1, 14.4.4, 14.4.5, 14.5.1 |

### Phase 3: Trading research and backtesting Exit: G1, G2.

| Ticket | Title | Priority | Depends on | Requirements |
|---|---|---|---|---|
| [S3-01](issues/phase-03/S3-01-strategy-base.md) #47 **DONE** (PR #121, `d41dd48`) | Strategy base class: signals only, ADR-009 guards | critical | A29, A31, A32 (recorded 5 Dec 2026) | FR-10, ADR-001, ADR-003, ADR-009 |
| [S3-02](issues/phase-03/S3-02-fill-rules.md) #48 | Realism layer: pessimistic fill rules. **DONE** (PR #154, `5836ef0`) | critical | S3-01 | FR-16, NEW-2, ADR-005 |
| [S3-03](issues/phase-03/S3-03-cost-model.md) #49 | Realism layer: fee, spread and slippage cost model. **DONE** (PR #159, `f9e9dad`) | critical | S3-02; order-book data from S1-09 | FR-16, NEW-2, ADR-005 |
| [S3-04](issues/phase-03/S3-04-backtest-runner.md) #50 | Backtest runner, baselines and doubled-cost reports. **DONE** (PR #195, `defdfbc`) | high | S3-02, S3-03, S3-10 | FR-16, A5 (blueprint metrics) |
| [S3-05](issues/phase-03/S3-05-walk-forward.md) #51 | Walk-forward, deflated Sharpe and Monte Carlo. **DONE** (PR #207, `dd3e5dc`; the DSR is reported with no threshold, owner 10 Dec) | high | S3-04 | FR-17, G2 |
| [S3-06](issues/phase-03/S3-06-trend-strategy.md) #52 | Candidate: EMA/RSI trend. **DONE** (PR #213, `41c58aa`); the issue stays open for the G1/G2 evidence (real data and the calibration file) | high | S3-01, S3-05 | FR-10 |
| [S3-07](issues/phase-03/S3-07-capped-dca-decision.md) #53 | Capped DCA under ADR-009. **DROPPED** (A64, 24 Dec 2026; ADR-015) | medium | None | FR-10 (capped DCA) |
| [S3-08](issues/phase-03/S3-08-range-mean-reversion.md) #54 | Candidate: range mean-reversion. **DONE** (PR #227, `61ca09e`); the issue stays open for the G1/G2 evidence | high | S3-01, S3-05 | FR-10 (Grid replacement), ADR-006, P13 |
| [S3-09](issues/phase-03/S3-09-config-approval.md) ⚠ #55 | Owner-approved strategy configuration with 24-hour delay. S3-09a **DONE** (PR #197, `ac77dd7`); S3-09b (the form) **IN REVIEW** (25 Dec) | critical | S2-05 (Owner step-up), S2-06 (audit) | FR-11, FR-32 (Must, A15) |
| [S3-10](issues/phase-03/S3-10-private-results-storage.md) #56 | Private storage for results and parameters. **DONE** (PR #189, `5e38cdb`; the bucket is not created: `terraform apply` needs the owner's spend approval) | high | Owner decision on the storage location | CLAUDE.md public-repository rule |
| [S3-11](issues/phase-03/S3-11-backtest-ui-gate-report.md) #57 | Backtest pages and G1/G2 gate report. Part A (report read API, PostgreSQL metadata only; G1 in the runner) **DONE** (PR #252, `2cacb50`). Part B (pages) **DONE** (PR #253, `07ad29a`) except its Playwright case, deferred to #181. B1 (G1 verdict marked provisional while #223 is open) **DONE** (PR #259, `848d9a4`); C2 (the marker on the pages) **DONE** (PR #260, `aad5027`). The Phase 3 gate report needs real G1/G2 runs; #57 stays open | medium | S3-04, S3-05, S3-10, S3-12 | FR-16 (reports in the UI), FR-17 |
| [S3-12](issues/phase-03/S3-12-g1-evaluator.md) #223 | G1 evaluator: a recorded G1 verdict from a backtest run. **DONE** (PR #226, `bb18a53`); #223 stays open for the owner's sideways-period definition (OWNER DECISION REQUIRED). Part C (sideways-rule sensitivity) **DONE** (PR #273, `359333a`); the comparative analysis **READY** (batch 14 step R); the rule is deferred (owner, 15 Dec 2026) | high | S3-04, S3-05 | FR-16, FR-17, G1 |
| [TD-29](issues/phase-03/TD-29-daily-archive-candles.md) #233 | Candle downloader: daily archives for the current month, so the store reaches the last complete UTC day. **DONE** (PR #239, `3d9b4ef`) | medium | S1-08 | FR-16, NFR-06 |
| [TD-01](issues/phase-03/TD-01-downloader-cli-tests.md) #58 | Unit tests for the candle downloader CLI and store. **DONE** (PR #149, `882feb8`) | medium | Owner approval of Phase 3 | FR-06, NFR-10 |
| [TD-04](issues/phase-03/TD-04-strategy-exit-overrides.md) ⚠ #134 | Guard the exit path: forbid `confirm_trade_exit`, `custom_exit_price` and `order_types` overrides. **DONE** (PR #156, `6cf8279`) | high | #122; before S3-06 and S3-08 | ADR-009 |
| [TD-05](issues/phase-03/TD-05-strategy-base-ci-coverage.md) ⚠ #135 | Measure and gate `engine/strategy/base.py` coverage in CI. **DONE** (PR #150, `6785d4b`) | medium | #122 | TESTING_STRATEGY |
| [S3-13](issues/phase-03/S3-13-phase-3-completion-g1-g2.md) #296 | Phase 3 completion report with the G1 and G2 assessment. **SPEC** (filed 15 Dec 2026, #275) | high | S3-11 (#57), S3-12 (#223), S3-06 (#52), S3-08 (#54); G1/G2 runs on the owner's machine (results stay outside the repository, A32) | Gates G1 and G2 (ACCEPTANCE_CRITERIA.md section 3); A32 |

### Phase 4: Risk and execution Exit: kill-switch drill.

| Ticket | Title | Priority | Depends on | Requirements |
|---|---|---|---|---|
| [S4-01](issues/phase-04/S4-01-source-of-truth-adr.md) #59 | ADR-011: exchange as source of truth; reconciliation model. **DONE** (PR #151, `399e6ef`); ADR-011 and A41 stay **Provisional** until the owner approves them | critical | Owner approval of Phase 4 | FR-19, FR-09, NFR-06; Phase 0 report section C1 |
| [S4-02](issues/phase-04/S4-02-risk-service-skeleton.md) ⚠ #60 | Risk service skeleton and approval contract (fail closed). **DONE** (PR #190, `86096c5`) | critical | S4-01; S2-01 patterns | ADR-003 (P5), FR-21, NFR-02, NFR-06 |
| [TD-17](issues/phase-04/TD-17-risk-service-caller-authentication.md) ⚠ #191 | Authenticate callers of the risk service (HMAC request signature, replay window, request_id reuse) before it can approve anything. **DONE** (PR #194, `e20f186`) | high | S4-02 | ADR-003, NFR-03 |
| [TD-18](issues/phase-04/TD-18-risk-body-size-before-read.md) ⚠ | Refuse an oversized request body before reading it (F1). Issue #214. **DONE** (PR #225, `8a66874`; wording accepted, A65) | medium | S4-02, TD-17 | ADR-003, NFR-03 |
| [TD-19](issues/phase-04/TD-19-request-id-reuse-approval-id.md) ⚠ | A `request_id_reuse` refusal carries no approval id (F2). Issue #215. **DONE** (PR #225, `8a66874`) | high | TD-17 | ADR-003 |
| [TD-20](issues/phase-04/TD-20-risk-service-key-rotation.md) ⚠ | Rotation procedure for `RISK_SERVICE_KEY` (F3). Issue #216. **DONE** (PR #225, `8a66874`) | high | TD-17 | NFR-03 |
| [TD-21](issues/phase-04/TD-21-s4-09-halt-recheck-before-send.md) ⚠ | S4-09 re-checks the halt immediately before sending any entry (N2). Issue #217. **Folded into S4-09** (batch 11e); closes with S4-09's PR only when every criterion has evidence (the owner-run testnet case stays listed, not run) | critical | S4-07a, S4-09 | ADR-007, FR-29, NEW-7 |
| [TD-33](issues/phase-04/TD-33-per-account-risk-service-keys.md) ⚠ #261 | Per-account risk-service caller keys: key-id header, the service maps key id to account id and refuses a mismatching `account_id`, TD-20 rotation per key. **DONE** (PR #315, `2633add`, migration 0022); follow-ups in TD-38 (#318) | critical | TD-17, TD-20, S4-09 | NFR-03, ADR-012 |
| [TD-34](issues/phase-04/TD-34-risk-json-recursion-error.md) #262 | A parser recursion error (deep nesting, Windows CPython) is `malformed_body`, not 503 `internal_error`. **DONE** (PR #263, `08bf31a`) | medium | TD-18, TD-30 | ADR-003 |
| [TD-35](issues/phase-04/TD-35-orders-read-column-grant.md) #266 | Orders read API: column-level `SELECT` for `api_app` (withheld ids unreadable by the database, not only by the queries) and a bigint range check on the fills cursor (422, not 503). L2 (cursor range check) **DONE** in S4-16 Part B (PR #271, `8d8043a`); L1 (column grant) **DONE** (PR #310, `d9b9709`, migration 0020) | medium | S4-16 Part A | A27, ADR-012 |
| [TD-36](issues/phase-04/TD-36-halt-check-request-nonce.md) #267 | Halt check: per-request `request_id` nonce, echoed in the signed answer, so a "not halted" answer cannot be replayed within the same second. **DONE** (PR #314, `619fba9`) | critical | S4-09, TD-17, TD-21 | ADR-003, A1.3 |
| [TD-37](issues/phase-04/TD-37-confirm-rate-vs-approved-price.md) #268 | Refuse an entry whose confirm rate is above the entry price the approval was sized for (loss to stop could exceed 0.5%). **FILED**, held until A61 is in effect (its recording PR merged); #268's rule; before the first approved dry-run entry (S4-04 Part B) | critical | S4-09, S4-04 | risk limits, ADR-003 |
| [TD-38](issues/phase-04/TD-38-caller-keys-compose-and-status.md) ⚠ #318 | Risk-service caller keys: compose wiring, account status in single-key mode, refusal counters (K-3 to K-5 of the #315 review). **SPEC** (filed 24 Dec 2026); K-4 before the first approved entry, K-3 before a second account trades | high | TD-33 (DONE) | NFR-03, ADR-012 |
| [TD-39](issues/phase-04/TD-39-halt-cancel-unreadable-answers.md) ⚠ #319 | Cancel on halt: unreadable numbers, a filled order with no trades, orders never sent (H-3 to H-5 of the #316 review). **SPEC** (filed 24 Dec 2026); before the halt watcher is wired (S4-12 Part B) | high | S4-07b (DONE) | FR-29, NEW-7 |
| [TD-30](issues/phase-04/TD-30-approval-contract-notations.md) ⚠ | Approval contract accepts only its documented input notations (finding from S4-14 Part A). Issue #245. **DONE** (PR #246, `cfd4221`) | critical | S4-02 | NEW-6, ADR-003 |
| [S4-03](issues/phase-04/S4-03-equity-capital-state.md) ⚠ #61 | Equity, start-of-day snapshot and capital floor. **DONE** (PR #200, `14058f8`) | critical | S4-02; owner decision O12 (daily reset time; default 00:00 UTC, Provisional) and O10 (floor ratchet; default off) | FR-22, FR-23, A4, A5 |
| [S4-04](issues/phase-04/S4-04-pre-trade-checks.md) ⚠ #62 | Pre-trade checks: sizing, exposure caps, stop validation. Part A (checks without cap values; refuses every entry with `exposure_caps_not_configured`) **DONE** (PR #237, `1eddd46`); Part B **DONE** (PR #338, `96b2566`; ADR-016; 30% per pair and 60% in total, simulated and testnet accounts only, A68 and A72) | critical | S4-03, S4-05; Part B: A68 | FR-21 (0.5%, A3), FR-24, NEW-6 |
| [S4-05](issues/phase-04/S4-05-daily-loss-l1.md) ⚠ #63 | Daily loss limit and L1 pause. **DONE** (PR #203, `c9a1e39`) | critical | S4-03; O12 (A44). S4-04 is no longer a prerequisite | FR-22 (2%, A5), ADR-007 L1 |
| [S4-06](issues/phase-04/S4-06-permission-gate.md) ⚠ #64 | Trade-permission gate and "not trading because". Part A **DONE** (PR #311, `0945660`, migration 0021; no threshold set, so every entry is refused). Part B: the threshold values wait for the owner, after calibration and backtests | critical | S4-04, S3-03 (cost model), S3-09 (approved configs) | NEW-4, FR-25, ADR-008, P11 |
| [S4-07](issues/phase-04/S4-07-persistent-halt-l2.md) ⚠ #65 | Persistent halt, L2, Owner-only clear. Split: **S4-07a DONE** (PR #193, `732f5f0`); **S4-07b DONE in code** (PR #316, `5f3eab6`); #235 stays open for the owner-run testnet case and the halt watcher (S4-12 Part B); follow-ups in TD-39 (#319) | critical | S4-02, S2-05, S2-06 | NEW-7, FR-29 (persistence), ADR-007 L2 |
| [S4-08](issues/phase-04/S4-08-l3-exit-ladder.md) ⚠ #66 | L3 kill switch: hold behind exchange stops and alert (ADR-007 amended; O4 = B, A53). **REFINED** (8 Dec) | critical | S4-07, S4-10, S4-11; A53 (O4 = B); **explicit owner authorisation for the order-generating testnet runs (A21)** | FR-23 (A4), ADR-007, P9 |
| [S4-09](issues/phase-04/S4-09-freqtrade-risk-client.md) ⚠ #67 | Freqtrade risk client: fail-closed approval, stake from approval, halt re-check before send. **DONE** (PR #264, `94d8baf`; folds TD-21 #217, which stays open for its owner-run testnet case). Its approved-entry dry-run acceptance waits for S4-04 Part B values; the halt-check endpoint (A1.3), option A: approved by the owner, 14 Dec 2026 13:11 UTC (B and C rejected). Review findings N1 (TD-36 #267, batch 14 step 8b), N2 (one documentation line in TD-33 #261, step 8) and N3 (TD-37 #268, step 9, held until A61 is in effect) | critical | S3-01, S4-04 | ADR-003, ADR-009, NFR-02 |
| [S4-10](issues/phase-04/S4-10-order-lifecycle.md) ⚠ #68 | Order lifecycle, deterministic IDs, retries, partial fills. **DONE** (PR #219, `1303026`, migration 0017); #68 stays open: the testnet runs wait for the owner's authorisation of specific runs | critical | S4-01, S4-02; owner's testnet trade key (read plus spot trade), held outside Git and CI; **explicit owner authorisation for the order-generating testnet runs (A21)** | FR-19, NEW-6, NFR-05 |
| [S4-11](issues/phase-04/S4-11-exchange-stops.md) ⚠ #69 | Exchange-side stop on every entry. **REFINED** (8 Dec, fourth batch) | critical | S1-11 M19 probe completed by the owner (ADR-010 evidenced); S4-10; **explicit owner authorisation for the order-generating testnet runs (A21)** | FR-20, ADR-010 |
| [S4-12](issues/phase-04/S4-12-reconciler.md) ⚠ #70 | Reconciler and order trace. Part A (reconciler, run records, trace view) **DONE** (PR #309, `fcce185`, migration 0019) and Part B (stop presence, induced-difference testnet run, BLOCKED); room for batch 12's Part C (positions) | critical | S4-01 (ADR-011), S4-10; Part B: S4-11 | FR-19 (reconcile), FR-09, NFR-06, CLAUDE.md reconciliation rule |
| [S4-16](issues/phase-04/S4-16-orders-fills-view.md) #234 | Orders and fills view: Part A read API (paged, testnet or simulated labels, no identifying fields), Part B the screen (gap D-1). Part A **DONE** (PR #265, `d51f879`, migration 0018; findings L1 and L2 in TD-35 #266). Part B (the screen, with L2) **DONE** (PR #271, `8d8043a`); the "Show older" guard **DONE** (PR #274, `b0ef7e9`) | high | S4-10 | FR-19, A40, A27 |
| [S4-13](issues/phase-04/S4-13-capital-ledger-split.md) ⚠ #71 | Capital ledger and profit-split instruction. Part A **DONE** (PR #317, `c2bd319`, migration 0023). Part B (the ratio, O1) waits for the owner | high | S4-12; O1 (split ratio, no default) | FR-26, FR-27, ADR-002, P4 |
| [S4-14](issues/phase-04/S4-14-adversarial-suite.md) #72 | Adversarial test suite. Part A (adversarial tests for the merged risk service) **DONE** (PR #244, `7633d66`). Part B (S4-09 client and S4-10 lifecycle, tests only) **DONE** (PR #272, `6e295ac`; follow-ups **DONE** in PR #312, `6c544cf`). Part C (adversarial tests for the work merged since) not started | critical | S4-02..S4-13 | NEW-5 (adversarial layer), blueprint A4 |
| [S4-15](issues/phase-04/S4-15-kill-switch-drill.md) ⚠ #73 | Kill-switch drill on testnet. **REFINED** (8 Dec; criteria updated for A53) | critical | S4-07, S4-08, S4-12; the owner's machine and testnet key; **explicit owner authorisation for the order-generating testnet runs (A21)** | ADR-007 drill criteria, A7 (watchdog and kill-switch testing) |
| [S4-17](issues/phase-04/S4-17-risk-status-read.md) #297 | Risk status and stop-verification reads, and the Risk Management page. **SPEC** (filed 15 Dec 2026, #275) | high | S4-03 and S4-05 (equity, floor, daily loss; DONE), S4-04 (#62) for exposure, S4-11 (#69) and S4-12 (#70) for stop status; S2-15j for the page | Pack D.1 (Risk Management); approved limits 0.5% / 2% / 10% shown as platform maximums; A40 |
| [S4-18](issues/phase-04/S4-18-positions-page.md) #298 | Positions page from the reconciled positions read. **SPEC** (filed 15 Dec 2026, #275) | medium | S4-12 Part C (#70, positions read model); S4-17 for stop status; S2-15j | Pack D.1 (Positions); ADR-011 (exchange is the source of truth); A40 |
| [S4-19](issues/phase-04/S4-19-phase-4-completion-report.md) #299 | Phase 4 completion report with the kill-switch drill assessment. **SPEC** (filed 15 Dec 2026, #275) | high | S4-01 to S4-16 closed or deferred by the owner; S4-15 (#73) drill run by the owner | Phase 4 exit gate (kill-switch drill); risk engine coverage >= 80%, financial >= 95% |
| [TD-53](issues/phase-04/TD-53-freqtrade-image-findings.md) #378 | Judge and reduce the 13 fixable CRITICAL or HIGH findings in the Freqtrade image (from the review of PR #369). **SPEC** | medium | TD-52 (#363) | NFR-03, A43 |

### Phase 5: Machine learning (conditional)

| Ticket | Title | Priority | Depends on | Requirements |
|---|---|---|---|---|
| [S5-01](issues/phase-05/S5-01-ml-stack-evaluation.md) #74 | ML stack evaluation (FreqAI versus standalone LightGBM) and dependency approval | high | Owner approval of Phase 5; at least one strategy with a G2 pass | FR-13, owner directive (validate technology before locking it in) |
| [S5-02](issues/phase-05/S5-02-features-no-leakage.md) #75 | Point-in-time feature pipeline with leakage tests | critical | S5-01 | FR-13, owner directive (data leakage prevention) |
| [S5-03](issues/phase-05/S5-03-triple-barrier-labels.md) #76 | Triple-barrier labelling | high | S5-02 | FR-13 (SDLC document 5.4) |
| [S5-04](issues/phase-05/S5-04-walk-forward-evaluation.md) #77 | Walk-forward training and filtered-versus-unfiltered evaluation | critical | S5-02, S5-03, S3-05 | FR-13 (ship only if it beats the unfiltered strategy out of sample), FR-14 |
| [S5-05](issues/phase-05/S5-05-model-registry.md) #78 | Model registry, artefact verification, rollback | high | S5-04 (only if ML ships), S3-10 | FR-15 |
| [S5-06](issues/phase-05/S5-06-promotion-policy.md) #79 | Promotion policy and guarded retraining | high | S5-05 | FR-14 |
| [S5-07](issues/phase-05/S5-07-filter-integration.md) ⚠ #80 | Signal filter integration (veto only) | critical | S5-05, S4-09; ML ship decision | FR-13; CLAUDE.md "ML never bypasses risk approval" |
| [S5-08](issues/phase-05/S5-08-drift-monitoring.md) #81 | Drift monitoring feeding the permission gate | high | S5-07, S4-06 | ADR-008 ("no ML drift"), owner directive (model drift monitoring) |
| [S5-09](issues/phase-05/S5-09-regime-detector.md) #82 | Regime detector (FR-12). Part A (research classifier in `backtest/src`, S3-12's sideways constant) **DONE** (PR #238, `4886837`); Part B (gate, storage, API) after S4-06 | high | S4-06, S3-04; Part A: S3-12 | FR-12 (Provisional: raised to Must), ADR-008 |
| [S5-10](issues/phase-05/S5-10-phase-5-completion-ship-or-drop.md) #300 | Phase 5 completion report: ship-or-drop decision for the ML filter. **SPEC** (filed 15 Dec 2026, #275) | high | S5-04 (#77) evaluation; S5-06 (#79) | Phase 5 exit: the filter ships only if it beats the unfiltered strategy out of sample, otherwise it is dropped |

### Phase 6: Paper trading and operational monitoring

| Ticket | Title | Priority | Depends on | Requirements |
|---|---|---|---|---|
| [S6-01](issues/phase-06/S6-01-cloud-spend-approval.md) #83 | Owner approval: AWS accounts, budget, state backend, `terraform apply` | critical | Owner approval of Phase 6 | P12 (budget), NFR-09, CLAUDE.md (no cloud cost without written approval) |
| [S6-02](issues/phase-06/S6-02-platform-deployment.md) ⚠ #84 | Platform deployment in dry-run via OIDC and SSM | critical | S6-01 approval recorded | NFR-01, NFR-03, NFR-04, NFR-10, P16 |
| [S6-03](issues/phase-06/S6-03-backups-restore.md) #85 | Encrypted backups and restore drill | high | S6-02 | NFR-07 (daily encrypted backups, 90 days; Provisional quarterly restore test) |
| [S6-04](issues/phase-06/S6-04-monitoring-alerts.md) #86 | Monitoring, heartbeats, Telegram and email alerts | critical | S6-02; owner provides alert recipients (M16) and creates the Telegram bot token, stored in Secrets Manager | FR-28, NFR-01, ADR-007 escalation |
| [S6-05](issues/phase-06/S6-05-emergency-stop.md) ⚠ #87 | Emergency stop (web and Telegram), persistent | critical | S4-07, S6-04 | FR-29, NEW-7 |
| [S6-06](issues/phase-06/S6-06-watchdog-service.md) ⚠ #88 | Watchdog service in the separate account | critical | S6-01 (watchdog account), S6-02; owner creates a **read-only** testnet key for the watchdog | NEW-1, ADR-004, P6 |
| [S6-07](issues/phase-06/S6-07-watchdog-halt-escalation.md) ⚠ #89 | Watchdog halt path and escalation | critical | S6-06, S4-07 | NEW-1, ADR-004 |
| [S6-08](issues/phase-06/S6-08-watchdog-drills.md) #90 | Watchdog drills | critical | S6-06, S6-07, S6-04 | A7 (watchdog testing before real capital), ADR-004 |
| [S6-09](issues/phase-06/S6-09-paper-trading-run.md) #91 | Paper trading run and calibration capture. Part A (weekly paper-report builder in `backtest/`, synthetic fixtures) **DONE** (PR #251, `bbdfeac`); Part B (`engine/paper`, shared fill model, the real run) after S6-02..S6-08 (not in batch 11e) | high | S6-02..S6-08; at least one G2-passing strategy with an approved configuration | FR-18, NEW-2 |
| [S6-10](issues/phase-06/S6-10-operational-runbooks.md) #92 | Operational runbooks. Part A (local demo runbook, investor wording) **DONE** (PR #241, `26a6b55`); the deployed-system runbooks stay SPEC | high | S6-02..S6-08; Part A: none | SDLC document section 9.3; Phase 0 report section B (runbooks missing) |
| [S6-11](issues/phase-06/S6-11-observability-logs-dashboard.md) #301 | Centralised logs, metrics, retention and an operations dashboard. **SPEC** (filed 15 Dec 2026, #275) | high | S6-01 (spend approval, owner), S6-02 (#84) | NFR-01 (availability), NFR-07; constitution (security, least privilege); public-repository rules |
| [S6-12](issues/phase-06/S6-12-notifications-page.md) #302 | Alert history read API and the Notifications page. **SPEC** (filed 15 Dec 2026, #275) | medium | S6-04 (#86, the `alerts` table and delivery); S2-15j | Pack D.1 (Notifications); ADR-007 escalation and acknowledgement |
| [S6-13](issues/phase-06/S6-13-phase-6-completion-report.md) #303 | Phase 6 completion report with the watchdog and restore drill assessment. **SPEC** (filed 15 Dec 2026, #275) | high | S6-01 to S6-12; S6-03 restore drill; S6-08 watchdog drills | Phase 6 exit gate (watchdog and restore drills) |

### Phase 7: System validation Exit: G3 readiness report (owner signs G3).

| Ticket | Title | Priority | Depends on | Requirements |
|---|---|---|---|---|
| [S7-01](issues/phase-07/S7-01-calibration-report.md) #93 | Paper-versus-backtest calibration report. Part A (comparison tool, `paper_compare.py`, tolerances required) **DONE** (PR #250, `b76ecce`); Part B (the real comparison, re-fit, report) after S6-09 and O11 (not in batch 11e) | critical | S6-09 running for at least 4 weeks; O11 tolerances decided | NEW-2, G3, O11 |
| [S7-02](issues/phase-07/S7-02-chaos-suite.md) #94 | Long-running reliability and chaos suite. Part A (local, no cloud) **approved** (A69, 24 Dec 2026), to be refined before READY | critical | Phase 6 complete; Part A: none | NFR-01, NFR-05; owner directive (failure simulation, recovery and restart testing) |
| [S7-03](issues/phase-07/S7-03-security-hardening.md) #95 | Security hardening and threat-model validation | critical | Phase 6 complete | NEW-5, NFR-03, NFR-04, A18 |
| [S7-04](issues/phase-07/S7-04-audit-integrity.md) #96 | Audit-log integrity verification and tamper tests. Part A (local anchors, `verify --anchors`, the tamper drill) **DONE** (PR #249, `86bb42f`); Part B (nightly job, Object Lock bucket, alert) after S6-03 and the owner's A42 approval (not in batch 11e) | high | S2-06, S6-03 | FR-31, owner directive (audit-log integrity) |
| [S7-05](issues/phase-07/S7-05-monthly-report.md) #97 | Monthly PDF/CSV report (FR-30) | medium | S4-13, S6-09 | FR-30 |
| [S7-06](issues/phase-07/S7-06-external-code-review.md) #98 | External independent code review (O7) | critical | O7: owner names and engages an external reviewer | A7, A18, blueprint A4 (human review from outside) |
| [S7-07](issues/phase-07/S7-07-penetration-test.md) #99 | External penetration test (O8) | critical | O8: owner names the provider and budget | A7, blueprint A4 / D8 |
| [S7-08](issues/phase-07/S7-08-g3-readiness-report.md) #100 | Gate G3 readiness report | critical | S7-01..S7-07 | G3, A7, A18 |

### Phase 8: Small-live readiness (separate owner decision) Exit: G4 if kept (O17).

| Ticket | Title | Priority | Depends on | Requirements |
|---|---|---|---|---|
| [S8-01](issues/phase-08/S8-01-legal-tax-prerequisites.md) #101 | Legal opinion and tax treatment (owner) | critical | G3 signed by the owner; owner approval of Phase 8 | A7, O5, O9, O16 |
| [S8-02](issues/phase-08/S8-02-live-key-ceremony.md) ⚠ #102 | Production key ceremony runbook (owner executes) | critical | S8-01; owner approval of Phase 8 | FR-03, FR-04, ADR-002, A8 |
| [S8-03](issues/phase-08/S8-03-live-approval-mechanism.md) ⚠ #103 | Live-start approval record and guard (owner merges) | critical | G3 signed; owner approval of Phase 8; an ADR approved by the owner; O3 (capital) | FR-32, A15 |
| [S8-04](issues/phase-08/S8-04-small-live-review.md) #104 | Small-live daily review procedure and G4 report | high | S8-03 merged by the owner; the owner has chosen to start small live | G4 |
| [S8-05](issues/phase-08/S8-05-multi-user-data-protection.md) #304 | Multi-user data protection, user terms and risk disclosure (O22). **BLOCKED** (filed 15 Dec 2026, #275) | critical | O22 (owner: legal opinion and Kenya data-protection position before any other user trades real money); TD-07 (erasure design, DONE); S8-01 (#101) | A27 / ADR-012 (multi-user, non-custodial, invite-only); O22; TD-07 |
| [S8-06](issues/phase-08/S8-06-go-live-cutover-runbook.md) #305 | Go-live cutover, first-day checks and rollback to dry-run (runbook and testnet rehearsal). **BLOCKED** (filed 15 Dec 2026, #275) | critical | G3 signed (S7-08); S8-02 (#102); S8-03 (#103); S6-10 (#92) | A7, G3; CLAUDE.md: never enable live mode without the owner's explicit written approval |
| [S2-15g](issues/phase-02/S2-15g-authenticator-labels.md) #289 | Authenticator labels: TOTP issuer and passkey display name. **BLOCKED, deferred to Phase 8** (owner, 24 Dec 2026; filed 15 Dec 2026, #275) | low | Owner decision C12 (not made) | the AfrikaFX design-system proposal pack of 15 Dec 2026 (project files, `proposals/2026-12-15-afrikafx-design-system/`, sections G.2 optional) |

### Phase 9: Controlled operation (separate owner decision)

| Ticket | Title | Priority | Depends on | Requirements |
|---|---|---|---|---|
| [S9-01](issues/phase-09/S9-01-capital-change-procedure.md) ⚠ #105 | Capital-change procedure (owner-only, never automatic) | high | G4 signed | CLAUDE.md "never increase trading capital automatically" |
| [S9-02](issues/phase-09/S9-02-scheduled-retraining.md) #106 | Scheduled retraining under the promotion policy | medium | ML shipped (S5-04 decision); S5-06; G4 | FR-14 |
| [S9-03](issues/phase-09/S9-03-maintenance-handover.md) #107 | Maintenance plan and handover | high | O13 (who maintains, patch cadence, exchange maintenance windows) | SDLC document section 9, O13 |

## Dependency order (critical path)

```mermaid
flowchart LR
  CO[Sprint 1 closeout CO-1..CO-9] --> P2[Phase 2 approval]
  P2 --> S201[S2-01 API] --> S202[S2-02 auth schema] --> S203[S2-03 login] --> S204[S2-04 RBAC] --> S205[S2-05 step-up]
  S201 --> S206[S2-06 audit chain]
  S201 --> S207[S2-07 price relay] --> S208[S2-08 read endpoints] --> S209[S2-09 web] --> S210[S2-10 screens] --> S211[S2-11 CI web/E2E] --> S213[S2-13 invitations] --> TD02[TD-02 redaction] --> S214[S2-14 user keys] --> S212[S2-12 security review]
  S212 --> P3[Phase 3: A29, A37; O2]
  P3 --> TD01[TD-01] --> S301[S3-01 strategy base] --> S302[S3-02 fills] --> S303[S3-03 costs] --> S304[S3-04 runner] --> S305[S3-05 walk-forward] --> G12{G1, G2}
  G12 --> P4[Phase 4: A37; ADRs, O1, O4, O10, O12]
  P4 --> S401[S4-01 ADR-011] --> S402[S4-02 risk service] --> S403[S4-03 equity, floor] --> S404[S4-04 pre-trade] --> S405[S4-05 daily loss] --> S409[S4-09 fail-closed client]
  S409 --> S410[S4-10 order lifecycle] --> S411[S4-11 stops] --> S412[S4-12 reconciler] --> S415[S4-15 kill-switch drill]
  S415 --> P6[Phase 6: A37; P12 spend] --> S606[S6-06..08 watchdog] --> S609[S6-09 paper run]
  S609 --> S7[Phase 7: 4+ weeks paper, review, pen test] --> G3{G3: owner signs}
  G3 --> P8[Phase 8: separate decision]
```

Phase 5 (ML) runs after Phase 3 and before Phase 6, and can be dropped without blocking Phase 6.

