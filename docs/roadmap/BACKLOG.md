# Backlog and ticket states

The single list of every ticket and its state ([EXECUTION_PROTOCOL.md](../EXECUTION_PROTOCOL.md), section 2). **Each track has one `READY` ticket, or a `READY` batch worked in dependency order** (A29, 5 Dec 2026: a Phase 2 track and a Phase 3 research track; batches since A38, 7 Dec 2026). Claude Code works only on READY tickets.

Last updated: 9 Dec 2026, evening (TD-18 to TD-21 filed from the review of PRs #193 and #194, specs only). Before that, 9 Dec 2026 (TD-12, TD-13, TD-11, S2-14a merged; TD-14 partly; TD-16 filed). Before that, 8 Dec 2026, night (review of PRs #178 to #181; TD-13, TD-14, TD-15 filed). Before that, 8 Dec 2026, evening (O4 resolved as option B, A53: S4-08 and S4-15 refined; fifth batch refined: TD-11, TD-12 (new, #176), TD-02, S2-14a, S2-13b; S2-14 split). Before that, 8 Dec 2026, 03:40 UTC (owner decisions A42 to A47: S3 storage, S2-11 tools, O12, O10, O18 testnet orders, no automatic merges; fourth batch refined: S2-11, S2-05b, S3-10, S3-04, S3-05, S3-09a, S3-06, S3-08, S3-11, S4-03, S4-05, S4-10, S4-11, S4-07b). Before that, 8 Dec 2026, morning (all nine batch PRs merged: #148 `e67fe48`, #149 `882feb8`, #153 `5bc5396`, #154 `5836ef0`, #155 `7226796`, #156 `6cf8279`, #158 `b985d60`, #159 `f9e9dad`, #160 `4a7773c`; third batch refined: TD-10, TD-03, S2-10, S2-13a, S4-02, S4-07a). Before that, 8 Dec 2026, early morning (Claude Web review of the nine batch PRs #148, #149, #153 to #156, #158 to #160: every batch ticket is IN REVIEW; TD-10 (#161) filed and refined; TD-03 (#127) refined with the dashboard hop; next Phase 2 batch proposed: fixes, TD-10, TD-03). Before that, 7 Dec 2026, late evening (S2-05, S4-01, TD-05 and TD-09 DONE: PRs #145, #151, #150, #147; TD-08 and TD-01 in review, PRs #148 and #149). Before that (second batch refined: TD-09, TD-08, S2-08, S2-09 (web packages approved by the owner), TD-01, TD-05, S3-03, S4-01; TD-08 and TD-09 ticket files added). Earlier the same day (S2-04 and S2-06 DONE, PRs #137 and #138; S2-05 REFINED after the owner's decision; S2-05b split out; S2-07, TD-02, TD-06, TD-04 and S3-02 REFINED; owner's real-data rule added to dashboard tickets). Update this file in the same PR as any state change.

## Now

| | |
|---|---|
| **READY** | None open until the owner names the third batch in the Claude Code prompt (A38). The second batch is merged; S2-07 (#41) and S2-09 (#43) issues stay open for owner evidence (24-hour relay run; local login check) |
| **READY (research track, A29)** | None until the owner names the fourth batch. S3-02 and S3-03 are DONE. S3-10 storage decided (A42) |
| **Batch to follow (A38, owner, 7 Dec 2026)** | S2-05 (#39) is **DONE** (PR #145, `399f644`). Background: the owner settled its inputs on 7 Dec 2026, 15:15 UTC (`py_webauthn` approved; physical keys not a blocker, verified before production deployment; several keys per user; simulated authenticators in tests). Split: S2-05 is the API and database (migration `0006`); the `web/` screens and the Playwright test are S2-05b, after S2-09. Claude Web marks it READY |
| **Second batch, refined 7 Dec 2026 (A38), in order** | Phase 2 track: TD-09 (#142, docs), TD-08 (#141, tests), S2-08 (#42, after S2-07 or stacked on it), S2-09 (#43; web packages approved by the owner, 7 Dec 2026, 17:37 UTC). Research track: TD-01 (#58, tests), TD-05 (#135, CI, critical), S3-03 (#49, stacked on S3-02 if unmerged, critical), S4-01 (#59, ADR-011 Provisional, critical because of its register row). Each becomes READY when the owner names it in the Claude Code prompt or Claude Web marks it |
| Which READY ticket a session takes | The one the owner names. If the owner names none, the Phase 2 track |
| **IN REVIEW** | None. The second batch merged on the owner's "merge N" messages, 8 Dec 2026 |
| **Third batch (refined 8 Dec 2026), in order** | Phase 2 track: TD-10 (#161, current-session endpoint), TD-03 (#127, trusted-proxy client IP and per-email limit), S2-10 (#44, Overview; Lightweight Charts approved by the owner, 8 Dec 2026, 01:36 UTC), S2-13a (#110, invitations and user administration, API and database). Phase 4 track: S4-02 (#60, risk service skeleton, refuse-all), S4-07a (#65, persistent halt without order cancel). All critical. READY when the owner names them in the Claude Code prompt (A38). Held back: S2-11 (Playwright, Trivy, ZAP not yet approved), S2-05b, S2-13b, S2-14, S2-12 (order); S3-04 to S3-06, S3-08, S3-09, S3-11 (S3-10 storage decision); S3-07 (C6); S4-03, S4-05 and downstream (O12, O10); S4-07b, S4-08, S4-10, S4-11, S4-15 (testnet orders, O18); TD-07 (O22) |
| **Fourth batch (refined 8 Dec 2026, after A42 to A47), in order, after the third batch** | One ticket at a time, each with its own draft PR; every PR waits for the owner's "merge N" (A47). Phase 2 track: S2-11 (#45, CI web/e2e/Trivy/ZAP, A43), S2-05b (step-up screens). Research track: S3-10 (#56, research store, A42), S3-04 (#50), S3-05 (#51), S3-09a (#55, config approval API), S3-06 (#52), S3-08 (#54), S3-11 (#57). Phase 4 track: S4-03 (#61, equity and floor with A45 ratchet), S4-05 (#63, daily loss, A44), S4-10 (#68, order lifecycle, testnet, A46), S4-11 (#69, exchange stops, M19 probe), S4-07b (#65, cancel on halt). READY when the owner names them in the Claude Code prompt. Still held: S4-04 (exposure-cap values need the owner's approval), S4-08 (O4 open), S4-12 (refine after S4-11), S4-15 (after S4-08 and S4-12), S3-07 (C6 open), S2-13b (after S2-05b), S2-14 (after S2-13 and TD-02), S2-12 (end of phase). TD-07 (#140, crypto-shredding, A48) joins the Phase 2 track after S2-13a. Needs a separate owner approval before use: creating the S3 bucket (`terraform apply`, cloud spend) |
| **Fifth batch (refined 8 Dec 2026, evening), in order, after the fourth** | One ticket at a time, each with its own draft PR; every PR waits for the owner's "merge N" (A47). Phase 2 track: TD-11 (#175, WebSocket through the web server), TD-12 (#176, login hardening), TD-02 (#113, free-text redaction), S2-14a (#111, per-user testnet key storage; needs TD-07, merged), S2-13b (screens, after S2-05b). Phase 4 additions after the owner's O4 decision (A53): S4-08 (#66, hold and alert, no automatic sell) and S4-15 (#73, drill), after S4-07b, S4-10 and S4-11. TD-07 (#140), TD-03 (#127), S2-13a (#110), TD-10 (#161) and S2-07 residual docs are merged (PRs #173, #169, #171, #168, #167). S2-10 (#170) is held for the owner's screenshot review. Still held: S2-14b (screen, after S2-05b and S2-13b), S2-12 (end of phase), S4-04 and S4-06 (exposure-cap values: owner card), S4-09, S4-12 to S4-14, S3-07 (C6), S3-09b (after S2-05b). Not refined: Phases 5 to 9 (G2, ML stack, cloud spend, Telegram recipients) |
| Next, in order | S2-04 (RBAC), S2-06 (READY batch); S2-05 after the owner's input; S2-07; TD-02 (#113) before S2-14; TD-03 (#127) before any deployment behind a proxy (S6-02). Closeout alongside: CO-3 then CO-4 (when the owner is at their machine), CO-1 (owner actions), CO-9 |
| Owner actions that unblock tickets | Re-run the S2-03 owner bootstrap (local database was reset on 7 Dec); run CO-3 on your machine; confirm the #29 alerts closed and CodeQL and secret scanning are on (CO-1) |
| Not authorised | CO-8 (M19 order probe, O18); every testnet order create/modify/cancel run; live mode, real money, production credentials or infrastructure, cloud spend; risk-limit or scope changes. Phases 3 to 9 development is authorised (A37, 7 Dec 2026); `status:not-authorised` comes off their issues after the A37 PR merges |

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
| [S2-05b](issues/phase-02/S2-05b-step-up-web-ui.md) ⚠ | Hardware-key screens and virtual-authenticator E2E test (split from S2-05). **REFINED** (8 Dec, fourth batch) | high | S2-05, S2-09, S2-11 | FR-01, NFR-08 |
| [S2-06](issues/phase-02/S2-06-audit-hash-chain.md) ⚠ #40 | Hash-chained audit log and verifier (migration 0005 planned). **DONE** (PR #138, `813c498`, 7 Dec 2026) | critical | S2-02, S2-03 | FR-31 (Provisional: grants plus hash-chaining) |
| [S2-07](issues/phase-02/S2-07-live-price-relay.md) #41 | Public live-price relay through Redis. **DONE** (PR #153, `5bc5396`; issue open for the owner's 24-hour run) | high | S2-01; S1-09 recorder patterns | FR-05 (live prices by WebSocket) |
| [S2-08](issues/phase-02/S2-08-read-endpoints.md) #42 | Read-only market, portfolio and halt endpoints. **DONE** (PR #158, `b985d60`) | high | S2-04, S2-07 | FR-07, FR-08 (data), FR-09 (read only) |
| [S2-09](issues/phase-02/S2-09-web-foundation.md) #43 | Next.js dashboard foundation. **DONE** (PR #160, `4a7773c`; issue open for the owner's local login check) | high | S2-08; Next.js, React, TypeScript, ESLint, Vitest and openapi-typescript approved in the tooling inventory | FR-07, NFR-08 |
| [S2-10](issues/phase-02/S2-10-overview-screens.md) #44 | Overview screens, phone-first. **REFINED** (8 Dec; chart: Lightweight Charts 5.3.0, approved by the owner 8 Dec) | high | S2-09, TD-10 | FR-07, FR-08 (view, partial), NFR-08 |
| [S2-11](issues/phase-02/S2-11-ci-web-e2e-dast.md) #45 | CI: web checks, Playwright, Trivy, ZAP. **REFINED** (8 Dec, fourth batch) | critical | S2-09, S2-10; Trivy and OWASP ZAP pinned in the tooling inventory | NEW-5, NFR-10 |
| [S2-13](issues/phase-02/S2-13-invitations-user-admin.md) ⚠ #110 | Invitations and user administration (multi-user). **REFINED** (8 Dec; split: S2-13a API and database, third batch; S2-13b screens after S2-05b) | critical | S2-04, S2-05 | NEW-8, FR-01, FR-02 |
| [TD-02](issues/phase-02/TD-02-free-text-log-redaction.md) #113 | Log redaction: name=value secrets in free text, and `signature`. **REFINED** (7 Dec; in the fifth batch, before S2-14a) | high | S2-01 | NFR-03 |
| [TD-03](issues/phase-02/TD-03-trusted-proxy-client-ip.md) ⚠ #127 | Trusted-proxy client IP and per-email rate limit for `/api/v1/auth`. **IN REVIEW** (8 Dec; draft PR, waits for "merge N") | medium | S2-03 (DONE); before S6-02 or any deployment behind a proxy | FR-01, NFR-03 |
| [TD-07](issues/phase-02/TD-07-crypto-shredding-erasure.md) ⚠ #140 | Personal-data erasure by crypto-shredding (A48, nine owner conditions). **READY** (owner, 8 Dec; after S2-13a, before S2-14) | critical | S2-06 (DONE), S2-13a; A48 | FR-01, FR-31, NEW-8, NFR-03 |
| [TD-06](issues/phase-02/TD-06-audit-lock-timeout.md) ⚠ #139 | Audit chain lock contention: audit rows last, `lock_timeout`. **DONE** (PR #155, `7226796`) | high | S2-06 (DONE); before engine code writes audit rows | FR-31, NFR-01 |
| [TD-08](issues/phase-02/TD-08-rbac-ledger-probes.md) #141 | RBAC probes for the capital ledger; later per-account tables join the probes. **DONE** (PR #148, `e67fe48`) | medium | S2-04 (DONE) | FR-02, NEW-8 |
| [TD-09](issues/phase-02/TD-09-login-hash-residual-risk.md) #142 | SECURITY_CONTROLS: residual risk of the login hash lookup. **DONE** (PR #147, `59ec1a5`) | low | S2-04 (DONE) | NFR-03 |
| [TD-10](issues/phase-02/TD-10-current-session-endpoint.md) ⚠ #161 | Current-session endpoint for the dashboard (proposed in PR #160). **IN REVIEW** (8 Dec; draft PR, waits for "merge N") | high | S2-09 (#43, PR #160) | FR-01, FR-02, NEW-8 |
| [TD-11](issues/phase-02/TD-11-web-websocket-proxy.md) ⚠ #175 | Live-price WebSocket through the dashboard's web server (found with S2-10: the upgrade gets a 404, so prices poll). **DONE** (PR #178, `3d842c4`; pushed prices in the browser need S2-10 #170) | medium | S2-07, S2-09, TD-03 (#169) | FR-05, NFR-08 |
| [TD-12](issues/phase-02/TD-12-login-hardening-followups.md) ⚠ #176 | Login hardening follow-ups: IPv6 /64 grouping, revoke pending TOTP session after 5 bad codes, rate-limit throttle and refusal audit rows. **DONE** (PR #179, `2ba0107`) | medium | TD-03, S2-13a | NFR-03, NEW-8 |
| [TD-13](issues/phase-02/TD-13-price-source-labels.md) #182 | Price endpoints keep the stored source label; relay `public` maps to `live`, unknown to `unavailable` (A40 defect found by S2-11). **DONE** (PR #186, `0dd5f6d`) | high | S2-07, S2-08 | A40, FR-07 |
| [TD-14](issues/phase-02/TD-14-image-vulnerabilities.md) ⚠ #183 | Fix fixable CRITICAL/HIGH image vulnerabilities (base-image digests; remove npm and corepack from the web runtime). **PARTLY DONE** (PR #187, `f66c7f9`: npm removed; the 12 Debian findings wait for rebuilt base images, TD-16 #188, A56) | high | S2-11 finding | NFR-03, A43 |
| [TD-15](issues/phase-02/TD-15-s2-14a-s2-11-followups.md) #184 | Follow-ups from the S2-14a and S2-11 review (count after step-up, authenticated ZAP, no Docker socket for Trivy, testnet `canWithdraw`). **SPEC** | low | S2-14a, S2-11 | NFR-03 |
| [TD-16](issues/phase-02/TD-16-base-image-digest-bump.md) ⚠ #188 | Bump base-image digests when rebuilt Debian images appear; Trivy must report 0 (A56). **WAITING** on upstream | high | TD-14 | NFR-03, A43 |
| [S2-14](issues/phase-02/S2-14-user-exchange-key-storage.md) ⚠ #111 | Per-user exchange key storage with permission check | critical | S2-02, S2-05, S2-13, TD-02 | NEW-8, FR-03, FR-04, NFR-03 |
| [S2-12](issues/phase-02/S2-12-auth-threat-model-review.md) #46 | Auth and tenant-isolation threat-model update and phase security review | high | S2-01..S2-11, S2-13, S2-14 | NEW-5, NEW-8, A18 (preparation) |

### Phase 3: Trading research and backtesting Exit: G1, G2.

| Ticket | Title | Priority | Depends on | Requirements |
|---|---|---|---|---|
| [S3-01](issues/phase-03/S3-01-strategy-base.md) #47 **DONE** (PR #121, `d41dd48`) | Strategy base class: signals only, ADR-009 guards | critical | A29, A31, A32 (recorded 5 Dec 2026) | FR-10, ADR-001, ADR-003, ADR-009 |
| [S3-02](issues/phase-03/S3-02-fill-rules.md) #48 | Realism layer: pessimistic fill rules. **DONE** (PR #154, `5836ef0`) | critical | S3-01 | FR-16, NEW-2, ADR-005 |
| [S3-03](issues/phase-03/S3-03-cost-model.md) #49 | Realism layer: fee, spread and slippage cost model. **DONE** (PR #159, `f9e9dad`) | critical | S3-02; order-book data from S1-09 | FR-16, NEW-2, ADR-005 |
| [S3-04](issues/phase-03/S3-04-backtest-runner.md) #50 | Backtest runner, baselines and doubled-cost reports. **REFINED** (8 Dec, fourth batch) | high | S3-02, S3-03, S3-10 | FR-16, A5 (blueprint metrics) |
| [S3-05](issues/phase-03/S3-05-walk-forward.md) #51 | Walk-forward, deflated Sharpe and Monte Carlo. **REFINED** (8 Dec, fourth batch) | high | S3-04 | FR-17, G2 |
| [S3-06](issues/phase-03/S3-06-trend-strategy.md) #52 | Candidate: EMA/RSI trend. **REFINED** (8 Dec, fourth batch) | high | S3-01, S3-05 | FR-10 |
| [S3-07](issues/phase-03/S3-07-capped-dca-decision.md) #53 | Capped DCA under ADR-009 (owner decision first) | medium | Owner decision on conflict C6 | FR-10 (capped DCA) |
| [S3-08](issues/phase-03/S3-08-range-mean-reversion.md) #54 | Candidate: range mean-reversion. **REFINED** (8 Dec, fourth batch) | high | S3-01, S3-05 | FR-10 (Grid replacement), ADR-006, P13 |
| [S3-09](issues/phase-03/S3-09-config-approval.md) ⚠ #55 | Owner-approved strategy configuration with 24-hour delay. **REFINED** (8 Dec, fourth batch) | critical | S2-05 (Owner step-up), S2-06 (audit) | FR-11, FR-32 (Must, A15) |
| [S3-10](issues/phase-03/S3-10-private-results-storage.md) #56 | Private storage for results and parameters. **REFINED** (8 Dec, fourth batch) | high | Owner decision on the storage location | CLAUDE.md public-repository rule |
| [S3-11](issues/phase-03/S3-11-backtest-ui-gate-report.md) #57 | Backtest pages and G1/G2 gate report. **REFINED** (8 Dec, fourth batch) | medium | S3-04, S3-05, S3-10 | FR-16 (reports in the UI), FR-17 |
| [TD-01](issues/phase-03/TD-01-downloader-cli-tests.md) #58 | Unit tests for the candle downloader CLI and store. **DONE** (PR #149, `882feb8`) | medium | Owner approval of Phase 3 | FR-06, NFR-10 |
| [TD-04](issues/phase-03/TD-04-strategy-exit-overrides.md) ⚠ #134 | Guard the exit path: forbid `confirm_trade_exit`, `custom_exit_price` and `order_types` overrides. **DONE** (PR #156, `6cf8279`) | high | #122; before S3-06 and S3-08 | ADR-009 |
| [TD-05](issues/phase-03/TD-05-strategy-base-ci-coverage.md) ⚠ #135 | Measure and gate `engine/strategy/base.py` coverage in CI. **DONE** (PR #150, `6785d4b`) | medium | #122 | TESTING_STRATEGY |

### Phase 4: Risk and execution Exit: kill-switch drill.

| Ticket | Title | Priority | Depends on | Requirements |
|---|---|---|---|---|
| [S4-01](issues/phase-04/S4-01-source-of-truth-adr.md) #59 | ADR-011: exchange as source of truth; reconciliation model. **DONE** (PR #151, `399e6ef`); ADR-011 and A41 stay **Provisional** until the owner approves them | critical | Owner approval of Phase 4 | FR-19, FR-09, NFR-06; Phase 0 report section C1 |
| [S4-02](issues/phase-04/S4-02-risk-service-skeleton.md) ⚠ #60 | Risk service skeleton and approval contract (fail closed). **REFINED** (8 Dec; third batch) | critical | S4-01; S2-01 patterns | ADR-003 (P5), FR-21, NFR-02, NFR-06 |
| [TD-17](issues/phase-04/TD-17-risk-service-caller-authentication.md) ⚠ #191 | Authenticate callers of the risk service (HMAC request signature, replay window, request_id reuse) before it can approve anything. **REFINED** (9 Dec); before S4-03 | high | S4-02 | ADR-003, NFR-03 |
| [TD-18](issues/phase-04/TD-18-risk-body-size-before-read.md) ⚠ | Refuse an oversized request body before reading it (F1). **FILED** (9 Dec, specs only) | medium | S4-02, TD-17 | ADR-003, NFR-03 |
| [TD-19](issues/phase-04/TD-19-request-id-reuse-approval-id.md) ⚠ | A `request_id_reuse` refusal carries no approval id (F2). **FILED** (9 Dec, specs only) | high | TD-17 | ADR-003 |
| [TD-20](issues/phase-04/TD-20-risk-service-key-rotation.md) ⚠ | Rotation procedure for `RISK_SERVICE_KEY` (F3). **FILED** (9 Dec, specs only); before S4-09 | high | TD-17 | NFR-03 |
| [TD-21](issues/phase-04/TD-21-s4-09-halt-recheck-before-send.md) ⚠ | S4-09 re-checks the halt immediately before sending any entry (N2). **FILED** (9 Dec, specs only); fold into S4-09 | critical | S4-07a, S4-09 | ADR-007, FR-29, NEW-7 |
| [S4-03](issues/phase-04/S4-03-equity-capital-state.md) ⚠ #61 | Equity, start-of-day snapshot and capital floor. **REFINED** (8 Dec, fourth batch) | critical | S4-02; owner decision O12 (daily reset time; default 00:00 UTC, Provisional) and O10 (floor ratchet; default off) | FR-22, FR-23, A4, A5 |
| [S4-04](issues/phase-04/S4-04-pre-trade-checks.md) ⚠ #62 | Pre-trade checks: sizing, exposure caps, stop validation | critical | S4-03 | FR-21 (0.5%, A3), FR-24, NEW-6 |
| [S4-05](issues/phase-04/S4-05-daily-loss-l1.md) ⚠ #63 | Daily loss limit and L1 pause. **REFINED** (8 Dec, fourth batch) | critical | S4-03, S4-04; O12 | FR-22 (2%, A5), ADR-007 L1 |
| [S4-06](issues/phase-04/S4-06-permission-gate.md) ⚠ #64 | Trade-permission gate and "not trading because" | critical | S4-04, S3-03 (cost model), S3-09 (approved configs) | NEW-4, FR-25, ADR-008, P11 |
| [S4-07](issues/phase-04/S4-07-persistent-halt-l2.md) ⚠ #65 | Persistent halt, L2, Owner-only clear. **REFINED** (8 Dec; split: S4-07a without order cancel, third batch; S4-07b cancel after S4-10 and O18) | critical | S4-02, S2-05, S2-06 | NEW-7, FR-29 (persistence), ADR-007 L2 |
| [S4-08](issues/phase-04/S4-08-l3-exit-ladder.md) ⚠ #66 | L3 kill switch: hold behind exchange stops and alert (ADR-007 amended; O4 = B, A53). **REFINED** (8 Dec) | critical | S4-07, S4-10, S4-11; A53 (O4 = B); **explicit owner authorisation for the order-generating testnet runs (A21)** | FR-23 (A4), ADR-007, P9 |
| [S4-09](issues/phase-04/S4-09-freqtrade-risk-client.md) ⚠ #67 | Freqtrade risk client: fail-closed callback, stake from approval | critical | S3-01, S4-04 | ADR-003, ADR-009, NFR-02 |
| [S4-10](issues/phase-04/S4-10-order-lifecycle.md) ⚠ #68 | Order lifecycle, deterministic IDs, retries, partial fills. **REFINED** (8 Dec, fourth batch) | critical | S4-01, S4-02; owner's testnet trade key (read plus spot trade), held outside Git and CI; **explicit owner authorisation for the order-generating testnet runs (A21)** | FR-19, NEW-6, NFR-05 |
| [S4-11](issues/phase-04/S4-11-exchange-stops.md) ⚠ #69 | Exchange-side stop on every entry. **REFINED** (8 Dec, fourth batch) | critical | S1-11 M19 probe completed by the owner (ADR-010 evidenced); S4-10; **explicit owner authorisation for the order-generating testnet runs (A21)** | FR-20, ADR-010 |
| [S4-12](issues/phase-04/S4-12-reconciler.md) ⚠ #70 | Reconciler and order trace | critical | S4-01 (ADR-011), S4-10, S4-11 | FR-19 (reconcile), FR-09, NFR-06, CLAUDE.md reconciliation rule |
| [S4-13](issues/phase-04/S4-13-capital-ledger-split.md) ⚠ #71 | Capital ledger and profit-split instruction | high | S4-12; O1 (split ratio, no default) | FR-26, FR-27, ADR-002, P4 |
| [S4-14](issues/phase-04/S4-14-adversarial-suite.md) #72 | Adversarial test suite | critical | S4-02..S4-13 | NEW-5 (adversarial layer), blueprint A4 |
| [S4-15](issues/phase-04/S4-15-kill-switch-drill.md) ⚠ #73 | Kill-switch drill on testnet. **REFINED** (8 Dec; criteria updated for A53) | critical | S4-07, S4-08, S4-12; the owner's machine and testnet key; **explicit owner authorisation for the order-generating testnet runs (A21)** | ADR-007 drill criteria, A7 (watchdog and kill-switch testing) |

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
| [S5-09](issues/phase-05/S5-09-regime-detector.md) #82 | Regime detector (FR-12) | high | S4-06, S3-04 | FR-12 (Provisional: raised to Must), ADR-008 |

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
| [S6-09](issues/phase-06/S6-09-paper-trading-run.md) #91 | Paper trading run and calibration capture | high | S6-02..S6-08; at least one G2-passing strategy with an approved configuration | FR-18, NEW-2 |
| [S6-10](issues/phase-06/S6-10-operational-runbooks.md) #92 | Operational runbooks | high | S6-02..S6-08 | SDLC document section 9.3; Phase 0 report section B (runbooks missing) |

### Phase 7: System validation Exit: G3 readiness report (owner signs G3).

| Ticket | Title | Priority | Depends on | Requirements |
|---|---|---|---|---|
| [S7-01](issues/phase-07/S7-01-calibration-report.md) #93 | Paper-versus-backtest calibration report | critical | S6-09 running for at least 4 weeks; O11 tolerances decided | NEW-2, G3, O11 |
| [S7-02](issues/phase-07/S7-02-chaos-suite.md) #94 | Long-running reliability and chaos suite | critical | Phase 6 complete | NFR-01, NFR-05; owner directive (failure simulation, recovery and restart testing) |
| [S7-03](issues/phase-07/S7-03-security-hardening.md) #95 | Security hardening and threat-model validation | critical | Phase 6 complete | NEW-5, NFR-03, NFR-04, A18 |
| [S7-04](issues/phase-07/S7-04-audit-integrity.md) #96 | Audit-log integrity verification and tamper tests | high | S2-06, S6-03 | FR-31, owner directive (audit-log integrity) |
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

