# Progress register

## Status (27 Dec 2026; update with every entry)

### 1. Overall

| Item | State |
|---|---|
| Current phase | Phase 2 (backend and dashboard) closing; Phase 3 research and Phase 4 risk and execution in development (A37). Phase 1 closeout continues alongside |
| Working mode | A47: every PR waits for the owner's "merge N". A59 (parallel workstreams, caps: at most 2 critical PRs open in workstream A): approved 10 Dec 2026 14:32 UTC; in force; recording pending (#204). A61 is approved by the owner as written (15 Dec 2026) but takes effect only when its recording PR merges on the owner's "merge N". A73 (24 Dec 2026, #339): GitHub auto-merge for eligible, non-critical PRs only; in force since 25 Dec 2026, 08:32 UTC |
| Issues closed per phase (GitHub milestones, 27 Dec 2026, 11:55 UTC, read from the API) | P1 14/18; P2 67/80; P3 13/20; P4 30/51; P5 0/10; P6 1/16; P7 0/10; P8 0/7; P9 0/3 |
| Gates | G1: Awaiting (evaluator merged, S3-12; every verdict provisional until the owner's #223 sideways rule). G2, G3: Awaiting. None assessed; development approval never passes a gate (A37) |
| Migrations on `main` | 0001 to 0051 (0045 follows 0046, 0048 follows 0050, 0051 follows 0048, 0049 follows 0051); what each one does: [DATABASE_ARCHITECTURE.md](architecture/DATABASE_ARCHITECTURE.md). |
| CI on `main` | Every merge up to `f2fdc38` came from a green, up-to-date head (ruleset); see the Actions tab for the run on `main` |
| Not authorised | Live mode, real money, production credentials or infrastructure, `terraform apply` and cloud spend, risk-limit or scope changes. Testnet order runs only on the owner's machine with the owner's testnet key, never in CI (A46) |

### 2. Backend

| Component | Status | PR | Tests |
|---|---|---|---|
| API, auth, RBAC, step-up, audit chain (S2-01 to S2-06) | Completed | #112, #116, #120, #137, #145, #138 | See each entry; `tradeapi` 96.29% in CI at `732f5f0` |
| Invitations and user administration (S2-13a), crypto-shredding (TD-07), per-account testnet keys (S2-14a) | Completed | #171, #173, #180; screens #406, #408 | Database and API suites in CI |
| Database and migrations | Completed to 0036, RLS forced on every per-account table | | Database suite in CI (`database` job) |
| Financial library (tradecore) | Completed for Phase 1 scope | Sprint 1 PRs | Coverage 99.09% in CI (gate 95%) |
| Risk service (S4-02), caller authentication (TD-17), persistent halt (S4-07a) | Completed; still refuses every entry | #190, #194, #193 | `riskengine` 99.24% in CI at `732f5f0` (gate 80%); halt survives restarts (CI `stack` job) |
| Risk checks (S4-03 equity and floor, S4-05 daily loss), contract notations (TD-30), order lifecycle (S4-10), parser recursion (TD-34) | Completed; the service still refuses every entry until the S4-06 thresholds and stop-distance limits have approved values | #200, #203, #246, #219, #263 | Risk and database suites in CI |
| Freqtrade risk client (S4-09, with TD-21) | Completed (dry-run; the service still refuses every entry) | #264 | Engine, risk and container tests |
| Permission gate Part A (S4-06), reconciler Part A (S4-12), column grant (TD-35) | Completed; no gate threshold is set, and nothing schedules the reconciler yet (S4-12 Part B) | #311, #309, #310 | Risk, database, API and web suites in CI |
| Halt-check request id (TD-36), per-account caller keys (TD-33), cancel entries on halt (S4-07b) | Completed in code; follow-ups TD-38 (#318) and TD-39 (#319); the halt watcher is not wired | #314, #315, #316 | Risk, engine and database suites in CI |
| Exposure caps 30% per pair and 60% in total, simulated and testnet accounts only (S4-04 Part B) | Completed (A68, A72, ADR-016) | #338 | `risk/tests` in CI |
| Practice account books joined to the dry-run bot (S4-20, S4-21, practice part) | Completed for practice accounts; follow-ups in TD-42 (#344); testnet accounts still have no balance source | #341 | `risk/e2e/practice_run.py`, risk and database suites in CI |
| Capital ledger (S4-13 Part A) | Completed; no instruction while O1 is unset, and nothing schedules the job yet (Part B) | #317 | `engine/ledger` gate 95% in CI |
| Orders and fills read API and screen (S4-16 Parts A and B) | Completed | #265, #271, #274 | API, database and web suites in CI |
| Execution: strategy base and Freqtrade dry-run (S3-01, #122, TD-04) | Completed | #121, #133, #156 | Engine tests and container tests in the pinned Freqtrade image |
| Research store and catalog (S3-10) | Completed; the S3 bucket is not created (needs the owner's spend approval) | #189 | Local and Stubber tests, catalog database tests |
| Backtest runner, baselines, doubled costs (S3-04) | Completed | #195 | `backtest` 98.76% in CI (gate 95%) |
| Strategy configuration approval (S3-09a) | Completed | #197 | |
| The bot runs only the approved configuration (S4-23), its orders are on record (S4-22, practice part), withdrawal and candle size (TD-48, TD-49) | Completed for practice accounts; a real entry still needs the S4-06 thresholds and the stop-distance limits | #346, #358, #376, #416 | `risk/e2e/practice_run.py`, risk, database and API suites in CI |
| Local operation: restart rules and limits (S6-14 Part A), encrypted backups (S6-15), heartbeats and alerts (S6-16) | Completed in code; the 72-hour run and the alert drill need the owner's computer; the phone channel is off | #412, #401, #414, #415 | `local-start` and `windows-tool` jobs in CI |
| Watchdog (S6-06 to S6-08) | Not started | | |

### 3. Frontend

| Component | Status | PR | Tests |
|---|---|---|---|
| Dashboard foundation and login (S2-09) | Completed; the issue waits for the owner's local login check | #160 | Vitest in CI |
| Live prices through the web server (TD-11) | Completed | #178 | |
| Overview screens (S2-10) | Completed, with TD-23 to TD-26 | #170, #228 | Vitest in CI |
| CI web, Playwright, Trivy, ZAP (S2-11) | Completed | #181, #397 | |
| Step-up, admin and key screens (S2-05b, S2-13b, S2-14b, S3-09b) | Completed | #375, #406, #408, #409 | Vitest and Playwright in CI |
| AfrikaFX design, page shell and the pages of the dashboard (S2-15a to e, h to k; S2-17 to S2-21; S2-23; S4-26 Part B) | Completed. Risk and Positions (S4-17, S4-18) are in PR #419 | #368, #371, #373, #391, #392, #393, #402, #403, #404, #410 | Vitest and Playwright in CI |


### 4. Security and infrastructure

| Item | State |
|---|---|
| CI checks | quality, security (gitleaks, Bandit, Semgrep, pip-audit), database, stack, terraform validate and Checkov, CodeQL, governance-checks |
| CodeQL | Passing on every PR. No open alert; both #29 alerts fixed on 3 Dec 2026 (VERIFIED, 27 Dec 2026) |
| Open findings | TD-15 #184 item 4; TD-31 #254: done, three ASVS items stay a "pass with a condition" (2.1.7, 2.2.3, 2.8.5); TD-53 #378 (Freqtrade image: 13 judged, accepted by the owner until its next release); TD-55 #382 item 4 |
| Repository protection | Public; ruleset active, 0 bypass actors; `main` protected (A24) |
| Infrastructure | Local compose stack only; no cloud resources. The S3-10 Terraform module is validated and never applied (A58) |

### 5. Blockers and owner decisions pending

| Item | State |
|---|---|
| Blocked on the owner | CO-1 (#2), CO-3 (#11), CO-4 (#12), #41 24-hour relay run, #43 local login check, #127 check; M19 probe run (unblocks S4-11); the recorder run for calibration (then S4-06 thresholds); O22 |
| Awaiting the owner's merge | #432, #435 and #438 are approved (27 Dec 2026, 17:44 UTC) and go in one at a time |
| Owner decisions outstanding | The A61 recording PR (#204, after this PR); the #223 sideways rule; O1 (kept unset); the S4-06 thresholds (after calibration and backtests); see the owner decision queue in [decision-register.md](decision-register.md). The decisions of 24 Dec 2026 are A64 to A71 (#320, `1833be6`) |

One entry per task, newest first, in the format required by CLAUDE.md.

## 2026-12-29 S8-08 step 1 (#428), S8-03 (#103): the design for a live start, ADR-020 (Claude Web, cloud session)
- **Objective:** write down how a live start could become possible, and which two independent barriers stop it otherwise. The owner asked on 29 Dec 2026 to work on what blocks live trading.
- **Implementation completed:** ADR-020, documents only. Barrier 1 is an approval the owner signs with a hardware key; barrier 2 is a network list the owner opens by hand. After an approval ends, no new trade but exits still work. It also lists every part that names a venue or an account label (S8-08 step 2).
- **Technical decisions:** a signing credential of its own, never used for a login; the public keys, the signed approval and the revocations are files on the live machine, not only database rows. Register P19, Provisional.
- **Files changed:** `docs/adr/ADR-020-live-start-and-venue.md`, `docs/adr/README.md`, `docs/decision-register.md`, this file.
- **Tests executed:** the governance check, 0 problems. No code changed. A second Claude session reviewed the design at `c454802` (changes needed) and `6d12a60` (PASS).
- **Security findings:** containers can reach any address today (`infra/compose/compose.yaml` has one ordinary network), so every present barrier against the live exchange is in our own code. Dry-run is forced twice, and no exchange key is configured.
- **Known limitations:** nothing is built. #428 stays BLOCKED. Two points are INFERRED or NOT VERIFIED and named in the record.
- **Outstanding dependencies:** OWNER DECISION REQUIRED: the design, then later O2, O3, #427. S4-24 (#329) and S4-15 (#73) on the testnet, and G3 (#100), come before any live code. Approving the design is not permission to trade live.
- **Next recommended task:** the judged strategy runs (#424) on the owner's computer.

## 2026-12-29 Tickets for the admin side and the official website (#490 to #494, #499, #500) (Claude Web, cloud session)
- **Objective:** the owner asked on 29 Dec 2026 for a complete admin side and an official website; find what is missing and file it.
- **Implementation completed:** specifications and issues: S2-24 #490 (accounts page), S2-25 #491 (open invitations), S2-26 #492 (admin home page), S2-27 #493 (website, built locally), S6-17 #494 (website online, BLOCKED). Rows in BACKLOG and the issue index. No code.
- **Findings (VERIFIED at `0d24a6b`):** the API can switch an account off, but no page does and no route lists the accounts; an open invitation can be neither listed nor withdrawn; the admin view has no home page of its own. No website ticket existed. Added the same day: S6-18 #499 (password-reset link by email), after the owner said yes to it at 16:59 UTC; it changes the choice of 25 Dec 2026 in TD-54. No email service is opened or paid for. Also S2-28 #500 (public applications): On 29 Dec 2026 (17:06 UTC) the owner chose "Anyone applies, you approve" on a decision card asking "Who should be able to create an account?" It amends ADR-012 point 7 through its own ADR, which comes first; until that is merged, ADR-012 stands.
- **Tests executed:** governance check, 0 problems. Every issue title compared with the existing ones first: no duplicate.
- **Security findings:** none new.
- **Known limitations:** `gh issue create` needs GraphQL, which this cloud session does not offer, so the issues were created with the REST API, using the same titles, labels and milestones as the publishing script's dry run.
- **Outstanding dependencies:** On 29 Dec 2026 (16:54 UTC) the owner reported that their lawyer said the AfrikaFX name and logo may be used in public. This records the owner's statement; Claude has not seen the advice. The website may be built; publishing it still waits for the owner's approval of the cost and of the publication (#494). BRAND_GUIDELINES section 5 and the decision register still show the check as open; they are governance or brand documents and change with S6-17.
- **Next recommended task:** S2-24, S2-25 and S2-27 (READY from 29 Dec 2026), then S2-26, after the approved merges.

## 2026-12-29 The owner's answers of 29 December, three tickets and the Phase 4 report draft (Claude Web, cloud session)
- **Objective:** the owner's decisions of 29 Dec 2026 stand in the register, and the documents say what is decided, built and open.
- **Implementation completed:** documents only. Decisions A78 to A81, A83 and A84 (A82 belongs to #254); ADR-019 with five of its eight questions answered; the tickets TD-75 (#462), TD-76 (#463) and TD-78 (#480); the choices of #426 as they were put to the owner; a draft of the Phase 4 completion report (#299) with the verdict **awaiting**.
- **Technical decisions:** none beyond the owner's. In THREAT_MODEL two rows were called B-32; the one of TD-70 is now B-34.
- **Files changed:** `docs/decision-register.md`, ADR-019, THREAT_MODEL, BACKLOG, the ticket files, `docs/reports/PHASE_4_COMPLETION_REPORT.md`, this file.
- **Tests executed (VERIFIED, cloud session):** for TD-75, the bot's client, the risk service and a real database with the first answer held back for 1.3 s: refused for the bot, recorded as approved, the pair blocked after 14 minutes and free after 16. For TD-76, Binance's public host has no 1h candle for 24 March 2023, 13:00 UTC. The governance check passes.
- **Security findings:** none.
- **Known limitations:** no code changes here. The report is not signed, and Phase 4 is not complete.
- **Outstanding dependencies:** governance documents, so the owner's "merge N". OWNER DECISION REQUIRED: questions 1, 2 and 8 of ADR-019, the thresholds (#64), the stop limits (#425) and the sideways rule (#223).
- **Next recommended task:** the record that makes a passed strategy test count (#426).

## 2026-12-29 TD-79 (#496): the login setup checks one authenticator code first (Claude Code, cloud session)
- **Objective:** a login whose authenticator entry does not match is found at setup, not at the next sign-in. The owner could not sign in on 29 Dec 2026: every code was refused.
- **Implementation completed:** `bootstrap_owner` shows the key, asks for a code (five tries) and only then writes. The database's clock decides, and a difference with the computer's clock is named. The accepted code is used up. Every other refusal now comes before a key is shown. `afrikafx.py owner --reset` no longer touches a service.
- **Technical decisions:** the entry keeps the name "Trading platform": the owner moved the AfrikaFX name in authenticator apps to Phase 8 (A70, S2-15g). No transaction is open while the person types.
- **Files changed:** `api/src/tradeapi/bootstrap_owner.py`, `scripts/afrikafx.py`, `.github/scripts/stack_auth_smoke.py`, `.github/scripts/local_start_check.py`, their tests, `RUN_IN_BROWSER.md`, `RUNBOOK.md`, `DEVELOPMENT_SETUP.md`, the ticket and the backlog.
- **Tests executed (VERIFIED, cloud session):** all authentication tests and the start tool's tests on PostgreSQL and Redis passed (336, then the setup's own tests again after the last edit). The real command was run in a terminal: a new login, and a reset with one wrong code first. Without a right code nothing is created; on a reset the old password, key and session still work. ruff and mypy pass.
- **Security findings:** none. No dependency, migration or limit changed; the key is still never logged.
- **Known limitations:** why the owner's own codes were refused is INFERRED (an old or mistyped entry); the clock of their computer is NOT VERIFIED.
- **Outstanding dependencies:** OWNER DECISION REQUIRED: "merge N" after the independent review (critical, auth).
- **Next recommended task:** the review of this change.

## 2026-12-29 S4-28 (#426), ADR-019 question 7: the gate asks both lists of market types (Claude Code, cloud session)

- **Objective:** a strategy may trade only in the market types of its own passed test, and only if the approved list allows them too (the owner's choice of 29 December, A78).
- **Implementation completed:** the gate's regime check needs the present regime, the approved list and the tested list. Each list refuses with its own reason; a missing input refuses as unavailable. The dashboard has words for the new reason `regime_not_tested`.
- **Files changed:** `risk/src/riskengine/gate/__init__.py`, `web/src/features/gate/view.ts`, tests, ADR-019.
- **Tests executed and results (VERIFIED, local):** permission gate and pre-trade tests 106 passed; web gate tests 6 passed.
- **Security findings:** none; the change can only refuse more.
- **Known limitations:** nothing fills the present regime or the tested list. Both need the rule of #223, which the owner has not decided. Until then every entry is refused here.
- **Outstanding dependencies:** #223; part 3 of question 3.
- **Next recommended task:** the round-trip cost, once the owner answers question 2.

## 2026-12-29 TD-31 Part C (#254): a person is told when their sign-in details change (Claude Code, cloud session)
- **Objective:** each person sees in the dashboard when their own password or security keys changed, or when a used authenticator code was presented (A82).
- **Implementation completed:** migration 0049 (two functions for the signed-in person's own notices, and how far they have seen them); `GET /api/v1/auth/notices` and `POST /api/v1/auth/notices/seen`; a used code is now told apart from a wrong one in the audit row, never in the answer; the bell counts the notices in both views; the part "Your sign-in" on the Notifications page, which the admin view can now open.
- **Technical decisions:** the notices are read from the audit log, so nothing is stored twice and none can be deleted. "Seen" is a place in the audit chain and not a time, so a notice written while the person looked at the list stays unseen. At most 10 notices are about used codes, so many of those cannot push a password change out of the list. The read is outside the login limit because the bell asks every minute.
- **Files changed:** `db/migrations/versions/0049_sign_in_notices.py`, `api/src/tradeapi/auth/notices.py`, `auth/routes.py`, `owner/routes.py`, `admin/password_reset.py`, `audit/catalogue.py`, `web/src/features/notifications/`, the shell, 64 reference pictures of the two backtest screens (the bell is new in the admin view), tests, the ticket, SECURITY_CONTROLS, THREAT_MODEL, DATABASE_ARCHITECTURE, SYSTEM_ARCHITECTURE, MONITORING_AND_ALERTING, the ASVS review, the review package.
- **Tests executed (VERIFIED, cloud session):** on the newest state of `main`: database suite 1168 passed; API suite 2262 passed; web suite 1156 passed; the new browser tests passed in both views; accessibility suite 116 passed; lint, types and governance check clean. NOT RUN here: the browser tests with the seeded backend, which run in GitHub only.
- **Security findings:** none open.
- **Known limitations:** in the app only, so a person learns it at their next visit; ASVS 2.2.3, 2.5.5 and 2.8.5 are therefore "pass with a condition" for the reviewer. A used code can be the person's own (a form sent twice); the page says so. The owner's `bootstrap_owner --reset` creates no notice.
- **Outstanding dependencies:** 0049 follows 0051; the independent review passed at `0bcad79b`; the owner approved the merge on 29 Dec 2026 (11:52 UTC, on a decision card), once every check is green (critical: sign-in, a migration).
- **Next recommended task:** the Phase 2 report (#295).

## 2026-12-29 S4-28 (#426), ADR-019 question 3, part 3: the risk service checks the test and the running code (Claude Code, cloud session)

- **Objective:** the permission gate's `g2_passed` and `expected_edge` come from the approved record, never from the bot.
- **Implementation completed:** `riskengine/evidence.py` reads the record at every request and hashes the deployed strategy code itself. The launcher hashes what it starts; the bot sends that with each approval request (`code_sha256`, optional in the contract), and a missing or different hash refuses. Compose gives the risk service the same read-only folders and image digest as the bot.
- **Files changed:** `risk/src/riskengine/{evidence,app,contracts}.py`, `engine/launcher/`, `engine/strategy/{base,risk_http}.py`, `infra/compose/compose.yaml`, `risk/e2e/`, tests, ADR-019, RISK_ENGINE_ARCHITECTURE, THREAT_MODEL (B-36).
- **Tests executed and results (VERIFIED, local):** risk suite 1,126 passed on PostgreSQL 16; engine tests 1,687 passed; `practice_run.py` with the real bot in the pinned Freqtrade: 79 checks passed, its entries need the approved test and the code hash its launcher found; `practice_refusals.py`: 29 of 29 cases passed on the final service code. An earlier run of it had failed in one case, a repeated request, because the case itself named no code; the case now names it and its check is unchanged; container tests: 101 of 118 passed, the 17 others need the exchange's public market list, which only CI reaches.
- **Security findings:** none new. A bot container that lies about its own hash is not detected (ADR-019); it still gets only what the service approves.
- **Known limitations:** no gate threshold is approved, so the production service still refuses every entry. The practice run stubs the rest of the gate; its strategy test is made up and says nothing about a strategy. Hashing the code takes 3 to 6 ms on Linux and is done once for each request; on a Windows computer the same folders are read through Docker, which can be much slower, and the bot waits only one second. **The hash time on Windows is NOT VERIFIED**: the practice test prints it from the bot's own container, and the risk service logs it. The approval row does not store the code hash.
- **Outstanding dependencies:** parts 1 and 2. The owner has answered question 4 (A83) and the pair rule (A84).
- **Next recommended task:** question 7, the market types.

## 2026-12-29 S4-28 (#426), ADR-019 question 3, part 2: the owner approves the test with the settings (Claude Code, cloud session)

- **Objective:** a passed strategy test counts only when the account's owner names it in an approval signed with the security key.
- **Implementation completed:** `POST /configs/{id}/approve` takes `tests` (at most three, id and hash); the database binds them in the same transaction. `GET /strategies` lists the tests of each configuration's settings. The Strategies page says for each pair what its test means and puts the passed ones in the confirmation.
- **Files changed:** `api/src/tradeapi/strategies/`, `web/src/features/strategy-approval/`, the API contract and types, tests, ADR-019, THREAT_MODEL (B-36).
- **Tests executed and results (VERIFIED, local):** API strategy and contract tests 23 passed on PostgreSQL 16; web suite passed; ruff, mypy, eslint, no-float clean. The browser suite is NOT VERIFIED here, it runs in CI.
- **Security findings:** none new. A test that does not count approves nothing and leaves an audit row.
- **Known limitations:** nothing reads the bound test yet, so no entry becomes possible (part 3: risk service). A passed test stands for the settings of its newest window (A83), and a pair passes only with the whole run (A84).
- **Outstanding dependencies:** part 1 (migration 0051).
- **Next recommended task:** part 3.

## 2026-12-29 S4-28 (#426), ADR-019 question 3, part 1: the record of a passed strategy test (Claude Code, cloud session)
- **Objective:** a strategy test can count for trading only through a record that nobody can type, and only when the owner's approval names it.
- **Implementation completed:** migration 0051 with `g2_records`, `config_g2_records`, the role `verdict_app` and the functions that write them; the command `python -m backtest.g2_record`; the login `verdict_login`.
- **Technical decisions:** the database function gets the stored report, checks its hash against the run and reads everything from it, so a verdict, an edge or a code hash cannot be typed. A later `fail` of the same strategy, candle size, pair and code ends a pass. The approval and its records are written in one transaction with one security-key assertion. The record holds a hash of the parameters, never a value.
- **Files changed:** `db/migrations/versions/0051_g2_records.py`, `db/roles.py`, `backtest/src/backtest/g2_record.py`, tests, ADR-019, DATABASE_ARCHITECTURE, RUNBOOK.
- **Tests executed (VERIFIED, cloud session):** the report of the real runner (only Freqtrade is a stand-in) becomes one record per pair. Refused: a changed report, another kind of run, a report that does not match its run or lacks something, every other role, a change of a record, an approval of other settings, another candle size, another pair, a failed or ended record, a wrong hash, another transaction, another account.
- **Security findings:** none.
- **Known limitations:** nothing calls the binding yet (part 2, the API and the page), and the risk service does not read the records yet (part 3), so the gate still refuses. A test that failed and was never recorded cannot end a pass. The settings of the newest window stand for the test (A83), and a pair needs the whole run to pass too (A84): the owner's choices of 29 Dec 2026.
- **Outstanding dependencies:** none. Critical (a migration, a new role, it feeds the gate): the independent review passed, and the owner approved the merge on 29 Dec 2026, 11:53 UTC, once every check is green.
- **Next recommended task:** part 2.

## 2026-12-29 S3-03 (#49), #424: the slippage calibration compares each trade with the right order book (Claude Code, cloud session)
- **Objective:** the slippage of the judged runs of #424 comes from the last order book at or before each recorded trade.
- **Implementation completed:** `backtest.calibrate` read the stored books without an order and took the last one read, which could be any earlier book. It now reads them in time order and finds the book by binary search. Trades are read as a stream, not all at once.
- **Technical decisions:** the fit, the medians, the minimum of 1,000 trades and the file format are unchanged. A calibration file made before this change must be made again.
- **Files changed:** `backtest/src/backtest/calibrate.py`, `backtest/tests/test_calibrate_db.py` (new).
- **Tests executed (VERIFIED, cloud session):** on PostgreSQL with made-up books: stored in order, newest first and mixed give the same result; two of these three fail on the old code. A trade at the exact time of a book uses that book; a trade before the first book is left out. All 623 backtest tests, ruff, mypy, the no-float check and Bandit pass.
- **Security findings:** none. Public market data; no dependency, migration or limit changed. `engine/strategy` is untouched, so the hash of the tested code stays the same.
- **Known limitations:** the time and memory on a real week of recorded data are NOT VERIFIED here.
- **Outstanding dependencies:** none. Critical (a financial calculation): the independent review passed, and the owner approved the merge on 29 Dec 2026, 15:21 UTC, once every check is green. No calibration is made before it is on `main`.
- **Next recommended task:** the calibration on the owner's computer.

## 2026-12-29 TD-31 Part B (#254): leaked passwords are refused (Claude Code, cloud session)
- **Objective:** nobody can choose a password that is on a public list of leaked ones, and a person who already uses one is told (A82).
- **Implementation completed:** a list of 46,296 entries as 8-byte hashes, inside the API; the check at the password change, the reset link, the invitation and the owner's command; migration 0048 (`sessions.password_leaked`); a notice on every page until the password is changed; the script that builds the list from its pinned source.
- **Technical decisions:** the list is asked last, after the password, the code, the link or the invitation was right, so its answer tells an outsider nothing. The refused request is rolled back whole, so the same link, invitation and code work with another password. Whether the password is on the list is kept with the session, not with the user, because the password is only known while somebody signs in. The API does not start with a missing or changed list.
- **Files changed:** `api/src/tradeapi/auth/leaked.py`, `leaked_passwords.bin` and its licence, `auth/routes.py`, `auth/sessions.py`, `admin/routes.py`, `admin/password_reset.py`, `bootstrap_owner.py`, `api/scripts/build_leaked_passwords.py`, `db/migrations/versions/0048_leaked_password_notice.py`, the shell, Settings and the two link pages, tests, the ticket, SECURITY_CONTROLS, THREAT_MODEL, DATABASE_ARCHITECTURE, the ASVS review, the tooling inventory, the decision register.
- **Tests executed (VERIFIED, cloud session, on the tree of PR #484):** database suite 1151 passed; API suite 2228 passed; web suite 1133 passed; the new browser test passed; lint, types and governance check clean.
- **Security findings:** none open. The database now says for each session whether its password is on the list; whoever can read the password hashes could find that out anyway.
- **Known limitations:** a list of this size cannot know every leaked password. A leaked password in use is not replaced by force, which ASVS 4.0.3 (2.1.7) asks for and 5.0 does not; the owner chose this.
- **Outstanding dependencies:** the independent review passed at `e9fe3e2`; the owner approved the merge on 29 Dec 2026 (11:52 UTC, on a decision card), once every check is green (critical: sign-in, a migration). 0048 follows the newest migration on `main`.
- **Next recommended task:** TD-31 Part C.

## 2026-12-29 S4-28 (#426), ADR-019 question 5: a strategy's losses since the owner's approval (Claude Code, cloud session)
- **Objective:** the permission gate's pause check gets its two inputs for a practice account.
- **Implementation completed:** `riskengine.losses` measures the loss as a share of the allocation and the losses in a row, both from the moment the approved version took effect. Migration 0050 keeps the lowest equity of each day.
- **Technical decisions:** the owner chose on 29 Dec 2026, 06:27 UTC, on a decision card ("Use all four"): losses count from the approval, and only a new approval ends a pause. So both values are the worst since the start and need no stored "paused" mark that could be cleared. The loss comes from the recorded equity, which holds open positions at the bid and all fees. A position of another strategy held since the start makes both unknown.
- **Files changed:** `risk/src/riskengine/losses.py`, `app.py`, the gate's docstring, migration 0050, `risk/e2e/`, tests, RISK_ENGINE_ARCHITECTURE, DATABASE_ARCHITECTURE.
- **Tests executed (VERIFIED, cloud session):** risk suite and database suite pass, with the service's own routes on PostgreSQL: an open loss, a price that comes back, a win after two losses, a new approval, the feed off at the start, another strategy, another account, a testnet account, each day since the start. Reading 180 days of equity value by value took 0.22 s; with the daily rows the read takes about 2 ms. The practice run passes with thresholds set for this check in the service that is not stubbed.
- **Security findings:** none. No service may write the new table.
- **Known limitations:** no threshold is approved (#64), so the check still refuses every entry. Two strategies approved for one account would block each other: as soon as one buys, the other's losses are unknown (TD-78, to settle before two are approved; a bot runs one today, ADR-018). A trade counts as finished only when nothing of the coin is held. Testnet accounts have no source yet (S4-24).
- **Outstanding dependencies:** none. Critical (risk engine, a migration): the independent review passed, and the owner approved the merge on 29 Dec 2026, 11:52 UTC, once every check is green.
- **Next recommended task:** the G2 record (ADR-019 questions 3 and 4) of #426.

## 2026-12-29 TD-75 (#462): the bot gives back an approval it will not use (Claude Code, cloud session)
- **Objective:** a pair is free at the bot's next try when its approval arrived too late or was dropped, and exposure never counts less than what the bot can still buy.
- **Implementation completed:** the bot's client forgets such an approval and reports its request at the start of the next loop, before the next entry is asked for. New route `POST /v1/practice/unused-approvals`, migration 0047 (`practice_unused_approvals`, one function, one trigger on two tables, and `practice_exposure` replaced). The service's books and the dashboard's exposure use the same condition.
- **Technical decisions:** the owner chose this on 29 Dec 2026, 06:27 UTC, on a decision card ("Yes, the bot reports it"). A report that arrives before its request leaves a refusal in its place, so the request can never be approved afterwards. An approval with an order or a fill is not given back. An order or a fill that arrives after all is booked, counted and halts the account at L2: refusing it would hide coins the bot holds. The halt check stays the last step before an order, and nothing is sent in the middle of an entry.
- **Files changed:** `engine/strategy/risk_http.py`, `base.py`, `guards.py`, `risk/src/riskengine/` (`practice.py`, `store.py`, `app.py`, `contracts.py`), migration 0047, `risk/e2e/` (one late answer planted), tests, ADR-017, RISK_ENGINE_ARCHITECTURE, DATABASE_ARCHITECTURE.
- **Tests executed (VERIFIED, cloud session):** on PostgreSQL with the bot's own client: a late answer, a dropped entry, a refusal by the last check, a report before its request, a lost and a repeated report, an order, a part fill and a fill before and after the report, two race tests, another account's request, a testnet account. The practice run passes with a late answer planted in it (78 checks): the pair was entered at the next try, not after 15 minutes. Database, risk, engine and API suites pass; the down migration gives the earlier shape back.
- **Security findings:** none. The new function works for the session's own practice account only, and a testnet account is refused.
- **Known limitations:** nothing is given back after a restart of the bot, or when Freqtrade fails to place an order that the bot had confirmed; the approval then counts for its 15 minutes, as before. Seventeen container tests need the exchange's public market list and did not run here; CI runs them.
- **Outstanding dependencies:** none. Critical (risk engine, order path, a migration): the independent review passed, and the owner approved the merge on 29 Dec 2026, 11:52 UTC, once every check is green.
- **Next recommended task:** #426, the four inputs the owner approved.

## 2026-12-29 S4-28 (#426), ADR-013: a strategy test records what the permission gate will need (Claude Code, cloud session)
- **Objective:** the judged walk-forward runs of #424 give a verdict per pair, the expected profit before costs and the exact code tested, so that no run has to be made a second time.
- **Implementation completed:** the backtest report (`s3-04/v5`) and the walk-forward report (`s3-05/v5`) hold a G1 and a G2 verdict per pair, with each criterion a pair did not meet. The walk-forward report also holds every out-of-sample trade with its result before costs, the plain average for the run and for each pair, and what was tested. `tradecore.strategycode` makes the hash; the risk service will use the same function later.
- **Technical decisions:** the owner chose the plain average on 29 Dec 2026, 06:27 UTC, on a decision card ("Use all four"). ADR-013 already asks for a verdict per pair; until now the runner gave one verdict for all pairs together. The criteria of G1 and G2 did not change; each pair needs its own 100 trades for G1. The reports show a pair's verdict on its own trades and one that also needs the whole run to pass. The second one counts: the owner chose it on 29 Dec 2026, 11:53 UTC, before any judged result (A84).
- **Files changed:** `backtest/src/backtest/pairs.py` (new), `walkforward.py`, `verdict.py`, `walkforward_run.py`, `g1.py`, `report.py`, `run.py`, `libs/tradecore/src/tradecore/strategycode.py`, tests, TESTING_STRATEGY, S3-16.
- **Tests executed (VERIFIED, cloud session):** backtest and tradecore suites pass. On the same made-up run, every number that the report held before is unchanged. Two pairs seen alone add up to the whole; with one pair, the pair is the whole run; higher costs leave the edge as it is.
- **Security findings:** none. Trades and averages go to the private research store only; the printed line names verdicts, criteria and window counts.
- **Known limitations:** nothing reads these values yet: the record that ties a result to an approved configuration comes next. Trades still open at the end of a window are not in the average; the report counts them per window. Which market types a result supports waits for the sideways rule (#223); the trades hold their times, so that can be worked out without a new run.
- **Outstanding dependencies:** critical (it feeds G2): the independent review passed, and the owner approved the merge on 29 Dec 2026, 11:52 UTC, once every check is green. It goes after #463.
- **Next recommended task:** the G2 record of #426.

## 2026-12-29 TD-76 (#463): a backtest passes over the one hour Binance never traded (Claude Web, cloud session)
- **Objective:** the 1h runs of #424 can cover the years G1 asks for, without a guessed price.
- **Implementation completed:** `backtest.halts` names the candles Binance does not have on 24 March 2023: one of 1 hour and 80 of 1 minute, for each of the three pairs, with the source. The loader passes over a gap only if it equals an entry exactly. The re-fill, the equity, the daily pause, the baseline and the walk-forward treat the hour as time without a trade, and both reports name it.
- **Technical decisions:** no entry fills in the hour or straight after it, and none is taken on the flat candle Freqtrade adds. A held position goes on at the first price afterwards, or at its stop if that is worse. The ATR behind the slippage counts only the minutes since the reopening; mixed with the flat minutes before it, the slippage would be too low. The regime averages use the candles that exist.
- **Files changed:** `backtest/src/backtest/{halts,candles,fills,minutes,daily_pause,report,run,walkforward,walkforward_run}.py`, `backtest/tests/{test_halts,test_fills}.py`, `engine/strategy/container_tests/test_missing_candle.py`, ADR-005, TESTING_STRATEGY, the tickets S3-04 and S3-16.
- **Tests executed (VERIFIED, cloud session):** `backtest/tests`, `ml` and `engine/tests` with a real database: 2,550 passed, 4 skipped (owner-only testnet tests). Two new tests inside the pinned Freqtrade pass. Real Binance candles of 20 to 27 March 2023 went through the pinned Freqtrade with a strategy that signals on every candle: no fill entered at 13:00 or 14:00 UTC. A run without the hour gives the same two reports as before, except the new line. Ruff, mypy, the no-float check and Bandit pass.
- **Security findings:** none. Public market data; no dependency, migration, workflow or limit changed.
- **Known limitations:** Binance stopped earlier than its missing candles show: from 11:28 UTC its minutes have no volume. A market order due at 12:00 UTC that day still cannot be charged (`no_data`), on 1h and on 4h candles, and the run is then not judged a pass. No judged run was made and no verdict exists.
- **Outstanding dependencies:** independent review and the owner's "merge N"; then both 1h runs on the owner's laptop.
- **Next recommended task:** TD-75 (#462), the approval the bot does not use.

## 2026-12-29 S4-10 (#68): a testnet case that forces a partial fill, written and not run (Claude Code, cloud session)
- **Objective:** the exit criterion of Phase 4 names a partial fill on the testnet, and no case forced one.
- **Implementation completed:** one more case in `engine/tests/test_testnet_orders.py`. It buys all that the best ask offers plus one smallest order, checks the partial fill and its trades, cancels the rest and checks that the filled part stays.
- **Technical decisions:** the whole order is worth at most three times `NOTIONAL` (36 USDT of testnet money), the largest order the file already had. When no partial fill happens the case skips with the reason; it never passes and never tries again. The logic stands apart from the network, so CI tests it.
- **Files changed:** `engine/tests/testnet_partial_fill.py`, `engine/tests/test_testnet_partial_fill.py`, `engine/tests/test_testnet_orders.py`, the S4-10 ticket, BACKLOG, this file. No code of the platform changed.
- **Tests executed (VERIFIED, cloud session):** the new file has 19 tests, all passed; `engine/tests` 1,701 passed and 5 skipped (the five cases that place testnet orders); lint, types, no-float and governance checks clean. Six planted faults (a full or missing fill accepted, a higher ceiling, three checks removed) each made a test fail.
- **Security findings:** none. The host allowlist, the key check and both environment guards are unchanged.
- **Known limitations:** **NOT RUN on the testnet.** The offer at the best ask may often be too large for the ceiling, and then the case skips.
- **Outstanding dependencies:** independent review; the owner's "merge N" (critical: it places testnet orders when the owner runs it). A run needs the owner's testnet key and written word. #68 stays open.
- **Next recommended task:** the documents PR for #299, #426, #425, #462 and #463.

## 2026-12-29 TD-67 Part B (#447): the owner changes the account's own risk limits on the Risk page (Claude Web, cloud session)
- **Objective:** an account's owner lowers their own limits, or goes back, with their security key, and knows beforehand what it does.
- **Implementation completed:** `POST .../risk-limits` with step-up `risk.limits.change`, and `.../risk-limits/{change}/cancel`. The Risk page shows the platform's maximum, the account's own value, the value in force and a change that waits, and has the form for the owner. A viewer reads only.
- **Technical decisions:** the warning of A76 stands in the confirmation, above the phrase and the key. It names today's loss or the present drawdown when the chosen limit is already passed, and says so when they are not known. The figures are read again just before. The Risk page and the Capital page now show the floor in use, not only the stored one, and none if the limits cannot be read. Zeros at the end of a value mean nothing. A refusal because of a halt is audited (`account.risk_limits.refused`).
- **Files changed:** `api/src/tradeapi/risk_read/{limits,routes,store,capital}.py`, step-up and audit lists, `web/src/features/risk/`, the confirmation dialog (a place for warnings), `web/src/lib/money.ts`, tests, four documents.
- **Tests executed (VERIFIED, cloud session):** API suite 2,058 passed and one failed, the list of step-up actions, which now names the new one (that file and every risk, role and contract test again: 1,121 passed); database suite 1,023 passed; risk suite 1,097 passed, with the floor compared with the risk service's; web suite 1,085 passed; accessibility and widths of every page 104 passed. The new browser test, the Risk, Capital and emergency-stop browser tests passed against a local backend with made-up users. Lint, types, build and the governance check clean. CI has not run yet (NOT VERIFIED). Run again on 29 Dec with everything up to #450 in: API suite 2,202, database suite 1,125, risk suite 1,097 and web suite 1,128 passed.
- **Security findings:** none. The route decides nothing itself: the database compares, keeps the time and writes the audit log.
- **Known limitations:** limits per account do not apply in backtests. No password-only way: without a security key the limits cannot be changed.
- **Outstanding dependencies:** none; Part A is on `main` (PR #477). The independent review passed; critical (risk limits, a route with the security key), and the owner approved the merge on 28 Dec 2026 (23:52 UTC, on a decision card), once every check is green, `risk-limits.keys.spec.ts` among them.
- **Next recommended task:** #450 and the exchange snapshot of #424 keep their place in the merge order.

## 2026-12-28 Runs on the owner's laptop: candles, login limit, practice test on Windows (#323, #324, #127, #335, #332, #41) (Claude Code, laptop session)
- **Objective:** the evidence that only the owner's computer can give, while the owner is away.
- **Implementation completed:** no code. Everything is in [2026-12-28-laptop-runs.md](evidence/laptop/2026-12-28-laptop-runs.md).
- **Files changed:** that file and this entry.
- **Tests executed (VERIFIED, laptop):** 15m and 4h downloaded for the three pairs; the second run inserted 0 rows in all six series. The login limit counts two addresses apart and ignores forged ones. Practice test on Windows: **NOT PASSED**, twice; in the second run 15 of 20 recovery cases passed. The refusals part then passed on its own, 23 of 23.
- **Results:** #323 criterion 1 is shown. #335 stays open. The 24-hour (#324, #41) and 72-hour (#332) runs are under way and prove nothing yet.
- **Security findings:** none.
- **Known limitations:** the laptop ran the long tests at the same time, with about 0.45 GB of memory free. The chart (#323 criterion 2) needs the owner's sign-in.
- **Outstanding dependencies:** the findings have tickets: the slow check for missing candles (#464, fixed), a late approval that keeps a pair refused for up to 15 minutes (#462, fixed after these runs) and the hour of 24 March 2023 that Binance never traded (#463). The declared backtests start earlier, so that the warm-up candles come first. The owner decided on 29 Dec 2026 that the two-address test counts for #127, which is closed.
- **Next recommended task:** repeat `practice-test --all` when the long runs are over and the normal stack is stopped.

## 2026-12-28 TD-67 Part A (#447): an account's own stricter risk limits, database and risk service (Claude Web, cloud session)
- **Objective:** an account's owner can lower their own risk per trade, daily loss and drawdown. 0.5%, 2% and 10% stay the most that is ever allowed.
- **Implementation completed:** migration 0045 (`account_risk_limits`, with a first row for every account, and the functions to read, choose and cancel). The risk service uses the lower of the platform's value and the account's for every decision, and reads the account's again under its lock before an approval. Limits that cannot be read refuse with `account_limits_unknown`. Daily loss and drawdown now come from `config/risk.toml` too, still refused above the approved ceilings; before, two constants with the same values were used.
- **Decision recorded:** A76, the owner's two answers of 28 Dec 2026: going back takes the security key and 24 hours; a limit that is already passed is accepted after a clear warning.
- **Technical decisions:** one looser value makes the whole change wait. A newer change replaces a waiting one. Times come from the database clock after the lock, so two changes at once are compared in order. A stricter drawdown is never written to the stored floor. Values have at most six decimals. Cancelling a waiting change needs no key: the values in force stay.
- **Files changed:** migration 0045, `risk/src/riskengine/{limits,pipeline,app,daily_loss,capital}.py`, `risk/e2e/practice_{app,refusals}.py`, the audit log's words in `api/`, one reason's words in `web/`, tests, six documents.
- **Tests executed (VERIFIED, cloud session):** risk suite 1,076 passed; API suite 1,973 passed; database suite 999 passed and one failed, the list of tables with row-level security, which now names the new table (that file again: 224 passed). In the practice run a stricter risk per trade makes the approved size smaller, and a stricter daily loss and a stricter drawdown each refuse an entry that the platform's values allow; each of the three fails when its check is switched off. The whole refusals run passes: 14 cases, and all 15 switched-off checks are noticed (7 minutes). Run again on 29 Dec with #446 to #450 in: API suite 2,158 passed; risk, backtest, engine and library suites 4,588 passed; database suite 1,123 passed and two failed, because a new test of #448 could not clean up its account while the new table still named it; its clean-up now removes that row, and the file passes. The check of the daily loss now goes through the shared rule of #451.
- **Security findings:** none. No role writes the table; only the account's owner changes it, through one function that also writes the audit log.
- **Known limitations:** nobody can change the limits yet: the route and the page are Part B, so until then every account keeps the platform's values. Backtests use the platform's values.
- **Outstanding dependencies:** none. Migration 0045 keeps its file name and follows 0046, because #450 merged first. The independent review passed; critical (risk limits, a migration), and the owner approved the merge on 28 Dec 2026 (23:52 UTC, on a decision card), once every check is green.
- **Next recommended task:** Part B, the route with the security key and the risk page.

## 2026-12-29 TD-74 (#464): the check for missing candles is fast on a long history (Claude Web, cloud session)
- **Objective:** the candle service checks years of stored candles in seconds. On the owner's laptop its first pass took 75 minutes.
- **Implementation completed:** `find_gaps` reads the stored candles of a series once and compares neighbours, instead of joining them to a list of every expected candle.
- **Files changed:** `engine/downloader/store.py`, its two test files, the ticket, BACKLOG and this entry.
- **Technical decisions:** no planner setting and no index. A timeframe of one day is 24 hours whatever the session's time zone. The health check is unchanged: during a first pass the candles are not current, and the start period of ten minutes covers it.
- **Tests executed and results (VERIFIED, cloud session):** the same gaps as the old check on 240 random series of all six timeframes, with gaps at both edges, empty series and rows off the grid. On five years over some 60 chunks the plan has no join and reads each chunk once. Five years of 5m candles: 0.3 s; the old check, forced to look candles up one by one as on the laptop, was stopped after 70 s. Five years of 1m candles: 1.3 s.
- **Security findings:** none.
- **Known limitations:** the time on the owner's laptop is NOT VERIFIED.
- **Outstanding dependencies:** none. The review passed; the owner approved the merge on 29 Dec 2026 (06:27 UTC, on a decision card) once every check is green.
- **Next recommended task:** the 1m history on the laptop after the 24-hour test (#324).

## 2026-12-29 TD-77 (#475): an old halt banner no longer stays on screen (Claude Code, cloud session)
- **Objective:** the dashboard shows one halt banner, and it always says what the backend says now.
- **Implementation completed:** in the shell the halt banner and the page had the same React key inside `<main>`; each now has its own, still with the account in it. A person could see the banner twice, and an old "Account: HALTED" after the halt was lifted, until a reload.
- **Technical decisions:** the failing test on PR #474 (`shell.spec.ts:32`) was right, so it is unchanged. The new test uses made-up answers, because the seeded backend's halt cannot be lifted in the middle of a test.
- **Files changed:** `web/src/features/shell/ShellClient.tsx`, `web/e2e/matrix/halt-banner.spec.ts`, the ticket, the backlog.
- **Tests executed (VERIFIED, cloud session, production build):** the new test failed 10 of 10 times without the change and passed 10 of 10 with it; two banners in 9 of 14 page changes before, 0 of 14 after. Web suite 1091 passed; lint, types and governance check clean.
- **Security findings:** none. In the runs a real halt was always shown, and the backend enforces it without this banner.
- **Known limitations:** the seeded browser tests and the page pictures run only in CI.
- **Outstanding dependencies:** none. The independent review passed at `1904c56`; the owner's "merge N".
- **Next recommended task:** #447 Parts A and B, then #464, once the owner has decided on them.

## 2026-12-28 TD-70 (#450): a way back in after losing the authenticator app (Claude Code, cloud session)
- **Objective:** a person without their authenticator app gets a new one, and keeps their account, after the platform owner has checked who they are.
- **Implementation completed:** the platform owner makes a one-time link with their security key; the person gives their password, confirms with their own security key if they have one, and types a code from the new app. Migration 0046 (`authenticator_resets`, `login_link_uses`, `totp_secrets.replaced_at`, eight functions for `api_app`), three routes, the page, a button on Users and invitations, a line at the sign-in code step, and a notice at the first sign-in afterwards and on Settings.
- **Technical decisions:** A77 holds the owner's two answers. The ticket says two routes; there are three, because showing the secret and confirming it are separate calls. The challenge for the person's key is kept in the link's row, not in `webauthn_challenges`, so it cannot be used anywhere else. The key rule is also enforced by the database, when the secret is prepared, read and put in place, so a key registered in between is needed too. The ticket says the last used time step is cleared; it is set to the step of the code that confirmed the new app, so that code is not good a second time. The link opens `/reset`, told apart by the name of its token, so the sign-in gate is unchanged. Wrong passwords, keys, codes and emails all count towards the five tries.
- **Files changed:** `db/migrations/versions/0046_lost_authenticator.py`, `api/src/tradeapi/admin/authenticator_reset.py`, `api/src/tradeapi/auth/authenticator_links.py`, `api/src/tradeapi/owner/stepup.py` (the key check is shared; its rules are unchanged), `password_reset.py`, the session answer, `web/src/features/lost-authenticator/`, Users, sign-in, shell and Settings, tests, SECURITY_CONTROLS, THREAT_MODEL, RUNBOOK, RUN_IN_BROWSER, DATABASE_ARCHITECTURE, the decision register.
- **Tests executed (VERIFIED, cloud session):** API suite 2141 passed, database suite 1057, risk suite 1010, web suite 1082; lint, types, build and governance check clean. Among them, with a software key that signs for real: foreign, revoked, tampered, replayed, expired and other-site answers, and a step-up challenge used here; nine refusals, each byte for byte the same after one password check; the fifth wrong try; the old app after the change; the confirming code twice; two uses at once and a password link made at the same moment; 24 hours less and plus one second; the down migration. The new pages pass the accessibility checks (both themes, keyboard, 320 to 1440 px).
- **Security findings:** none open. A login **without** a security key is given to whoever has both the link and the password; only the platform owner's check of the person stands in between (THREAT_MODEL B-32, RUNBOOK 8.2).
- **Known limitations:** the browser test with a real sign-in (`lost-authenticator.keys.spec.ts`) runs only in CI and has NOT run yet. A person who lost the security key as well needs the command on the owner's computer first. Someone who still has the old app cannot change to a new phone by themselves (not in this ticket).
- **Outstanding dependencies:** none on `main`; 0046 follows 0044, and 0045 (#447) will follow 0046. The independent review passed; critical (sign-in, a migration), and the owner approved the merge on 28 Dec 2026 (19:38 UTC, on a decision card), once the browser test is green.
- **Next recommended task:** a small ticket for changing the authenticator while the old one still works.

## 2026-12-28 TD-73 Part B (#453): the security scan reads every folder of ours (Claude Code, cloud session)
- **Objective:** Bandit in CI reads all our Python code outside the tests, and also `tests/chaos`, whose programs start and stop containers.
- **Implementation completed:** `tests/chaos`, `risk/e2e`, `db`, `.github/zap` and `spikes` are added to the Bandit step. The 11 points it reported there are judged: ten in `risk/e2e` are marked in the code with their rule and reason, and one is in a baseline file.
- **Technical decisions:** no rule is skipped and no level is lowered. The point in migration 0009 (an `assert` that only a downgrade reaches) cannot carry a mark, because a test keeps every merged migration unchanged. The baseline names that one rule in that one file; any other rule there, and the same rule elsewhere, still fails the step.
- **Files changed:** `.github/workflows/ci.yml`, `.github/bandit-baseline.json`, `risk/e2e/` (comments, and two lines split), CI_CD_STRATEGY, this file.
- **Tests executed (VERIFIED, local):** the exact CI command passes. On a copy, an `assert` added to migration 0010 and an unsafe call added to 0009 each made it fail. Lint, format and types pass.
- **Security findings:** none of the 11 points is a weakness: fixed commands without a shell, a fixed address on the same machine, and a folder inside a container.
- **Known limitations:** the practice programs were not run again for the two split lines; CI runs them.
- **Outstanding dependencies:** none on `main`. The review passed; the owner approved the merge on 28 Dec 2026 (18:59 UTC, on a decision card) once every check is green. Part A (documents) is separate.
- **Next recommended task:** Part A of TD-73.

## 2026-12-28 TD-68 (#448): a screen to give and take back read-only access (Claude Code, cloud session)
- **Objective:** an account owner can let another person look at their account, see who may, and end it, without calling the API by hand.
- **Implementation completed:** the page **Settings > Read-only access**; `GET /api/v1/accounts/{id}/viewers`; ending access by the line's id; migration 0043 (`viewer_access`, three functions, a trigger).
- **Technical decisions:** the ticket asks for "who has access now". The owner decided on 8 Dec 2026 that a grant never tells whether an address has a login, and a list of memberships would tell exactly that. **The 8 Dec decision wins:** the list is the account owner's own record of the addresses they gave access to, the same with and without a login, and the page says so. An erased person's line stays, without the address: a line that vanished would also tell. Memberships from before get a line without an address, which a new grant never changes. `api_app` can no longer give access without a line. Giving and ending wait for each other, one account at a time, so no access is left without a line.
- **Files changed:** `db/migrations/versions/0043_viewer_access.py`, `api/src/tradeapi/admin/`, `api/src/tradeapi/auth/pii.py`, `web/src/features/settings/`, the page `/read-only-access`, the step-up list, tests, DATABASE_ARCHITECTURE, SYSTEM_ARCHITECTURE, SECURITY_CONTROLS, THREAT_MODEL, RUNBOOK, DESIGN_SYSTEM.
- **Tests executed (VERIFIED, cloud session):** database suite 1020 passed, API suite 2058 passed, risk suite 1010 passed, web suite 1069 passed. Among them: given, twice, ended by line and by address, unknown address, own address, disabled login, erased person, a login made later, access from before the migration, another account for reading, giving and ending, a viewer refused, direct table access, the down migration, 0040 frozen, and every route called as a viewer (RBAC matrix). A viewer whose access ended is refused on the next request. The page and Settings pass the accessibility checks (both themes, keyboard, 320 to 1440 px). Lint, types and build clean.
- **Security findings:** one fixed. Ending access by address did nothing while the login was disabled, so the access came back when the login was enabled again; it now ends in that case too. The independent review found a race between giving and ending the same line; both now take one lock per account, tested with two connections.
- **Known limitations:** the account owner can still learn that somebody had a login if a line loses its address after an erasure. Ending a line also removes an older line without an address when both are the same person, so the account owner can learn that the two belong together: ending must really end. An address without a login stays on the list until the account owner ends it. The browser test with a real key runs only in CI.
- **Outstanding dependencies:** none on `main`. The independent review passed; critical (access rights, a migration with row-level security), and the owner approved the merge on 28 Dec 2026 (18:59 UTC, on a decision card).
- **Next recommended task:** none in this lane without a new READY ticket.

## 2026-12-28 TD-64 (#454): the platform owner sees and clears every halt (Claude Code, cloud session)
- **Objective:** the only person who can clear a halt sees what is halted, for the platform and every account, on the page where they clear it.
- **Implementation completed:** migration 0042 (`platform_halts`, read only); `GET /api/v1/halt/all`, for the platform owner in the admin view; the admin view of `/emergency-stop` lists every halt, the halted ones first, with a Clear button for each. After a stop or a clear the list is read again and compared, and after an account is cleared the page says whether the platform is still halted.
- **Technical decisions:** account names are stored encrypted, so the function returns them as stored and the API opens them; a name that does not open is left out and logged, because it must not hide a halt. A missing halt row reads as unknown. The read has no request limit of its own, so that it never uses up the requests a stop needs. The stop comes first on the page. The choice to clear lists only what is halted or unknown.
- **Files changed:** `db/migrations/versions/0042_platform_halts.py`, `api/src/tradeapi/halt/`, `api/openapi.json`, `web/src/features/emergency-stop/`, `web/src/api/`, tests, documents. The stop and clear endpoints are unchanged.
- **Tests executed (VERIFIED, local):** database suite 966 passed; API suite 1,990 passed; web 1,038 passed, lint, types and build. New: the function is refused to a platform admin, to an account owner, to someone who names the owner, and to every other database role; the scope is restored and the policies on `halt_state` are unchanged; a failing read is an error; a missing row is unknown. In Chromium, with real sign-in and signatures, the owner saw and cleared the halt of another person, and the page said that the platform was still halted. Accessibility checks of both views passed (axe in both themes, keyboard, no sideways scrolling at 320 px). The independent review found that the clear form stayed on the page when nothing was halted; a new browser test failed on that and passes with the fix. This page has no stored pictures.
- **Security findings:** none.
- **Known limitations:** the page cannot stop another person's account (out of scope). NOT VERIFIED with a physical key.
- **Outstanding dependencies:** none. The review passed; the owner approved the merge on 28 Dec 2026 (18:59 UTC, on a decision card) once every check is green.
- **Next recommended task:** TD-67 (#447), once the owner has chosen.

## 2026-12-28 TD-66 (#446): the System Health page says whether market data is current (Claude Code, cloud session)
- **Objective:** the owner sees for each pair and candle size when it was last complete, and what was missed.
- **Implementation completed:** `GET /api/v1/system/market-data` (signed in) and a "Market data" part on the System Health page: 18 candle series and 6 order book and trade series, each with a state, the last complete time and the gaps still open.
- **Technical decisions:** late means 5 minutes, as in `afrikafx status`; both services write at least once a minute. A service that completed nothing in that time is "not running", with a sentence that it may be off, stopped or cut off from the exchange, because the database cannot tell these apart. A series that never had a row is "never complete". The page says what each service is for: practice entries need the candles, because the permission gate measures volatility from them (#426); the recorder is for research only. Only the database's clock is used, and a time in the future is not current. A gap that was filled is not counted. No migration and no new database right: 0038 already lets the API read both tables.
- **Files changed:** `api/src/tradeapi/system/market_data.py`, `web/src/features/system/`, the client, made-up answers, tests, SYSTEM_ARCHITECTURE, THREAT_MODEL, RUNBOOK, RUN_IN_BROWSER, DESIGN_SYSTEM.
- **Tests executed (VERIFIED, cloud session):** API suite 2034 passed; current, late, never filled, off, stopped, a time in the future, open and filled gaps, database down (503) and no session (401) against a real database; web suite 1057 passed; the page in the accessibility checks (both themes, keyboard, 320 to 1440 px). Lint, types and build clean. The browser test against the seeded backend runs only in CI.
- **Security findings:** none. Public market data; no host, address or account in the answer.
- **Known limitations:** not yet seen with the two services running for a day; that needs the owner's computer (#324). A series that stops while its service goes on is shown as late after 5 minutes, not at once. When Binance asks for silence (#445), the page shows the service as not running, perhaps cut off from the exchange; `afrikafx status` names the silence and how long it lasts.
- **Outstanding dependencies:** none on `main`. The review passed; the owner approved the merge on 28 Dec 2026 (18:59 UTC, on a decision card).
- **Next recommended task:** TD-68 (#448), the read-only access screen.

## 2026-12-28 TD-65 (#445): the market-data services keep the silence Binance asks for (Claude Web, cloud session)
- **Objective:** when Binance answers "too many requests", the candle service, the recorder and the practice feed are all silent for the time it names.
- **Implementation completed:** the candle service reads `market_rounds.quiet_until` before every request and asks for nothing until then; on its own 429 or 418 it stores the end there. The recorder does the same before each order book request: the trades go on, and the books start again afterwards with the hole recorded as a gap. Migration 0041; a line in `status`; the operations and database documents.
- **Technical decisions:** the service gets no right to change the table. The function `market_silence` moves the end later, never earlier, by three days at most (the longest ban Binance documents). It waits in steps of one hour at most and then reads the end again. If the end cannot be read, nothing is asked. If it cannot be stored, this service still waits.
- **Tests executed:** see the pull request for the counts. New, on a real database: a stored silence across restarts, one that begins in the middle of a round and the repair afterwards without a missing candle, 429 on the time and on the candles, a shorter, negative, empty and huge wait, an end that is unreadable or not there, and the exact rights. The recorder: no order book request during a silence over two connections and two processes, its own 429 stored for the others, also when the connection ends meanwhile, and the trades complete throughout.
- **Security findings:** none. No key, no new dependency, no new host.
- **Known limitations:** the bot asks through Freqtrade and does not read the silence (outside this ticket). A real 429 from Binance was not provoked: NOT VERIFIED.
- **Outstanding dependencies:** none; the owner approved the merge on 28 Dec 2026 (18:59 UTC) once every check is green.
- **Next recommended task:** the 24-hour market data run on the owner's computer (#324).

## 2026-12-28 Development work that had no issue: nine tickets filed (Claude Web, cloud session)
- **Objective:** answer the owner's question whether anything is missing beside the 83 open issues.
- **Implementation completed:** the open issues were compared with the code, the ticket files, the registers' "known limitations", the ADRs and the requirements. Nine gaps had no issue; they are TD-65 to TD-73 (#445 to #453). A tenth, TD-64, was specified in PR #442 and is now #454.
- **Files changed:** nine ticket files, the state of TD-64, BACKLOG and this entry.
- **Tests executed and results:** `test_publish_issues.py` and the governance check pass (VERIFIED). Each gap was checked in the code at `9323824`.
- **Security findings:** none new.
- **Known limitations:** `publish_issues.py --apply` calls `gh issue create`, which a cloud session refuses, so the issues were created with the REST call. New candidate strategies are not filed: they are needed only if the four declared runs of #424 all fail.
- **Outstanding dependencies:** Claude Web marked TD-64, TD-69, TD-71 and TD-73 READY; the others are SPEC. TD-67 and TD-70 need the owner's word first.
- **Next recommended task:** TD-71, before the declared runs of #424 are judged.

## 2026-12-28 S5-03 (#76): labels that follow the backtest's own fills and costs (Claude Web, cloud session)
- **Objective:** say for each past signal whether its target, its stop or the time limit came first, after costs, and keep training data apart from test data.
- **Implementation completed:** `ml/src/ml/labels.py`: `triple_barrier` and `divide` (purge and embargo). Research only, as S5-02 (A75).
- **Technical decisions:** the trade is filled by `backtest.fills.simulate`, not by a copy of its rules. A target that does not pay its costs is 0, not +1. A window that is not complete gives no label even when a barrier was already touched. The embargo counts from the moment the last test label is known.
- **Files changed:** `ml/src/ml/labels.py`, `ml/tests/test_labels.py` and the documents.
- **Tests executed and results:** 259 tests in `ml/tests`, coverage 100% (VERIFIED locally; CI in the pull request). 400 made-up markets agree with the rules written a second time.
- **Security findings:** none. No third-party package, no key, no network.
- **Known limitations:** made-up prices only. The trend strategy has no fixed target (S3-16), so the target to train it with is open for S5-04.
- **Outstanding dependencies:** #74 for every later step.
- **Next recommended task:** none in Phase 5 before a strategy passes G2.

## 2026-12-28 S5-02 (#75): features that know nothing from after their moment (Claude Web, cloud session)
- **Objective:** the features a later signal filter may use, computed only from data available at the decision, and proof of it.
- **Implementation completed:** the package `ml/` with 17 features from closed candles and order books, a hash of exactly what was computed, and a scaler that learns from the training window only. Research only: no model, no service imports it, no image holds it (A75).
- **Technical decisions:** a feature receives a view of its moment and never the history, so looking ahead is not possible by accident. All windows have a fixed length, so a value does not depend on how much history was handed in. The average true range is the gate's own code.
- **Files changed:** `ml/`, `pyproject.toml`, `uv.lock` (our own package only), `ci.yml`, `.pre-commit-config.yaml`, one line in five Dockerfiles, the two tickets and the documents they name.
- **Tests executed and results:** 228 tests in `ml/tests`, coverage 100% (VERIFIED locally; CI in the pull request). The lookahead check also catches two features that peek on purpose.
- **Security findings:** none. No third-party package, no key, no network.
- **Known limitations:** tested on made-up prices only (A75). There is no recorded order book from before the recorder ran, so the two book features are unavailable for older history. Whether any feature is useful is NOT VERIFIED and not claimed. Labels are S5-03.
- **Outstanding dependencies:** S5-01 (#74) still needs a strategy with a G2 pass; training and any use in trading stay closed.
- **Next recommended task:** S5-03 (#76), the labels.



## 2026-12-27 S4-13 Part C (#71): the Capital page, read only (Claude Code, cloud session)
- **Objective:** the owner sees what the account started with, what is free and what is tied up, and its ledger, without a figure that nobody recorded.
- **Implementation completed:** `GET .../capital` and `GET .../capital/postings`; the Capital Management page, which replaces the last PLANNED item of the menu; migration 0040.
- **Technical decisions:** capital, equity and exposure come from the same read as the Risk page, so the two cannot disagree. Cash, holdings and waiting entries come from one statement, so a fill is never in one and missing in another. Free is the cash less what approved entries may still take, with the 0.1% fee the books charge; it is unavailable, never negative. A ledger without rows is "unknown", because nothing writes postings for practice trades yet (#327).
- **Files changed:** `db/migrations/versions/0040_capital_reads.py`, `api/src/tradeapi/risk_read/`, `web/src/features/capital/`, the menu, the reads, tests, DATABASE_ARCHITECTURE, SYSTEM_ARCHITECTURE, SECURITY_CONTROLS, DESIGN_SYSTEM, ticket, backlog.
- **Tests executed (VERIFIED, cloud session):** API suite 2015 passed; database suite 979 passed, among them another account, a session without an account, the other roles, rows of one moment, the row limit, the down migration and the frozen 0039; the cash and the fee compared with the risk service's own; risk suite 1010 passed; web suite 1045 passed; the page in the accessibility checks (both themes, keyboard, 320 to 1440 px). 80 reference pictures retaken: they differ from before only in the menu, where Capital Management is now a link. Lint, types and build clean. The browser test against the seeded backend runs in CI only (NOT VERIFIED yet).
- **Security findings:** none open. 0040 adds functions that read across row-level security (critical): own account only, also refused without an account in the session; no other role may call them; `api_app` still has no right on the two tables.
- **Known limitations:** no posting exists yet for any account, so the ledger table is shown with made-up answers in tests only. Testnet accounts have no books to show (S4-24). The split ratio (O1) stays undecided: no figure, form or instruction.
- **Outstanding dependencies:** independent review. The owner approved the merge on 28 Dec 2026 (17:49 UTC, on a decision card), if the review finds no blocker and every check is green.
- **Next recommended task:** postings for practice trades (#327), which would fill this ledger.

## 2026-12-27 S7-09 Part C (#335): the practice trade test on the owner's Windows computer, with one command (Claude Code, cloud session)
- **Objective:** the owner starts the whole practice run on Windows with one command and gets a plain result to hand back.
- **Implementation completed:** `.\afrikafx.cmd practice-test` (`--all`, `--only`, `--clean`). The programs need Linux, so they run in a container of their own, beside a throwaway database and the pinned bot. The three share one inner network and nothing else. The command refuses when Docker is off, less than 10 GB is free, or another run exists; waits when a part would cross 00:00 UTC; writes a result file with pass or fail and the time per part; and removes everything, also after a failure or Ctrl+C. CI job `practice-failures` now uses the same command, and also runs the normal part.
- **Files changed:** `scripts/{afrikafx,afrikafx_practice}.py`, `risk/e2e/` (four programs, a new Dockerfile), `engine/tests/test_practice_tool.py`, `risk/tests/test_practice_cases.py`, `.github/workflows/ci.yml`, `pyproject.toml` (type check list), `.gitignore`, five documents. No product code.
- **Technical decisions:** no Docker socket in the container. A program asks the tool in fixed words (create, start, stop, restart, kill, logs, remove; bot or database), and the tool finds the container by the id Docker gave it. The bot's `docker run` is written once (`practice_bot.py`) and used by both ways to start it. The new Dockerfile is built and scanned by the `images` job like the others.
- **Tests executed (VERIFIED, cloud session):** the command itself, on Linux. Normal part: 65 checks, all passed (7 min 56 s). Refusals: all 23 cases (5 min 59 s). Recovery: the first run failed 1 of 20 cases and stopped there (16 passed, 3 not run), the fixed one passed 20 of 20. The failure was the test's, not the bot's: with the database gone the bot cancelled its waiting entry, as it must when it cannot read the halt (S4-22), a moment before the test moved the price. Both now happen between two rounds of the bot. A failure, one and two Ctrl+C, and a killed command followed by `--clean` left no container, volume or image. `engine/tests/test_practice_tool.py`: all passed. Ruff, mypy, governance clean.
- **Security checks:** before each part no interface but the inner one may be up, no route may leave it, and an outside connection must fail; otherwise nothing runs, and the result file names what was found. Placeholder tunnels that are down, which Docker Desktop's kernel is said to add, do not count (INFERRED; tested with made-up lists). The same check fails on a computer with a network (tested). Keys are throwaway and never on a command line, in the output or in the result file. Bandit clean.
- **For the reviewer:** the test that nothing in use names the practice programs now expects one exact exception, the new `scripts/afrikafx_practice.py`.
- **Security findings:** none in the product. The first version compared the text of Docker commands, and its own tests got past it with `--privileged` and a second `--network`. It was replaced by the fixed words before the pull request.
- **Known limitations:** seen on Windows: NOT VERIFIED until the owner has run it; Windows CI tests the tool without containers. Closing the window instead of Ctrl+C leaves containers behind, which `--clean` removes. The comparison with the dashboard's screens stays in CI only (`practice-e2e`).
- **Outstanding dependencies:** independent review; the owner's "merge N" (critical: CI workflow); the owner's run on Windows. #335 stays open for that and the testnet cases.
- **Next recommended task:** the owner runs `.\afrikafx.cmd practice-test --all` and hands back the result file.
## 2026-12-27 S4-28 step 2 (#426): the permission gate measures the market (Claude Web, cloud session)
- **Objective:** real values for every gate input whose source ADR-019 settles without an open question: volatility, spread, depth, data age and exchange health.
- **Implementation completed:** `riskengine/market.py` measures them for practice accounts at the decision; the practice feed asks for order books and the pairs' status once for all accounts (`engine/practicefeed/market.py`); migration 0039; the research's average true range moved to `tradecore.volatility`, so both use the same code. `create_app` takes the gate's thresholds; the production service passes none, so **every entry is still refused**.
- **Technical decisions:** one database row decides whose turn it is to ask and keeps the exchange's request for silence across restarts, which the ADR did not name as a table. A failed round stores that it failed and no book, so nothing old stands in.
- **Tests executed:** see the pull request for the counts. New: the order book by hand, candles with a hole, too few, late or from the future, stale and future rounds and prices, malformed books, one missing answer, a pair that stopped trading, five feeds at once, 429 on each request, and the exact database rights.
- **Results:** VERIFIED in the practice end-to-end run: a service with nothing stubbed accepts the running feed's data, and refuses `exchange_unhealthy` while the pair does not trade. VERIFIED once against Binance's public host: 1,000 levels a side for all three pairs.
- **An end-to-end test that failed by chance (cause VERIFIED):** the ETH stop of the practice run was sometimes beaten by a market sale, when the price fell between the bot's look at its stop and at the price. Both are safe. The price now falls together with the look at the stop, and the run checks that a stop sold ETH.
- **Security findings:** none. No key, no new dependency, no new host.
- **Known limitations:** no candles are stored in the end-to-end run, so volatility is shown by database tests only. The peak request use of a full day (ADR-019) is recorded but NOT VERIFIED until a day has run on the owner's computer. The bot and the candle service do not read the silence Binance asked for, so they still ask during it; a small ticket for the candle service would close half of that.
- **Outstanding dependencies:** the owner's "merge N"; the owner's answers in ADR-019; #64; #223.
- **Next recommended task:** the owner's answers to questions 3 to 5, then the G2 record and the pause.




## 2026-12-27 S3-11 Part B, browser case (#57): the backtest pages in a real browser (Claude Code, cloud session)
- **Objective:** the case that waited for #181: the backtest list and one report, from the database through the API to the page.
- **Implementation completed:** `web/e2e/backtests.spec.ts`. The platform owner opens the list and the report, and sees the simulated label, "fail (provisional)" with its reason (#223), each criterion, and two missing values, the report body and the charts as unavailable. An ordinary account is refused, on the page and by the API.
- **Technical decisions:** the CI seed stores one run, because pages with made-up answers are already covered by the `matrix` pictures. Every value in it is made up and its name is `sample_not_a_result` (A32). The seed still refuses to run outside GitHub Actions. The page has no "sample" label of its own: the name says it, beside the SIMULATED label.
- **Files changed:** `.github/scripts/e2e_seed.py`, `web/e2e/backtests.spec.ts`, `engine/tests/test_e2e_seed_ci_only.py`, BROWSER_TESTS, the S3-11 ticket (B1 and C2 were merged but still shown as READY), BACKLOG, this file.
- **Tests executed (VERIFIED, cloud session):** the sample run was stored in a throwaway database with every migration, and read with the API's own query and answer. The page checks of both new tests passed in Chromium on that answer. The seed's 34 tests, Ruff, mypy, types and ESLint passed. The sign-in steps, the API's refusal and Firefox: CI only.
- **Security findings:** none. No product code changed.
- **Known limitations:** no real result is shown anywhere. The API serves no report body or chart.
- **Outstanding dependencies:** independent review and the owner's "merge N". #57 stays open for the Phase 3 gate report, which needs real G1 and G2 runs.
- **Next recommended task:** #432, the recovery and refusal tests.


## 2026-12-27 S4-28 step 1 (#426): one source per input of the permission gate (Claude Web, cloud session)
- **Objective:** settle where each input of the gate comes from and how old it may be, before any code.
- **Implementation completed:** ADR-019 (Provisional), its rows in the ADR index and the decision register (P18), and a line in the owner decision queue. Documents only: no code, threshold or migration.
- **Findings (VERIFIED on `969e72f`):** a stored G2 result cannot be matched with an approved configuration today, because its hash covers the test run's settings; the gate runs before sizing, so depth has no order size yet; a recorded practice sale names no strategy.
- **Tests executed:** the governance check passes.
- **Security findings:** none. **Known limitations:** eight questions stay open for the owner, and each unanswered one keeps its input unavailable.
- **Outstanding dependencies:** the owner's "merge N"; #64 (values), #223 (regime rule), #324 (complete candles).
- **Next recommended task:** the owner's answers to questions 3 to 7, then S4-28 step 2.

## 2026-12-27 S6-12 (#302): the alerts on the dashboard (Claude Code, cloud session)
- **Objective:** whoever looks at the dashboard sees what is wrong with the practice account, and an empty list is never false comfort.
- **Implementation completed:** `GET .../alerts/history` (paged) and `GET .../alerts/count`; the Notifications page (what is wrong now, the earlier alerts, "Mark as seen" for the account owner) and a bell with the number in the top bar of the account view.
- **Technical decisions:** the bell's count is outside the 20-a-minute limit that sign-in shares, because every open page reads it once a minute; it needs a live session like every read. Alerts about the computer (backup, disk, memory) are served to the platform owner only. No migration, grant or policy changed.
- **Files changed:** `api/src/tradeapi/alerts/routes.py`, `api/src/tradeapi/app.py`, `web/src/features/{notifications,shell}/`, `web/src/api/`, tests, reference pictures, MONITORING_AND_ALERTING, SYSTEM_ARCHITECTURE, DESIGN_SYSTEM, ticket, backlog.
- **Tests executed (VERIFIED, cloud session):** API alerts 12 passed (995 with the role and route tests), among them another account's id, paging and no channel word in any answer; web suite 970 passed; the page in the accessibility checks (both themes, keyboard, 320 px), and a mark that is sent once, moves the bell and keeps the focus; all 127 page checks passed in the pinned image. Lint, types and build clean.
- **Security findings:** Semgrep refused three statements that were put together from fixed parts (first CI run); they are whole literals now. No recipient, chat id or token is stored in `alerts` or served; the outside channel stays off.
- **Known limitations:** the page does not say who marked an alert: the API's database role may not read that column, and only the account's owner can mark. Practice accounts only.
- **Outstanding dependencies:** independent review and the owner's "merge N".
- **Next recommended task:** the owner's alert drill (#334), which now shows on this page.

## 2026-12-28 S3-16 (#424): the exchange's order rules of 28 December for the judged runs (Claude Web, cloud session)
- **Objective:** the judged runs use the order rules a strategy would trade with now.
- **Implementation completed:** a new snapshot of Binance's public `exchangeInfo` for the three pairs, now the default of both runners. Both reports name the snapshot and each pair's price step, and list the rules of past days as not simulated.
- **Technical decisions:** Binance changed BNB/USDT's price step from 0.01 to 0.1 since 9 Dec 2026; the only other difference is the largest market order, which changes daily and is not read. One snapshot covers the whole period. The older file stays for older reports. No declaration of #424 names a file, so none had to change.
- **Files changed:** `backtest/markets/`, `backtest/src/backtest/{freqtrade_job,report,run,walkforward_run}.py`, two tests, TESTING_STRATEGY, the ticket S3-16.
- **Tests executed (VERIFIED, cloud session):** backtest suite 558 passed (2 database modules run in CI). Ruff, mypy, no-float and governance clean.
- **Security findings:** none. The file holds public market data; no dependency, limit or workflow changed.
- **Known limitations:** past BNB prices are rounded more coarsely than the exchange did then, which weighs more where BNB was cheap. No judged run was made.
- **Outstanding dependencies:** independent review and the owner's "merge N"; #451 first.
- **Next recommended task:** the four declared runs on the owner's laptop.

## 2026-12-28 TD-73 Part A (#453): the status documents say what the code does (Claude Web, cloud session)
- **Objective:** a reviewer or a new session no longer reads "not built" for a control that works.
- **Implementation completed:** every status in FINANCIAL_SAFETY_SPEC, SYSTEM_ARCHITECTURE and the traceability matrix was compared with the code, and each built one now names its test. What is built but was never run against an exchange says so. Documents only.
- **Technical decisions:** no value changed. Three rows showed owner decisions as open that are approved: O12 (A44), O10 (A45) and O4 (A53). "Built" is never written for a gate: the evidence still owed is named.
- **Files changed:** the three documents and this entry.
- **Tests executed (VERIFIED):** the governance check; every file named in a changed line exists in the repository (checked by a script).
- **Security findings:** none.
- **Known limitations:** Part B (Bandit on `tests/chaos`) is a CI change and stays open. DATABASE_ARCHITECTURE and the register's status table were not checked again.
- **Outstanding dependencies:** independent review and the owner's "merge N" (financial safety document).
- **Next recommended task:** TD-73 Part B, when it is marked READY.

## 2026-12-28 TD-69 (#449): notice when Binance changes the order rules of a pair (Claude Web, cloud session)
- **Objective:** practice trading uses the exchange's order rules as they are today, or stops.
- **Implementation completed:** the practice feed stores the price step, quantity step and minimums from the `exchangeInfo` answer it already gets (migration 0044, `market_rules`). The risk service compares them with `config/practice_filters.toml` at each decision and refuses entries for a pair that differs (`exchange_rules_changed`) or was not read in the last 30 seconds (`exchange_rules_unknown`). One alert names the pair and the rule, on the dashboard, in `status` and in the log. The steps to accept a new rule are in MONITORING_AND_ALERTING.
- **Finding (VERIFIED, 28 Dec 2026):** the price step of BNB/USDT at Binance is 0.1. Our file, copied on 9 Dec, said 0.01. The file is corrected here.
- **Technical decisions:** a looser rule stops entries too, because nobody decided to use it. The exchange's value never replaces ours. No extra request is made.
- **Files changed:** `risk/src/riskengine/{exchange_rules,app,market,monitor,notify,pipeline}.py`, `engine/practicefeed/market.py`, migration 0044, `config/practice_filters.toml`, the alert's words in `api/`, `web/` and `scripts/`, `risk/e2e/practice_run.py`, tests, four documents and the ticket.
- **Tests executed (VERIFIED, cloud session):** risk and feed suites 1,097 passed, database suite 962 passed, API alerts 12 passed, dashboard words 38 passed. The practice run with the real bot passes all 76 checks: a rule changed while the account held ETH, its entries stopped, the alert appeared, and the resting stop still closed the position. `risk/e2e/practice_refusals.py`: all 11 cases refuse as they should and all 12 switched-off checks are noticed. Its first run failed: without a feed the order rules are too old before the price is, so that case no longer tested the old price; it now tests both. After #445, #446, #454 and #448 came in (29 Dec): database suite 1,044, risk and engine suites 2,720 passed; one engine test read the list of alert kinds from an older migration and now reads it from 0044. The practice run's first run failed at a later step, because one of its new checks was itself an approved request; that check was removed, a database test covers it.
- **Security findings:** none. Public data; the service may only read the new table, and the feed may not delete from it.
- **Known limitations:** only the four rules the platform applies are compared. The backtest still uses the snapshot of 9 Dec, so BNB/USDT is tested with the smaller price step. Practice accounts only.
- **Outstanding dependencies:** independent review and the owner's "merge N".
- **Next recommended task:** the owner decides whether a new exchange snapshot is taken before the declared runs of #424.


## 2026-12-28 TD-71 (#451): the backtest stops for the day after a 2% loss (Claude Web, cloud session)
- **Objective:** a judged run counts only the trades the risk engine would have allowed after a losing day.
- **Implementation completed:** the UTC day, the loss and the limit moved into `tradecore.dayloss`; the risk service and the new `backtest.daily_pause` both call it. The runner and the walk-forward refuse entries until 00:00 UTC once 2% of the day's opening equity is lost, open positions included, and count them (`s3-04/v4`, `s3-05/v4`).
- **Technical decisions:** open positions count at the lower of the previous close and the open; one that closes in the same candle still counts as open; a missing price pauses, as unknown equity does in the risk service. The fall later in a candle is not used, because that would refuse losing entries with knowledge of the future.
- **Files changed:** `libs/tradecore/src/tradecore/dayloss.py`, `backtest/src/backtest/{daily_pause,fills,report,run,walkforward,paper_compare}.py`, `risk/src/riskengine/{daily_loss,pipeline,snapshots}.py`, tests, ADR-005, TESTING_STRATEGY, the tickets TD-71 and S3-16.
- **Tests executed (VERIFIED, cloud session):** risk, backtest and library suites with a real database: 2,834 passed. Both rules agree at 1.999%, exactly 2%, just over, across midnight, and for 150 made-up accounts judged by `riskengine.pipeline`. Ruff, mypy, the no-float check and Bandit pass.
- **Security findings:** none. No dependency, migration, workflow or limit changed; the risk service decides as before.
- **Known limitations:** Freqtrade chose its entries without the pause, so a trade that a refused entry would have made room for is missing. The permission gate and the halt at the 10% floor are still not simulated. No judged run was made and no verdict exists.
- **Outstanding dependencies:** independent review and the owner's "merge N"; then the four declared runs of #424.
- **Next recommended task:** TD-69 (#449), the exchange's order rules kept current.

## 2026-12-27 S3-16 Part B, the code (#424): no fixed target, and a report that counts refused entries (Claude Web, cloud session)
- **Objective:** the strategies can be judged on 1h and 4h candles, and the report says what the limits refused and what it does not simulate.
- **Implementation completed:** `TrendEmaRsi` has no profit target any more; it leaves when the averages cross back, or at its stop. Every backtest report counts refused entries by reason and lists the rules no backtest applies (daily pause, drawdown halt, permission gate); the walk-forward report carries the same list. Report versions `s3-04/v3` and `s3-05/v3`; the sideways study and the paper comparison refuse older reports.
- **Technical decisions:** no target instead of one that scales with the stop, because that would be a fourth value to choose. Decided before any judged run; no result was seen. The count reads the line the bot already logs, and a test fails if that wording changes. A reused export has no log, so its count is "not counted", never zero. No limit, gate criterion or parameter grid changed.
- **Files changed:** `engine/user_data/strategies/trend_ema_rsi.py`, `backtest/src/backtest/{freqtrade_job,report,run,walkforward,walkforward_run,paper_compare,sideways_sensitivity}.py`, their tests, BACKLOG, the tickets, the capability matrix.
- **Tests executed (VERIFIED, cloud session):** `backtest/tests` 538 passed, 2 skipped (database, run in CI); `engine/tests` 1467 passed, 4 skipped (owner-only testnet tests); 23 strategy tests inside the pinned Freqtrade passed. Both strategies ran through the real Docker step on made-up 1h candles, and the refusals were counted. Ruff and mypy clean.
- **Security findings:** none. No dependency, migration or workflow changed. Counts go to the private report only, not to the printed summary (A32).
- **Known limitations:** the count is of tries, one per candle while a signal lasts, so it is not a number of lost trades. No judged run was made and no verdict exists.
- **Outstanding dependencies:** the calibration recording and the four declared runs on the owner's laptop.
- **Next recommended task:** the four declared runs.

## 2026-12-27 S7-09 Part B (#335): orders filled in parts, every refusal, and every service killed at every step (Claude Code, cloud session)
- **Objective:** prove that a practice trade survives failures without a doubled or lost order, and that every limit refuses.
- **Implementation completed:** `practice_recovery.py` runs the real dry-run bot, risk service, price feed and database, and kills each (SIGKILL) at five steps of a trade while the market moves: 20 cases. `practice_refusals.py` covers an entry and an exit filled in parts and ten refusals, each on a new practice account, then repeats a case with one safety check switched off, 12 times, and must notice each. Both print a result for every planned case; one that did not run is NOT RUN and fails the run. CI job `practice-failures` runs both. The test strategy can now also signal an exit.
- **Files changed:** `risk/e2e/`, `risk/tests/test_practice_cases.py`, `.github/workflows/ci.yml`, `pyproject.toml` (type check list), four documents. No product code.
- **Technical decisions:** the pinned Freqtrade never fills a dry-run order in part, so the parts are reported through the bot's own signed client. The switches that turn a check off are in the test's own service factory and throwaway database; a test shows that no image, service or configuration names them.
- **Tests executed (VERIFIED, cloud session):** recovery: 20 of 20 cases pass in one run (6 min 39 s). Refusals: 11 of 11 cases pass, and all 12 switched-off checks were noticed. `risk/tests/test_practice_cases.py` 4 passed. Ruff, mypy and governance clean. `practice_run.py`: all checks passed.
- **Security findings:** none in the product.
- **Known limitations:** a real venue's partial fills (an order still open with a part filled) need the testnet adapter (#329) and are not covered. A stop placed and cancelled within one loop reaches the books only with the trade's next fill (known from TD-51). The kills hit each step while it waits, not every instant inside a step. #335 stays open for the run on the owner's computer.
- **Outstanding dependencies:** independent review; the owner's "merge N" (critical: CI workflow).
- **Next recommended task:** the owner's run on Windows.

## 2026-12-27 TD-63 (#437): pictures and accessibility as their own part of the browser check (Claude Code, cloud session)
- **Objective:** the slowest part of the browser check stays well inside its 30 minutes while more screens arrive.
- **Implementation completed:** a sixth part, `matrix`, runs the 122 picture and accessibility checks that the `chromium` part ran until now. One name in the workflow's list and one case in the Playwright settings.
- **Technical decisions:** measured in PR #436's run at `9ea0569`: 390 of the `chromium` part's 1,163 seconds were these checks. A part of its own costs about 2 minutes of runner time per run. Putting them into the shortest key part would cost nothing now, but the next key file moves the two longest ones there. No time limit or sign-in limit changed.
- **Files changed:** `.github/workflows/ci.yml`, `web/playwright.config.ts`, CI_CD_STRATEGY, BROWSER_TESTS, the ticket, BACKLOG, this file.
- **Tests executed (VERIFIED, cloud session):** `check-e2e-parts.mjs`: 222 tests in the unsplit run, the same 222 in the parts; without the new part it fails and names the missing tests. Its 6 unit tests, types and ESLint passed.
- **Security findings:** none. No permission, secret or action changed.
- **Known limitations:** none. VERIFIED in the pull request's own run at `3963a37`: the `chromium` step took 776 seconds instead of 1,163, and `matrix` 337.
- **Outstanding dependencies:** independent review; the owner's "merge N" (critical: CI workflow).
- **Next recommended task:** #423, #432 and #57, in the order of their approvals.

## 2026-12-27 S3-15 (#324): market data that keeps itself current and records what it missed (Claude Code, cloud session)
- **Objective:** candles, order books and trades stay complete without anyone running a command, and every hole is on record.
- **Implementation completed:** two opt-in compose services (profile `marketdata`): `candles` stores each closed candle of six timeframes and three pairs every minute, repairs gaps on start and daily; `recorder` now runs without an end and records what it missed. Migration 0038 (status, gaps, role `market_app`), a completeness report, a retention rule that is off, and `afrikafx market-data` with `--off` and `--test-hours 24`.
- **Technical decisions:** the exchange's clock decides whether a candle is closed, because a stored candle is never changed. Nothing is remembered outside the database, so a kill needs no recovery step. Repair uses the public API only. Missing trades are counted by their numbers; order books by time. The services cannot delete; only the database owner can apply a retention rule, and only once both values are approved.
- **Files changed:** `engine/marketdata/` (new), `engine/recorder/`, `db/migrations/versions/0038_market_data_status.py`, `db/roles.py`, `scripts/afrikafx.py`, `config/market_data.toml`, compose, CI, tests, eight documents.
- **Tests executed (VERIFIED, cloud session):** see the pull request. A kill between two pages, a hole, month end, a cut WebSocket and a restart an hour later, against a real database; real candles across 30 November as the fixture.
- **Security findings:** none. No key, no published port; the role reaches no account table (tested).
- **Real run (VERIFIED, cloud session, 27 Dec 2026):** about ten minutes against Binance's public data, both services killed for two minutes: 30 days of candles for all 18 series, every gap found and filled, missed trades counted. The 1,440 one-minute candles of 1 December equal the checksum-verified archive.
- **Known limitations:** the 24-hour run needs the owner's computer, so #324 stays open. The System Health page does not show the status yet. Order books and trades that were missed cannot be read again.
- **Outstanding dependencies:** independent review and the owner's "merge N" (critical: database role, CI workflow).
- **Next recommended task:** the owner's run, `.\afrikafx.cmd market-data --test-hours 24`.

## 2026-12-27 S3-16 Part A (#424): the backtest refuses what the risk engine refuses, and five live-readiness specs (Claude Web, cloud session)
- **Objective:** a gate verdict describes trades the platform would really take; the live plan has a ticket for everything it needs (owner's request in the project, 27 Dec 2026).
- **Implementation completed:** `BacktestRiskClient` refuses an entry whose size at 0.5% risk is above the 30% cap per pair, with the risk service's own reason, and never shrinks it (ADR-016). Before, it held positions up to all of equity. New specs and issues: S3-16 (#424), S4-27 (#425), S4-28 (#426), S8-07 (#427), S8-08 (#428); none authorises work.
- **Technical decisions:** the total cap needs no check in the backtest, because one open trade is allowed; a test keeps `max_open_trades` full positions within it. No limit was changed.
- **Finding (VERIFIED on public monthly candles, three sample months):** both candidate strategies are written for 5-minute candles, where a stop of two average true ranges is almost never the 1.47% away that the cap needs. They would be refused nearly always. Part B declares 1h and 4h runs before any result is seen.
- **Files changed:** `engine/strategy/risk_client.py`, its test, five ticket files, BACKLOG, the issue index, the Phase 8 plan, RISK_ENGINE_ARCHITECTURE.
- **Tests executed (VERIFIED, cloud session):** `engine/tests` 1463 passed, 4 skipped (owner-only testnet tests); `backtest/tests` 531 passed, 2 skipped (database, run in CI); 114 strategy tests inside the pinned Freqtrade: the only errors were tests that need Binance's exchange information, which this container cannot reach (CI runs them); ruff and mypy clean on the changed files.
- **Security findings:** none. No dependency, migration or workflow changed.
- **Known limitations:** the backtest does not simulate the 2% daily pause or the permission gate. No real backtest was run and no verdict exists.
- **Outstanding dependencies:** the owner's "merge N" (critical); the calibration recording for the first judged run.
- **Next recommended task:** S3-16 Part B, then the G1 and G2 runs on the owner's laptop.

## 2026-12-27 S4-20 (#325): ADR-017 names its required tests and its merged parts (Claude Code, owner's laptop)
- **Objective:** close the last open point of #325: the ADR lists the tests that S4-21 and S4-22 must pass, a mode mix-up among them.
- **Implementation completed:** ADR-017 gains the list of required tests and a list of what is not tested yet; its status names the four pull requests that merged its details (#341, #346, #367, #379); the ADR index matches. No rule of the decision changed.
- **Technical decisions:** none new. The owner's decision is A72 (24 Dec 2026).
- **Files changed:** `docs/adr/ADR-017-practice-account-books.md`, `docs/adr/README.md`, this file.
- **Tests executed (VERIFIED):** every test the ADR names exists on `main` at `2af61a9`, and the four pull requests are merged with the commits given. Checks are listed in the pull request.
- **Security findings:** none.
- **Known limitations:** the gaps under "Not tested yet" in the ADR remain; the testnet parts (#326, #327) are not built.
- **Outstanding dependencies:** the owner's "merge N", because it changes an ADR.
- **Next recommended task:** the owner's laptop checks (#11, #323, #43).

## 2026-12-27 TD-55 item 4 (#382): show a typed password, and advice while choosing one (Claude Code, cloud session)
- **Objective:** every password field can be shown and hidden, and a person choosing a password sees whether it is easy to guess.
- **Implementation completed:** one shared `PasswordField` in the four forms (sign-in, joining, reset, settings). Its Show button works by keyboard and pointer; the field is masked again when the form is sent, refused by the browser or cleared. Where a password is chosen, a bar and a sentence advise on length, common words, rows of keys and repeats.
- **Technical decisions:** the advice never decides and never says "safe" or "strong", and its bar never fills; the API's rule is unchanged. Spelling services are switched off on the field. No new package. The exchange key and secret fields are unchanged.
- **Files changed:** `web/src/components/PasswordField.tsx`, `web/src/lib/passwordAdvice.ts`, the four forms, `components.css`, tests, documents.
- **Tests executed (VERIFIED, cloud session):** web 915 passed; the five new browser tests passed in Chromium against a stand-in API. Against the real API, and in Firefox: CI.
- **Security findings:** none new. This closes ASVS 2.1.8 and 2.1.12, the last open items of #382.
- **Known limitations:** the word list is short and English; leaked passwords are not checked (#254 Part B). The advice is a hint, not a measure of strength.
- **Outstanding dependencies:** independent review and the owner's "merge N".
- **Next recommended task:** the rest of #335.

## 2026-12-26 S4-17 Part A and the read for S4-18 (#297, #298): risk state and open positions (Claude Web, cloud session)
- **Objective:** the dashboard can show how close an account is to each limit, and whether each position has its stop, without working anything out itself.
- **Implementation completed:** `GET /api/v1/accounts/{account_id}/risk` and `.../positions`, read only, for practice accounts (a testnet account answers unavailable where nothing is reconciled yet). Migration 0037 with four read functions. The API container gets the risk service's limits file, read only.
- **Technical decisions:** the ticket's separate `/stops` read is the `stop` of each position, so a position and its stop come from one read. What the risk service would not trust (old equity, old prices, books not compared) is null with a fixed reason. A stop is confirmed only if the bot was heard and sent a complete list of its open orders, both within two minutes, and the listed stops cover the whole quantity. So the bot now sends an unchanged list again every minute, and `practice_order_lists.taken_at` keeps that time: `listed_at` also moves with a fill's report, which says nothing about a stop (review finding). Shares are rounded to the side that looks worse. No limit or risk rule changes.
- **Files changed:** `api/src/tradeapi/{risk_read/,account/routes.py,app.py,settings.py}`, `db/migrations/versions/0037_risk_status_reads.py`, `engine/strategy/base.py`, `infra/compose/compose.yaml`, `api/openapi.json`, `web/src/api/schema.ts`, tests, architecture and security documents, both ticket files, BACKLOG.
- **Tests executed (local, VERIFIED):** database 919 passed; the bot's own tests in the pinned Freqtrade: 114 ran with 17 errors, each a public exchange host this machine cannot reach (the same 17 without this change; NOT VERIFIED until CI runs them); API 1,794 (one failed, the list of settings, corrected and passed again); engine and risk 2,367 passed, 4 skipped (testnet key). Known answers for limits, cost and exposure; stale, missing and unknown states; another account is 404 and refused by each database function. Exposure, average cost and the age limits are compared with the code that enforces them. The downgrade restores the previous shape.
- **Security findings:** none open. No new table right except four columns of `daily_loss_pauses` under forced row-level security; the cross-account probes are refused.
- **Known limitations:** a practice stop is confirmed by the bot's own list, because a simulated stop is on no exchange. A stricter limit per account does not exist yet, so it is null. The unrealised result does not include the fee of selling. NOT VERIFIED: the compose mount in a running stack (CI).
- **Outstanding dependencies:** The Risk Management page (Part B) and the Positions page (#298) follow.
- **Next recommended task:** #297 Part B and #298, the two pages.

## 2026-12-27 S7-02 Part A (#94): scripts for the first two chaos scenarios (Claude Web, cloud session)
- **Objective:** the owner can prove on their own computer that a halt survives a database restart, and that nothing looks live or lets anyone in while Redis is gone.
- **Implementation completed:** two scenarios in `tests/chaos` on a throwaway stack of their own, and the safeguards of A69: refuses in CI and in a cloud session, with an exchange key variable set, with Docker or a service address elsewhere, without `dry_run: true`, when anything would be shared with the owner's stack, and without a typed "yes". There is no option that skips one.
- **The run that counts, on the owner's computer, is NOT done.** A trial of both in the cloud workspace, allowed once by the owner on 27 Dec 2026, 19:36 UTC, passed on the first try (VERIFIED): [phase-07-chaos.md](reports/TEST_REPORTS/phase-07-chaos.md). It ticks no criterion.
- **Technical decisions:** the stack is the real `compose.yaml` with a small file on top for ports, network and image names, so a scenario tests what the owner runs. The check reads what Compose would start, not that file. Keys are made up in memory. C1 clears the halt at the end, in its own database, and asks again: otherwise a refusal for another reason could look like a pass. C2 needs a live price first, and its prices afterwards must be newer than the outage. The kill at each step of a trade is #335 and is not repeated here.
- **Files changed:** `tests/chaos/`, `engine/tests/test_chaos_safeguards.py`, `pyproject.toml` (type check and lint cover the folder), runbook, testing strategy, ticket file, BACKLOG, the empty report `docs/reports/TEST_REPORTS/phase-07-chaos.md`.
- **Tests executed (local, VERIFIED):** 60 safeguard and scenario tests with a fake `docker`, one of them against the real compose files; engine suite 1,521 passed, 4 skipped (testnet key); mypy, Ruff and the governance check clean. The SQL of C1 was tried on a fresh migrated database, without a restart.
- **Security findings:** none. Bandit on `tests/chaos` finds nothing.
- **Known limitations:** the CI security job does not run Bandit on `tests/chaos`; adding it changes a security workflow and needs its own approval. The price stream over WebSocket is not looked at in C2, only the prices read.
- **Outstanding dependencies:** the owner's run of C1 and C2; #94 stays open for it and for Phase 6. C3 is not approved.
- **Next recommended task:** S4-28 step 1 (#426), the proposal for the gate's inputs.

## 2026-12-27 TD-62 (#420): no entry on an equity value from before the last fill (Claude Web, cloud session)
- **Objective:** the 2% daily loss limit, the capital floor, the sizing and the caps see every loss that is already in the books.
- **Implementation completed:** the risk service now reads whether the practice books hold a fill that is not older than the newest equity value. If so, an entry that passes the day, capital and floor checks is refused with `equity_older_than_fill`, until the feed's next value (about ten seconds). The question is asked for the time of the very value the decision uses, and again under the account's lock before an approval is recorded (both from the independent review of 82a4302).
- **How it was found:** the practice check of PR #419 failed (VERIFIED in its log). A sale took the day's loss above 2% at 11:00:02, exactly at a change of candle, and the service approved two entries at 11:00:03 on the value from before the sale. The gap is on `main` since #341. Freqtrade's wait until the next candle hid it. Only simulated money was ever involved.
- **Technical decisions:** a refusal and not a pause, because it lasts seconds. It comes after the day and floor checks, so a loss that is already visible is still named and still pauses the day. No limit, no feed interval and no table changed.
- **Files changed:** `risk/src/riskengine/{app,pipeline,snapshots}.py`, `risk/tests/{test_practice_db,test_equity_capital}.py`, `risk/e2e/{practice_run,practice_screens}.py`, `web/src/features/signals/words.ts`, RISK_ENGINE_ARCHITECTURE, BACKLOG, the ticket file, this file.
- **Tests executed (local, VERIFIED):** risk service 916 passed on a fresh database; each of the five new database tests fails without its part of the change. The practice run with the real bot: all checks passed. The signals page 11 passed. Ruff, mypy, the no-float check and the governance check are clean.
- **Also in this pull request, tests only (`risk/e2e`):** the practice run on `main` (2af61a9) failed because its script gave the bot's own API another port, or none. The launcher ends a bot that is silent on port 8080 for 300 seconds (S6-14), so a healthy bot was ended whenever the run lasted longer than that after its last restart (VERIFIED in the log: 12:25:40 to 12:30:40). The script now uses the real port, and the run checks that the launcher never ended the bot. The real configuration was never affected. Two checks of the signal record depended on the minute the run started, one of them because of this change: the bot reports the first refusal of a candle, which can now be `equity_older_than_fill`. The script now works out from the run which reason must show for each pair and version, counts only the bot's own requests, and has one signal that is certain never to be asked for (VERIFIED: whole run passed locally, 6:17).
- **Security findings:** none. The change can only refuse more, and reads two tables the service already reads, for its own account.
- **Known limitations:** a fall in price between two rounds of the feed, without a sale, is seen at the next round. The balance feed of a testnet account does not exist yet and must meet the same rule (#326).
- **Outstanding dependencies:** independent review; the owner's "merge N" (critical: risk engine).
- **Next recommended task:** bring it into PR #419.

## 2026-12-27 CO-7 (#29) and CO-1 (#2): evidence for the CodeQL alerts and branch protection (Claude Code, owner's laptop)
- **Objective:** record the closing evidence for #29, and the part of the #2 evidence that GitHub's API can give.
- **#29, VERIFIED (GitHub API, 27 Dec 2026):** code-scanning alerts 1 (`engine/keycheck/__main__.py`) and 2 (`.github/scripts/governance_check.py`) are both `fixed` since 2026-12-03 21:57:33 UTC, the scan after PR #34 (`c490963`). Neither was dismissed, so the code change closed them. No code-scanning alert is open. The latest CodeQL run on `main` (`2af61a9`) succeeded: [run 52107594669](https://github.com/Nicky123-sud/automated-crypto-trading-platform/actions/runs/52107594669). The unchanged output is tested in the CO-7 entry of 3 Dec below. The owner reports the same result from their own check.
- **#2, VERIFIED (GitHub API, 27 Dec 2026):** squash merge on; merge commit and rebase merge off; delete branch on merge on; ruleset 28615675 `active` with 0 bypass actors, requiring a pull request and status checks, and refusing deletion and force-push.
- **#2, NOT VERIFIED yet:** the owner's refused direct push to `main`, and the settings screenshot. #2 stays open until both are recorded.
- **Files changed:** documents only (this file and BACKLOG).
- **Tests executed:** listed in the pull request.
- **Security findings:** none.
- **Known limitations:** the CodeQL row of `docs/security/SECURITY_CONTROLS.md` still says "tracked in #29"; that file needs the owner's "merge N", so it is not changed here.
- **Outstanding dependencies:** the owner's two steps for #2.
- **Next recommended task:** CO-3 (#11), the read-only key check with the owner.

## 2026-12-25 S2-15f (#288): accessibility checks and screenshots of every page (Claude Code, cloud session)
- **Objective:** a pull request that breaks how a page looks, reads or is reached by keyboard fails in CI.
- **Implementation completed:** made-up answers (`web/e2e/fixtures/`, every source `simulated`; a test proves no application file imports them); 136 reference pictures (sign-in, Overview, Orders, backtest list and detail; both themes; 375, 768, 1024 and 1440 px; ready, unavailable, stale, halted; at most 0.1% may differ); axe on every page and on sign-in, joining and the new-password page (20 screens with sign-in); every control reached by keyboard with a visible focus; no sideways scrolling at 320 px. The axe check found three faults, now fixed: the chart was announced as a picture but holds a link, the metric cards skipped a heading level, and "Not trading because" had no main heading. After taking in the later pages it found two more, also fixed: two buttons on Strategies were announced by other words than they show, and the date filter was 4 px too wide at 320 px and lost its focus outline on the calendar button.
- **Files changed:** `web/e2e/{fixtures,matrix}/`, `web/playwright.config.ts`, `web/src/fixtures-not-reachable.test.ts`, `web/package.json`, `pnpm-lock.yaml`, small fixes in `web/src/`, `docs/development/`, `docs/tooling-inventory.md`, ticket file, this register.
- **Tests executed (VERIFIED, local, in the pinned Playwright image):** 95 of 95 passed (61 accessibility, 34 picture tests) on the merged pages; web suite 890 passed; lint, types and production build passed. The checks now also fail when a page that should be ready asks for something without a made-up answer: that had made Orders look unavailable in its own reference picture. GitHub's first run on the merged pages (86f619b) failed on 4 of 136 pictures: the sign for STALE DATA (◷) is not in the Inter font that we serve, so each computer drew it with a font of its own, in another width. The same 628 and 630 pixels appeared locally once other fonts were added to the image. The sign is now ↺, which Inter has; a test reads the font file and fails for any sign on any page that Inter lacks. The 32 "stale" pictures were made again, and all 95 checks pass with and without the other fonts. GitHub's repeat (ed6af9f) passed.
- **Security findings:** one new development-only package, `@axe-core/playwright` 4.14.1 with `axe-core` 4.14.1 (MPL-2.0; D7); `pnpm audit`: no known vulnerabilities.
- **Known limitations:** the pictures add about 12 MB to the repository, and more each time they change. The checklist for a person (screen readers, zoom, high contrast) is not done, so #288 stays open.
- **Outstanding dependencies:** a person for `docs/development/ACCESSIBILITY_CHECKLIST.md`. PR #419 added the Positions and Risk Management pages, retook the pictures that show the menu, and checks sideways scrolling at 320, 360, 768, 1280 and 1440 px (criterion 10 of #276): 122 of 122 checks passed locally in the pinned image.
- **Next recommended task:** close the S2-15 epic (#276) when its criteria have evidence.

## 2026-12-27 Backlog, ticket files and status tables brought up to `main` (Claude Web, cloud session)
- **Objective:** the documents show what is merged, so that the next session starts from the truth.
- **Implementation completed:** every ticket merged since 24 December is set to DONE with its pull request and commit, in BACKLOG and in its own file; the Now table and the status tables above are rewritten. It is part of PR #337, which also adds the specs of the 24 December audit.
- **Technical decisions:** a ticket is DONE only if its issue is closed or its part is merged. Tickets whose issue is still open (#41, #43, #127 and others) keep their earlier text. Practice parts are named as such: nothing testnet or live is marked done.
- **Files changed:** documents only.
- **Tests executed (local, VERIFIED):** `governance_check.py` without problems; `engine/tests/test_publish_issues.py` 20 passed; the state of every issue behind a changed ticket file read from the GitHub API.
- **Security findings:** none.
- **Known limitations:** the older entries below are not rewritten.
- **Outstanding dependencies:** none; the owner approved #337 on 26 December.
- **Next recommended task:** S7-02 Part A (#94), after #421 and #419.

## 2026-12-27 S6-05 Part A (#87): the emergency stop in the dashboard (Claude Code, cloud session)
- **Objective:** the owner can stop an account or the whole platform, and clear a halt, without calling the API by hand.
- **Implementation completed:** page `/emergency-stop`, reached from a link at the top of every page. The account view stops that account. The admin view stops the platform and clears a halt with an incident report. The merged endpoints of S4-07a are used unchanged, security key included. A stop that was refused says NOT STOPPED; one without a clear answer says NOT CONFIRMED.
- **Technical decisions:** "stopped" is said only from the API's answer, and for an account only if the halt state read afterwards agrees. The page warns when there is no active security key.
- **Files changed:** `web/src/features/emergency-stop/`, its page, `web/src/api/security.ts`, `web/src/features/security-keys/stepup.ts`, `web/src/features/shell/`, styles, `web/e2e/emergency-stop.keys.spec.ts`, `api/tests/halt/`, documents. No API or migration change.
- **Tests executed (VERIFIED, local):** web 1,032 passed, lint, types and build; `api/tests/halt` 14 passed, two of them new (a stop is still there in a second app, as after a restart); the browser test passed in Chromium with a real sign-in and real signatures, the banner within 5 seconds of the confirmation. The halt was also still set after PostgreSQL and Redis were restarted. The accessibility checks of S2-15f passed (67), with both views of this page added to their list: axe in both themes, the keyboard alone, and no sideways scrolling at 320 px. The 128 pictures with a top bar were retaken and looked at: only the top bar changed, and what is below it moved down where the bar needs another line.
- **Security findings:** none.
- **Known limitations:** the admin view cannot show the halt state and lists only the platform and the owner's own accounts, because no merged read serves more. Another person's account is cleared through the API. Part B (Telegram) waits. NOT VERIFIED with a physical key.
- **Outstanding dependencies:** none for Part A. The independent review passed. Merged as `80eb80b` on 28 Dec 2026 after the owner chose "Merge 442", with stopping and clearing behind the security key, as the merged API requires.
- **Next recommended task:** TD-64 (specification in this PR): a read of all halts for the platform owner, so that the admin view can show and clear them.

## 2026-12-27 TD-53 (#378): the Freqtrade image's known findings judged, and the same hardening as our other services (Claude Web, cloud session)
- **Objective:** every fixable CRITICAL or HIGH finding in the Freqtrade image is judged, and reduced where possible.
- **Implementation completed:** the 13 findings (seven weaknesses, all HIGH) are judged in THREAT_MODEL section 7, each with its evidence and the condition for looking again. Freqtrade runs with `cap_drop: ALL` and `no-new-privileges` in `infra/compose/compose.yaml`, as our own services do.
- **Technical decisions:** no upgrade is proposed. 2026.11 is the newest release, and the development build of 26 December still has 12 of the 13. The database and Redis keep their settings: their official images start as root and then step down.
- **Files changed:** `infra/compose/compose.yaml`, `risk/e2e/practice_run.py`, `risk/tests/test_compose_caller_keys.py`, THREAT_MODEL, SECURITY_CONTROLS, tooling inventory, ticket, backlog.
- **Tests executed (VERIFIED, local):** the scan repeated with the CI's own Trivy image and flags: the same 13. The new compose test passes and fails on the old file. The bot started from compose on a data volume made with the old settings, on a fresh volume, and after a restart of each: healthy, its database written, complete and kept. The whole practice run (real bot, risk service, feed) passed with the same two settings (7:33). Freqtrade changes file ownership only in its command that creates a data folder, which we do not use.
- **Security findings:** none of the 13 can be reached over the network in our setup.
- **Known limitations:** the findings stay in the image until a release removes them. That local run used a price server of its own, because Binance is not reachable from the cloud session; the CI `stack` job uses the real public one.
- **Outstanding dependencies:** none. The risk is accepted until the next monthly release by the owner on 27 Dec 2026, 17:44 UTC (card: "You accept 13 judged findings in the Freqtrade image until its next release").
- **Next recommended task:** S7-02 Part A (#94).

## 2026-12-27 S2-17 (#290): the bot's state shows no host, address, port or account id, tested (Claude Code, cloud session)
- **Objective:** the third acceptance criterion of #290, no infrastructure detail in any response, has a test for `GET /api/v1/bot` as well.
- **Implementation completed:** one new test file. A small HTTP server stands in for the bot and puts markers (host, URL, address, port, key, account id) in its answers. The real client is used for a normal answer, a refusal, an unreadable answer, an unknown state, a bot that is off, and another account.
- **Files changed:** `api/tests/test_bot_answer_forbidden_fields.py`, this register.
- **Tests executed (VERIFIED, local):** the new file 8 passed; lint and types pass.
- **Security findings:** none. The endpoint already behaved this way; no product code changed.
- **Owner's decision (27 Dec 2026, 12:38 UTC):** "Accept it as it is": the backend reports healthy, unavailable or unknown, with one check time for all its services. This settles the first criterion of #290, which asked for four states and a time per component.
- **Known limitations:** there is no "degraded" state from the backend and no last successful time per component (accepted, see above).
- **Outstanding dependencies:** none; independent review passed at `c7ee927`.
- **Next recommended task:** the next READY ticket in BACKLOG.

## 2026-12-26 TD-55 items 1 to 3 (#382): protection headers on every answer (Claude Code, cloud session)
- **Objective:** API answers and static files carry the same basic headers as the pages; an unused method on a page is refused properly.
- **Implementation completed:** the API's outermost middleware adds `nosniff`, and `no-store` unless a route sets its own caching rule. The web server's preload adds `nosniff` and, in production, HSTS to every HTTP answer, and answers 405 to methods other than GET, HEAD and POST outside `/api/`.
- **Technical decisions:** the web part is in the preload, not in `next.config.ts` and `src/proxy.ts` as the ticket suggested: on the built server `TRACE` failed (500) before `src/proxy.ts` ran, and prefetched pages and Next.js's own redirects had no headers either.
- **Files changed:** `api/src/tradeapi/errors.py`, `web/response-rules.mjs`, `web/forwarded-for.mjs`, `web/Dockerfile`, `web/scripts/check-forwarded-headers.mjs`, tests, ticket, SECURITY_CONTROLS, SYSTEM_ARCHITECTURE, backlog.
- **Tests executed (VERIFIED, cloud session):** `api/tests/rbac/test_matrix.py` and `api/tests/test_api_errors.py` 749 passed (every route, refused and allowed); web 551 passed; the built server: every page and 15 other answers checked, each header once. ruff, mypy, ESLint and types clean. The whole API suite runs in CI.
- **Security findings:** none new. The CSP is unchanged.
- **Known limitations:** Node's own 400 to an unreadable request and a refused WebSocket upgrade carry no such headers; neither has a body. Item 4 is open, so #382 stays open.
- **Outstanding dependencies:** independent review and the owner's "merge N" (critical: security headers).
- **Next recommended task:** item 4 once the password forms are on `main`.
## 2026-12-26 S7-09 Part A (#335): a whole practice trade, checked on the dashboard (Claude Code, cloud session)
- **Objective:** prove that what the bot does with simulated money is what the owner sees.
- **Implementation completed:** `practice_run.py --screens` also starts the real API and the built dashboard on its throwaway database, signs its user in with a password and code, and has Playwright compare the screens with the books at three moments (entries waiting; positions with stops; three exits, a cancelled entry and a halt). The CI job `practice-e2e` runs it and keeps the pictures.
- **Files changed:** `risk/e2e/practice_run.py`, `risk/e2e/practice_screens.py`, `web/e2e-practice/`, `web/playwright.practice.config.ts`, `.github/workflows/ci.yml`, four documents.
- **Tests executed (VERIFIED, cloud session):** the whole run passes. Seven planted differences (order quantity, price, state, filled amount, a missing order, fill price, fee) each make the comparison fail. Ruff, mypy, ESLint, types and governance clean. The CI run is in the PR.
- **Security findings:** none. The user, its secrets and the bot's password are random, exist for one run, and are searched for in every log. Everything listens on this machine only.
- **Known limitations:** #335 stays open: partial fills, the remaining recovery cases and the run on the owner's computer. A refusal by a risk limit is recorded but no screen shows it yet (#331). The environment badge still says UNVERIFIED (#277), and prices are not part of this run.
- **Outstanding dependencies:** independent review; the owner's "merge N" (critical: CI workflow).
- **Next recommended task:** #331, so that the owner sees why a signal was refused.
## 2026-12-26 TD-60 (#400): an approval that waited behind a withdrawal is refused (Claude Web, cloud session)
- **Objective:** "approved" is answered only for a configuration that can take effect.
- **Implementation completed:** migration 0036 changes `strategy_config_approve` only. An approval whose transaction began before a withdrawal of the same strategy records nothing and answers `superseded`, an answer the API already knows.
- **Technical decisions:** the approval keeps its date (the start of its transaction), and the check compares exactly that date with the withdrawal. So it refuses the approvals that could never take effect and no other. Nothing else in the function changes; it can only refuse more.
- **Files changed:** `db/migrations/versions/0036_approve_after_lock.py`, `db/tests/{test_strategy_config,test_migrations}.py`, `docs/architecture/DATABASE_ARCHITECTURE.md`, the ticket file, this file.
- **Tests executed (local, VERIFIED):** database 917, configuration and approval tests of the API and the risk service 41 passed. Two connections in both orders; the downgrade gives back the function that 0028 wrote.
- **Security findings:** none. The owner check, the step-up proof, the 24 hours and the halt check are unchanged.
- **Known limitations:** none known.
- **Outstanding dependencies:** independent review; the owner's "merge N" (critical: approval of strategy configurations, migration). Stacked on S6-16 Part B because the migrations are numbered in order.
- **Next recommended task:** none in this area.

## 2026-12-26 S6-16 Part B (#334): the first alert within a minute, critical ones told again, and four more kinds (Claude Web, cloud session)
- **Objective:** the owner learns quickly that something is wrong, and is told again until somebody has seen it.
- **Implementation completed:** migration 0035 (`alerts.notices`, `alerts.notified_at`, `backup_runs`, three functions for the risk service); a warning after 45 seconds of silence; critical alerts told again every 15 minutes until acknowledged or over; alerts `prices_stale`, `backup_failed`, `disk_low` and `memory_low`; one outside channel, the owner's own Telegram bot, off unless two settings are filled in; the backup tool tells the database how each backup ended; a `Disk` line in `status`; the drill for the owner's computer, step by step.
- **Technical decisions:** the bot reports every 15 seconds and the monitor looks every 10, so the first alert comes at most about 55 seconds after a crash. The warning halts nothing; the halt stays at two minutes, and both wait after a cold start or a sleep. A repeat changes the alert's one row. An alert counts as told only when the channel accepted it; otherwise it stays due and is tried again each minute, and `status` says so. A slow channel never delays a round. The channel uses the standard library, sends fixed words only, follows no redirect, never logs its address (the token is part of it) and reads nothing back.
- **Operating settings for the owner to know (not risk limits):** warning after 45 seconds; repeat every 15 minutes; retry every minute; backup late after 36 hours; disk below 5 GB, critical below 1 GB; memory below 5% for two minutes; prices older than two minutes.
- **Files changed:** `db/migrations/versions/0035_alert_notices.py`, `risk/src/riskengine/{app,monitor,notify}.py`, `api/src/tradeapi/alerts/routes.py`, `scripts/{afrikafx,afrikafx_backup}.py`, `infra/compose/{compose.yaml,.env.example}`, `api/openapi.json`, `web/src/api/schema.ts`, `risk/e2e/practice_run.py`, tests, `docs/operations/MONITORING_AND_ALERTING.md` and three other documents, this file.
- **Tests executed (local, VERIFIED):** database 913, risk and engine 2,312 (4 skipped: testnet key), API 1,751 passed. **Practice run end to end: all checks passed. The bot's longest pause between two reports was 23 seconds, its restarts included, so 45 seconds does not flap. After it was killed the first alert came within 35 seconds, and the halt 81 seconds after that.** An earlier run failed and showed that the warning waited two minutes when the risk service itself had just started; fixed, with a test.
- **Security findings:** none. No message was sent anywhere but to a fake server on the test machine; every token in the tests is made up. The three functions belong to the risk service only; `alerts_due` reads across accounts and returns ids, kinds and severities.
- **Known limitations:** the drill on the owner's computer is NOT done. On Windows the risk service sees Docker's own disk and memory only. Practice accounts only: order errors at an exchange need their own alert with S4-24. If the whole computer is off nothing here can say so (the independent watchdog, #88). No dashboard page yet.
- **Outstanding dependencies:** independent review; the owner's "merge N" (critical: risk service, migration, a new outgoing connection when switched on). Stacked on Part A.
- **Next recommended task:** the owner's drill, then the dashboard page; #334 stays open until the drill is recorded.

## 2026-12-26 S6-16 Part A (#334): a silent practice bot halts its account, and what is wrong is stored until the owner has seen it (Claude Web, cloud session)
- **Objective:** a trading bot that stops is noticed and halted without anybody watching.
- **Implementation completed:** migration 0034 (`bot_heartbeats`, `monitor_rounds`, `alerts`); the bot reports every 15 seconds to `POST /v1/practice/heartbeat`; `riskengine.monitor` looks at every heard practice account every 15 seconds inside the risk service; alerts `bot_silent`, `balance_unknown`, `stop_missing` and `halted`; `GET /api/v1/accounts/{account_id}/alerts` and `POST .../alerts/{alert_id}/acknowledge`; an `Alerts` line in `status`.
- **Technical decisions:** two minutes of silence halt an account (L2) that has an approved configuration or an open position; a bot in cash gets a warning only. Silence is counted from the latest of the last report, the risk service's start and the end of a gap in the monitor's own rounds, so a normal restart or a laptop that slept halts nothing. A bot not heard since the risk service started gets five minutes: that delays the alert and allows no entry, because the service refuses every entry until the books were compared again. The monitor can raise a halt and never clear one. A monitor that does not finish its rounds shows as "nobody is watching", never as "no alerts".
- **Files changed:** `db/migrations/versions/0034_heartbeats_alerts.py`, `risk/src/riskengine/{app,contracts,monitor}.py`, `engine/strategy/{base,risk_http}.py`, `api/src/tradeapi/{app.py,alerts/}`, `scripts/afrikafx.py`, `api/openapi.json`, `web/src/api/schema.ts`, `risk/e2e/`, tests, `docs/operations/MONITORING_AND_ALERTING.md` (new) and four other documents, this file.
- **Tests executed (local, VERIFIED):** database 911, risk service 816, engine 1,269 passed (4 skipped: testnet key), API 1,749 passed and 2 failed, only because that database had been used by an earlier run with another key; those files pass on a fresh one. Strategy base in the pinned Freqtrade: 113 tests, of which 17 need Binance's public data and run in CI. **Practice run end to end: all checks passed in 6 min 18 s. The running bot was never called silent; after it was killed its account was halted 115 seconds later, with a critical alert.** Not run here: the one-command start with the new `status` line (CI `local-start`).
- **Security findings:** none. Forced row-level security, cross-account tests on both tables, the route and the functions; each function belongs to one service. An alert holds fixed words only (a database check refuses anything else). Marking as seen is owner-only, needs the CSRF token, is audited and changes no halt.
- **Known limitations:** practice accounts only. No outside message yet, so an alert is seen only when somebody looks. The acceptance criterion of a first alert within 60 seconds is NOT met by this part: silence is judged after two minutes, as the ticket's first instruction says. If the risk service itself is down there is no new alert; every entry is refused then.
- **Outstanding dependencies:** independent review; the owner's "merge N" (critical: risk service, strategy code, migration, access policy). Stacked on S4-26 Part A (#331) and S6-14 Part A (#332).
- **Next recommended task:** S6-16 Part B: an outside channel behind an interface with repeats, alerts on disk, memory and backups, the dashboard page, and the drill on the owner's computer. #334 stays open.



## 2026-12-26 S6-14 Part A (#332): the local stack comes back by itself (Claude Web, cloud session)
- **Objective:** a crash, a Docker restart or a reboot no longer needs a person, and changes no halt.
- **Implementation completed:** restart rules, memory and CPU limits and 50 MB logs on all eight services; PostgreSQL memory settings that fit its limit; the launcher ends a bot that has not answered for five minutes, so it starts again; a `Restarts` line in `status`; the risk service counts only a reconciliation that succeeded after it started itself.
- **Technical decisions:** `unless-stopped`, so `stop` stays a stop. A failure is counted and shown, not hidden. The five minutes and the limits are operating values, not trading limits.
- **Entries after a restart:** the wait for a reconciliation existed (S4-12), but if the whole stack was back within two minutes, the last success from before still counted. Now the entry is refused with `reconciliation_pending` until the next check, at most a minute. It only adds refusals. Test: `test_after_the_service_starts_only_a_later_check_lets_an_entry_through`.
- **Files changed:** `infra/compose/compose.yaml`, `risk/src/riskengine/app.py`, `engine/launcher/__main__.py`, `scripts/afrikafx.py`, `.github/scripts/local_start_check.py`, their tests, two runbooks, this file.
- **Tests executed (local, VERIFIED):** 1,221 engine and tool tests passed, 4 skipped (testnet), and all 772 risk tests with a real database. The real database and Redis containers were ended with `kill -9` and came back healthy with a count of 1; after `stop` they stayed stopped.
- **NOT VERIFIED until CI runs:** `local-start` now ends each of the eight services in turn, fills the backend's memory, and restarts Docker once with every halt set and once with none.
- **Security findings:** none. No new port, secret or permission.
- **Known limitations:** the testnet reconciler that writes these runs is #327. Windows and a real reboot are not tested. The 72-hour run needs the owner's laptop, so **#332 stays open**.
- **Outstanding dependencies:** #333 (this is stacked on it); independent review; the owner's "merge N" (critical).
- **Next recommended task:** S6-16 (#334), local heartbeats and alerts.


## 2026-12-26 S4-17 Part B (#297) and S4-18 (#298): the Risk Management and Positions pages (Claude Web, cloud session)
- **Objective:** the owner sees how close an account is to each limit, and whether every open position has its stop.
- **Implementation completed:** `/risk` (halts and pauses, equity, daily loss used, distance to the floor, limits, stops, exposure, recent risk events) and `/positions` (pair, stop, unrealised result, quantity, cost, price). Both are links in the menu. They read the two endpoints of Part A every 30 seconds.
- **Technical decisions:** the browser works out no figure: it groups thousands and moves the decimal point of a fraction, on the text it received, and never rounds. Null reads "UNAVAILABLE" with the API's reason. Only the state `confirmed` looks calm; a missing stop, an unknown stop and any state this page does not know get a banner above the figures and a warning in the row. A position's stop stays visible on a phone; the other columns move to its details. Limits are named platform maximums, with the line that a limit is not a guarantee.
- **Files changed:** `web/src/features/{risk,positions}/`, `web/src/app/(app)/{risk,positions}/`, `web/src/api/reads.ts`, `web/src/lib/{money,useAccountRead}.ts`, `web/src/components/{Figures.tsx,components.css}`, `web/src/features/shell/nav.ts`, their tests, `web/e2e/risk-positions.spec.ts`, `docs/brand/DESIGN_SYSTEM.md`, this file.
- **Tests executed (local, VERIFIED):** 926 web tests and lint pass on main at #404; types and build passed together with Part A. Tests cover halted, paused, old, unavailable, no position and each stop state. Pictures at 1440, 1024, 375 and 320 px in both themes: no page wider than the screen.
- **Security findings:** none. No change to the proxy, the API client, session or role logic, or any backend file. No browser storage. No new package.
- **Known limitations:** no stricter limit per account exists, so the page says none is set. The unrealised result does not include the fee of selling. NOT VERIFIED: `web/e2e/risk-positions.spec.ts` (runs in CI only).
- **Outstanding dependencies:** Part A and TD-60 (#416) first; independent review; the owner's "merge N".
- **Next recommended task:** the accessibility checks and reference pictures (#288) take in both pages.

## 2026-12-26 S4-26 Part B (#331): the Trading signals page (Claude Code, cloud session)
- **Objective:** the owner sees each time the practice bot's strategy wanted to buy, and why it did or did not.
- **Implementation completed:** `/signals` lists the recorded signals, newest candle first, with the outcome, the order's own state for an approved signal, every reason in plain words, prices, stop, strategy version and source. A menu link stands beside "Not trading because".
- **Technical decisions:** "Approved" and the order's state are separate, because an approval is not a trade. An unknown reason or state is shown as it came. A failed or unreadable answer says so and is never an empty list. The read goes through the shared request wrapper, so the page does not hold off the idle sign-out.
- **Files changed:** `web/src/features/signals/`, `web/src/app/(app)/signals/page.tsx`, `web/src/api/reads.ts`, `web/src/features/{orders/Orders.tsx,orders/view.ts,gate/view.ts,shell/nav.ts}`, tests, `web/e2e/signals.spec.ts`, this file.
- **Tests executed (local, VERIFIED):** web suite 871 passed; lint, types and production build passed; seen in Chromium with made-up answers at 320, 375 and 1440 px in both themes, no console error and no sideways scrolling. NOT VERIFIED until CI: `e2e/signals.spec.ts` against the seeded stack.
- **Security findings:** none. No strategy parameter or indicator value is served or shown (A32); another account answers 404. No package added.
- **Known limitations:** practice accounts only, as in Part A. The page is read once per visit and does not refresh itself.
- **Outstanding dependencies:** Part A, #293 (the shared reads file), an independent review and the owner's "merge N".
- **Next recommended task:** S2-15f (#288), the reference pictures.

## 2026-12-26 TD-61 (#417): a random request ID no longer looks like a card number (Claude Code, cloud session)
- **Objective:** the `dast` check fails only for a real finding.
- **Implementation completed:** a generated request ID is the same random UUID in four groups of 8 characters, so at most 8 digits can stand in a row. The shortest card number that ZAP looks for has 12.
- **Files changed:** `api/src/tradeapi/errors.py`, `api/tests/test_api_errors.py`, the ticket and the backlog.
- **Tests executed (VERIFIED, local):** 1,737 API tests passed and 1 failed in the full run (it expected the old 32 characters). After its correction the 75 tests of the error model and the log pass, with lint and types. With `main` at `7612b93` merged in, all 1,842 API tests, lint and types pass.
- **Security findings:** none. All random bits are kept. The ZAP rule and `zap_gate.py` are unchanged, and an ID that a caller sends is accepted as before.
- **Known limitations:** the cause of the red check on PR #407 is INFERRED: the stored ZAP report was not opened.
- **Outstanding dependencies:** none: the owner wrote "merge 418" on 27 Dec 2026.
- **Next recommended task:** the open pull requests of the security lane.

## 2026-12-25 TD-37 (#268): no entry above the price its risk was approved at (Claude Web, cloud session)
- **Objective:** the loss at the stop never passes the approved 0.5%, even if the price rises between the approval and the order.
- **Implementation completed:** an approval's answer carries `entry_price`, the price it was sized at. The bot's risk client refuses an entry at any higher price (`rate_above_approved_price`), with no tolerance, and an answer without a readable price (`approval_incomplete`). The approval is then spent; the next loop asks again.
- **Owner's decision:** #268 no longer waits for A61 (25 Dec 2026, 10:49 UTC).
- **Files changed:** `risk/src/riskengine/{app,contracts}.py`, `engine/strategy/risk_http.py`, tests, RISK_ENGINE_ARCHITECTURE.
- **Tests executed (VERIFIED, cloud session):** see the PR.
- **Security findings:** none. No limit, sizing or exit changed. The answer stays signed.
- **Known limitations:** the bot and the risk service must be updated together: an older risk service sends no price, so every entry is refused (fail closed).
- **Outstanding dependencies:** independent review; the owner's "merge N" (critical: entry path).
- **Next recommended task:** #277 Part B.

## 2026-12-26 S6-15 (#333): encrypted local backups, and a restore that is proven (Claude Web, cloud session)
- **Objective:** one wrong command or a failed disk no longer loses all state.
- **Implementation completed:** `afrikafx backup` (encrypted while it is dumped, read back, 14 kept, logged), `backup --nightly` (Windows Task Scheduler), `restore-check` (the drill, in a temporary database server), `restore` (fills an empty database only; everything comes back halted and signed out), a `Backups` line in `status`, and a backup before `start` updates the tables.
- **Technical decisions:** AES-256-GCM frames with a key per file (HKDF from the new `BACKUP_KEY`); the approved `cryptography` package, no new dependency. The check compares a hash of every table, not only ledger totals; market candles by count. The drill uses a new server from the same pinned image, so it also proves the roles and grants. Erasures made after the backup come from newer backups and the database in use.
- **Review changes (Claude Web, 26 Dec 2026):** a restore halts every scope at L2 or keeps its higher level (audited), ends all sessions and remembered devices, works in a second database so that a failure can be repeated, and names every newer backup it could not read.
- **Files changed:** `scripts/{afrikafx,afrikafx_backup}.py`, `.github/workflows/ci.yml` (the new tests also run on Windows), `.github/scripts/local_start_check.py`, `engine/tests/{test_backup_tool,test_local_stack_tool}.py`, `infra/compose/.env.example`, five documents, this file.
- **Tests executed (local, VERIFIED):** 82 tool tests passed. A real drill in this session: 39 tables with 201,310 rows (1,000 ledger rows, 301 audit rows) restored identical in 6 seconds, one person erased again; a shortened file, a database in use and a stopped database were each refused. A restore that failed after the tables were in left the database empty, and the next one succeeded; it raised the cleared halt, kept two at L3 and left no session open. The CI `local-start` job now repeats this on the whole stack, deletes the database and brings it back; the owner then signs in again, because a restore ends every session.
- **Security findings:** none open. The dump is never on disk in plain form; no key, password or row is printed or logged; the folder must be outside Git.
- **Also fixed:** a random failure of the CI practice run (seen on #337). "Equity was known at that moment" compared the last recorded equity with prices up to ten seconds newer. It now checks that equity was known, then waits up to 20 seconds for the next round to match the books.
- **Known limitations:** the Windows nightly task is tested as a command only, NOT VERIFIED on Windows. The practice bot's own trade list is not in the backup. An erasure made after the newest backup is unknown if the database is lost.
- **Outstanding dependencies:** independent review; the owner's "merge N" (critical: key and personal-data material); the owner's own first `backup` and `restore-check`.
- **Next recommended task:** S6-14 (#332), the local stack runs unattended.

## 2026-12-26 S4-26 Part A (#331): every entry signal of the practice bot is recorded once, with what became of it (Claude Web, cloud session)
- **Objective:** the owner can see what the bot wanted to do and why it did or did not trade. Part A is the record and its read; Part B is the page.
- **Implementation completed:** migration 0033 (`trading_signals`, written only through `trading_signal_record`, read only through `trading_signal_page`); `POST /v1/practice/signals` on the risk service; the strategy base records each entry signal of a loop on the next one (approved, refused or not asked, with a fixed reason word); `GET /api/v1/accounts/{account_id}/signals`.
- **Technical decisions:** one row for each strategy, configuration version, pair and candle. The link to the decision is the bot's own request id, never a match on price or time. "Not asked" never replaces an answer and a refusal never replaces an approval; a second approval in the same candle (the first entry was cancelled) replaces the first. A refusal shows the risk service's own reasons, those of the first refusal with that answer. The API reads through a function, so it still has no access to `risk_approvals`.
- **Files changed:** `db/migrations/versions/0033_trading_signals.py`, `risk/src/riskengine/{app,contracts,practice}.py`, `engine/strategy/{base,guards,risk_client,risk_http}.py`, `api/src/tradeapi/{app.py,orders/routes.py,orders/signals.py}`, `api/openapi.json`, `web/src/api/schema.ts`, `risk/e2e/practice_run.py`, tests, three architecture documents, this file.
- **Tests executed (local, VERIFIED):** risk 790, database 898, API 1,719, engine 1,211 passed (4 skipped: testnet key); strategy base in the pinned Freqtrade 112 tests, of which 17 need Binance's public data and cannot run in this session (CI runs them); the practice run end to end, all checks passed, with four new ones on the signals (its first run found that a stopped bot lost its last loop; fixed).
- **Security findings:** none. Forced row-level security, no table grant to any service, cross-account tests on the table, both functions, the route and the risk service. No parameter or indicator value is stored or served (A32).
- **Known limitations:** practice accounts only: a testnet bot has no signal source yet. The bot records its last loop when it is stopped normally; if it is killed, that loop's signals are lost unless it is back within the candle (an entry it made then shows as `outcome_unknown`). While the risk service is down the bot keeps up to 200 records in memory and a restart loses them. The page (Part B) is not built, so #331 stays open.
- **Outstanding dependencies:** independent review; the owner's "merge N" (critical: strategy code, access policy, migration). 0033 follows 0032 (TD-54) since 26 Dec 2026.
- **Next recommended task:** S4-26 Part B, the Trading signals page.





## 2026-12-25 S2-12 Part B (#46): threat model of the screens, header review and the package for O7 (Claude Code, cloud session)
- **Objective:** every Phase 2 screen and API route is in the threat model, and the external review can start as soon as a reviewer is named.
- **Implementation completed:** THREAT_MODEL section 6 (30 rows, and a map of every route), Part B of the Phase 2 review, and `external-review-package.md`. Documents only.
- **Files changed:** `docs/security/THREAT_MODEL.md`, `docs/reports/SECURITY_REPORTS/`, the S2-12 and TD-55 tickets, `BACKLOG.md`.
- **Tests executed (VERIFIED, local):** on the branch with every screen merged in, 258 cited tests looked up by script, 0 missing, and every API route is in the route map. Headers measured on a production build on one computer; NOT VERIFIED behind TLS.
- **Update on `main` at `d3f0ec4`:** 291 cited tests looked up with 0 missing, every API route in the map, lint, types and the build pass.
- **Security findings:** one, by class: TD-55 (#382). Not fixed here.
- **Known limitations:** an internal review by the same AI that wrote the code. **O7 is not named**, so the package is prepared, not sent.
- **Outstanding dependencies:** none for the merge: the owner wrote "merge 411" on 26 Dec 2026.
- **Next recommended task:** TD-55 (#382).

## 2026-12-25 S2-21 (#294): the activity log (Claude Code, cloud session)
- **Objective:** users can read who did what and when in their own account.
- **Implementation completed:** page `/activity` (menu item Activity Logs) on the shared table, with type and date filters kept in the address and "Show older"; two read routes with paging, type and time filters; a catalogue that describes each event and lists the only details shown. No migration.
- **Files changed:** `web/src/features/activity/`, its page and menu entry, `web/e2e/activity.spec.ts`, `api/src/tradeapi/audit/`, `api/tests/audit/`, API schema; documents.
- **Tests executed (VERIFIED, local):** cross-account, platform-only, forbidden fields, paging, filters, and no write possible; the RBAC matrix; types and lint; 547 web unit tests. The browser test passed in Chromium against the running API; the events in it are given by the test.
- **Update on `main` at `6dcd3c6`:** 1,841 API and 857 web tests, lint, types and the build pass.
- **Security findings:** none.
- **Known limitations:** a user's own sign-ins are platform events and are not in the account's log. No index by account: reading slows down when the log holds very many rows.
- **Outstanding dependencies:** none for the merge: the owner wrote "merge 410" on 26 Dec 2026.
- **Next recommended task:** S2-12 Part B (#46).

## 2026-12-25 TD-54 (#381): a one-time link for a forgotten password (Claude Code, cloud session)
- **Objective:** a person who forgot their password gets back in, with a link the platform owner makes (the owner's choice, 25 Dec 2026).
- **Implementation completed:** two routes, migration 0032 (table `password_resets`), "Reset password" on the Users page, the public page `/reset`, a hint on the sign-in page. Details in SECURITY_CONTROLS 5.4.
- **Files changed:** `api/src/tradeapi/admin/password_reset.py`, `api/src/tradeapi/{auth,owner}/`, `db/migrations/versions/0032_password_reset_link.py`, `web/src/features/{password-reset,invitations,auth}/`, `web/src/proxy.ts`, tests, documents.
- **Tests executed (VERIFIED, local):** database tests 867 passed; administration, access and owner tests 993 passed; sign-in tests 211 passed; the other API tests 550 passed and 1 failed (the pinned session contract did not know the field of #322; corrected on that branch, 7 passed after); web 583 passed, lint, types and build; browser test `password-reset.keys.spec.ts` passed in Chromium with real signatures. Screens checked at 390 and 1440 px.
- **Independent review (`88f3fe1`, 25 Dec 2026):** one change required and made: every change of a sign-in now takes the same lock (0030). After it: sign-in, access, administration and owner tests 1,183 passed; database tests 870 passed.
- **Update on `main` at `42c2cfc`:** 1,777 API, 915 database and 779 web tests, lint, types and the build pass.
- **Security findings:** none. ASVS 2.5.2, 2.5.3, 2.5.4 and 2.5.6 pass; 2.5.5 (tell the person) stays open with 2.2.3 in #254 Part C.
- **Known limitations:** a lost authenticator is not covered. The 24-hour life is a proposal the owner accepts by merging. The platform owner must check by hand that the request is really from that person. NOT VERIFIED with a physical key.
- **Outstanding dependencies:** none for the merge: the owner wrote "merge 407" on 26 Dec 2026.
- **Next recommended task:** S2-12 Part B (#46).

## 2026-12-25 S2-13b (#110): invitation, joining and user screens (Claude Code, cloud session)
- **Objective:** the platform owner invites, disables, enables and erases a person from the dashboard, and an invited person creates their own login in the browser.
- **Implementation completed:** `/users` in the admin view (invitation form, link shown once, users list by status only) and the public page `/invite`. Every owner action uses the step-up dialog; erasing states what is destroyed and what is kept (A48). The security-key page moved into the page shell and has a menu entry. No API change.
- **Files changed:** `web/src/features/{invitations,security-keys,shell}/`, `web/src/api/`, `web/src/proxy.ts` (`/invite` opens without a session), pages, tests, `SECURITY_CONTROLS.md` 5.4, `RUNBOOK.md` 8.2, `BROWSER_TESTS.md`.
- **Tests executed (VERIFIED, local):** web suite 559 passed, with lint and types; browser test passed in Chromium with real signatures: invite, join, sign in, a reused link refused, disable (next request 401), erase, and the refusals. Screens checked at 390 and 1440 px.
- **Update on `main` at `5c57fbb`:** 1,737 API, 899 database and 770 web tests pass, lint, types and the build pass.
- **Security findings:** none. The token never reaches a server log or the page's address after opening; an account-only user sees no owner action and gets 403.
- **Known limitations:** the authenticator key is typed by hand or opened on the phone; a QR picture would need a new package. No screen yet for viewer grants or for disabling an account (not in S2-13b's scope). NOT VERIFIED with a physical key.
- **Outstanding dependencies:** none for the merge: the owner wrote "merge 406" on 26 Dec 2026.
- **Next recommended task:** S2-12 Part B (#46).

## 2026-12-25 TD-31 Part A (#254) and S2-23 (#380): change password and the Settings page (Claude Code, cloud session)
- **Objective:** a signed-in person changes their own password, on one page that also leads to their other security pages.
- **Implementation completed:** `POST /api/v1/auth/password`, migration 0031 (one function, no table change), the page `/settings`. Details in SECURITY_CONTROLS 5.1.
- **Files changed:** `api/src/tradeapi/auth/`, `db/migrations/versions/0031_password_change.py`, `web/src/features/settings/`, `web/src/api/`, `.github/scripts/e2e_seed.py` (a fourth throwaway user), tests, the TD-31, S2-23 and TD-54 tickets, `BACKLOG.md`.
- **Tests executed (VERIFIED, local):** sign-in and access tests 1,035 passed; other API tests 851 passed; database tests 643 passed; web 316 passed, lint, types and build pass; seed test 34 passed; browser test `password.spec.ts` passed in Chromium (3 with the sign-ins).
- **Update on `main`, with #394, #395 and #389 in:** 1,737 API, 899 database and 747 web tests, lint, types and the build pass.
- **Security findings:** none new. ASVS 2.1.5, 2.1.6 and 3.3.3 now pass; 2.1.7, 2.2.3 and 2.8.5 stay open (Parts B and C).
- **Known limitations:** common passwords are not screened (Part B).
- **Outstanding dependencies:** none for the merge: the owner wrote "merge 403" on 26 Dec 2026.
- **Next recommended task:** TD-54 (#381), the forgotten-password link the owner chose.

## 2026-12-25 TD-57 (#386): a screen to set the practice account's starting balance (Claude Code, cloud session)
- **Objective:** the platform owner sets the practice account's starting balance in the dashboard, so that the practice account can start on their own computer.
- **Implementation completed:** page `/practice-balance`, listed in the admin view only, on the merged S4-03 API, which is unchanged. The amount is the practice bot's own wallet and is not typed, because another amount could not be corrected and the practice books would never start. The label is always `simulated`. The confirmation names the account, its ID, the amount and the floor.
- **Files changed:** `web/src/features/practice-balance/`, its page, `web/src/api/security.ts`, `web/src/features/{security-keys,shell}/`, `web/e2e/practice-balance.keys.spec.ts`; the guide, the ticket and the backlog.
- **Tests executed (VERIFIED, local):** 556 web unit tests, types and lint pass. The browser test passed in Chromium against the running API: set once, stored as 1000 with the label `simulated` and a floor of 900, and the second attempt refused.
- **Update on `main` at `cf37803`, with #385 and #394 merged in:** 557 web unit tests, types and lint pass; the practice-balance and menu browser tests pass in Chromium.
- **Update on `main` with #394, #401 and #402 in:** 739 web unit tests, types, lint and the build pass.
- **Security findings:** none. The API checks the role, the view, the proof and "once". No limit changed (0.5%, 2%, 10%).
- **Known limitations:** the page cannot say beforehand that a balance is already set, because no read exists in the admin view; the API refuses the second attempt.
- **Outstanding dependencies:** none for the merge: the owner wrote "merge 395" on 26 Dec 2026.
- **Next recommended task:** the practice run on the owner's computer.

## 2026-12-25 TD-41 (#322): enter and leave the admin view in the dashboard (Claude Code, cloud session)
- **Objective:** the platform owner opens the admin view and Backtests from the dashboard, with a fresh authenticator code, and returns.
- **Implementation completed:** a control in the account menu, drawn only for a platform role, with a code dialog for `POST /api/v1/auth/context`. A switch loads the dashboard again, so nothing of the previous view stays in the page.
- **Difference from the ticket:** it puts any API change out of scope, but the browser had no way to know who holds a platform role. `GET /api/v1/auth/session` gains one read-only field, `admin_view_available` (true or false, about the caller only). No route, role or permission changed.
- **Files changed:** `web/src/features/{admin-view,shell}/`, `web/src/api/`, `api/src/tradeapi/auth/routes.py`, `api/openapi.json`, `.github/scripts/e2e_seed.py` (a third throwaway user, the platform owner), tests, `SECURITY_CONTROLS.md` 5.2, `BROWSER_TESTS.md`.
- **Tests executed (VERIFIED, local):** web suite 501 passed, with lint and types; sign-in and permission suites of the API 965 passed on a fresh database; browser test passed: a wrong code changes nothing, then into the admin view, Backtests, and back.
- **Update on `main` at `d7ef79d`:** 1,051 sign-in and permission tests and 668 web tests, lint and types pass; the admin-view and menu browser tests pass in Chromium.
- **Security findings:** none. An account-only user is not offered the control and the API answers 403.
- **Known limitations:** the owner's admin view has no account data by design.
- **Outstanding dependencies:** the owner's "merge N" (critical: sign-in code and a CI workflow line).
- **Next recommended task:** S2-13b (#110).

## 2026-12-25 S2-16 Part B (#277): no new risk while the environment is unverified (Claude Web, cloud session)
- **Objective:** the bot takes no new risk when the platform cannot prove which environment it is in, and can always reduce risk.
- **Implementation completed:** the risk service checks the environment on every decision, right after the halt, with the same reader the API uses. Unverified refuses the entry with `environment_unverified` and the reasons. A table says which actions add risk; the order-path tickets reuse it, and the rules for cancelling and reducing are now acceptance criteria of S4-08, S4-10, S4-11, S4-15 and S6-05.
- **Files changed:** `libs/tradecore/src/tradecore/environment_source.py`, `risk/src/riskengine/{environment,pipeline,app}.py`, `api/src/tradeapi/environment.py`, `risk/Dockerfile`, `infra/compose/compose.yaml`, `risk/e2e/`, tests, docs.
- **Tests executed (VERIFIED, cloud session):** see the PR.
- **Security findings:** none. The check can only refuse. No limit, halt or exit changed.
- **Known limitations:** entries are the only exposure-increasing action the service decides today. A refusal's row holds the environment's reasons; for any other decision the environment is in the log line only, because `risk_approvals` has no column for it.
- **Outstanding dependencies:** the owner's "merge N" (critical: risk engine).
- **Next recommended task:** S2-15d, the environment indicator (dashboard lane).

## 2026-12-25 TD-38 (#318), Phase 4 run 5 backend 3: caller keys, compose wiring (K-3), account status in single-key mode (K-4), counters (K-5) (Claude Code)
- **Objective:** make TD-33's per-account caller keys usable in the local stack, refuse a disabled account in single-key mode too, and count both 403 refusals on both endpoints.
- **Implementation completed:** K-4: `/v1/approvals` and `/v1/halt-check` read `risk_account_active` in both modes (with the shared key, for the account the body names): disabled or unknown is 403 `account_disabled`, nothing decided or recorded; unreadable is 503 (refuse). Order of checks otherwise unchanged (body limit, signature, body, mismatch, status, then the decision); a body with no readable account id reads no status and is refused as before. K-5: `/v1/approvals` counts `account_mismatch` and `account_disabled` in `auth_failures`, as `/v1/halt-check` does. K-3: a new override file `infra/compose/compose.caller-keys.yaml` switches the local stack to per-account keys: it mounts the map named by `RISK_SERVICE_KEYS_FILE` as a secret for the risk service only and replaces the bot's `RISK_SERVICE_KEY` with its own `RISK_BOT_KEY` and `RISK_SERVICE_KEY_ID` with `RISK_BOT_KEY_ID`; a missing name stops compose. Without the override, `compose.yaml` is unchanged and single-key mode works as before. Compose has no "otherwise" form, so a single-file switch could have given the bot the shared key with the map on; the override cannot.
- **Files changed:** `risk/src/riskengine/app.py`, `infra/compose/compose.caller-keys.yaml` (new), `infra/compose/.env.example`, `risk/tests/test_caller_keys.py`, `risk/tests/test_caller_keys_db.py`, `risk/tests/test_compose_caller_keys.py` (new), the status stub added to the fixtures of `test_halt_check.py`, `test_response_signature.py`, `test_pre_trade.py`, `test_exposure_caps.py`, `test_contract_notations.py`, `test_risk_auth.py`, `test_risk_contract.py`; `docs/security/SECRETS_MANAGEMENT.md` 6.2 and the variables table, `docs/operations/RUNBOOK.md`, this file.
- **Tests executed (VERIFIED, local, worktree code on the import path):** `risk/tests` 511 passed, 6 skipped (the DB tests); `engine/tests -k "risk or strategy or base"` 351 passed. Mutation checks, each caught: K-4 halt-check guard back to caller-only (2 fail), K-4 approvals guard back to caller-only (1), K-5 mismatch count removed (2), K-5 disabled count removed (2), the counter not passed in (4), the override's bot-key replacement removed (2). Compose renders in both modes (`docker compose config`, throwaway values, empty env file). ruff, format, `mypy --strict`, bandit, semgrep (exit 0), governance check (0 problems).
- **Correction (25 Dec 2026, after CI on `3224375`):** the first database run was CI's, and 3 tests failed: `test_an_unknown_account_is_halt_unknown`, `test_a_database_failure_is_503_refuse` and `test_an_unknown_account_cannot_be_recorded_and_is_refused` still expected the answers from before K-4. No service code changed. Each now asserts the exact K-4 answer (403 `account_disabled` for an unknown account; 503 `internal_error` when the status cannot be read), and each original assertion is kept with the status read as active, so the halt-unknown and not-recorded paths stay covered. The database files were then run locally on a throwaway database, on this branch with `main` (`e07614d`) merged in; results are in the PR.
- **Not verified locally:** starting the stack in per-account mode with a throwaway map: NOT VERIFIED.
- **Security findings:** none. No key, key id or mapping in Git or a log; tests use throwaway values. The change only adds refusals.
- **Known limitations:** in single-key mode an account that does not exist is now refused as `account_disabled` (before, by the halt read); both refuse. `.\afrikafx.cmd start` runs single-key mode only. The status check adds one database read per request in single-key mode.
- **Outstanding dependencies:** CI, Claude Web's review, the owner's "merge N" (critical: risk service, key handling). The stack start in per-account mode, once the recording ends.
- **Next recommended task:** #72 S4-14 Part C, adversarial tests.

## 2026-12-24 #12 (CO-8a section 12), Phase 4 run 5 backend 1: M19 probe script hardening (Claude Code)
- **Objective:** make `spikes/m19/stop_orders.py` safe to run once the owner authorises named M19 cases: the eleven fixes of CO-8a section 12 (the proposal is on PR #206's branch), each unit-tested with a mocked transport. The probe was **not run**.
- **Implementation completed:** `probe --case <IDs>` runs only the given cases, always in the section 6 order (T1, T4, T2, T3, T8, T5, T6, T7, T9). Unknown IDs and a case without the cases it needs are refused before any request; T1 also needs T7 and T2 needs T6, the cases that undo them. Client IDs are `m19-<UTC time><4 hex>-<case>`. Q and every sell-back come from the free-BTC increase over P2, never `executedQty`. The `finally` cleanup cancels this run's open orders, sells the gain back, checks `openOrders` and reconciles (R1 to R3); if that fails, exit 2 and `CLEANUP REQUIRED` with the client IDs. Every request is checked before a socket opens: host allowlist (pinned by a test to `engine.execution.hosts.ALLOWED_HOSTS`), eight method and path pairs, parameters per route and order type, BTCUSDT only, `quoteOrderQty` fixed at 20, at most 8 placements and 1 cancel-replace. Redirects are never followed. The output keeps allowlisted fields only. Section 10: a placement with no answer, a 5xx or "status unknown" is never re-sent, but queried 3 times over 10 s. P0 (filters, minNotional, PERCENT_PRICE_BY_SIDE) and P2 (30 USDT free, no open orders) stop the run before any order. New read-only `check [--baseline <probe output>]`. Stdlib only, no new dependency.
- **Files changed:** `spikes/m19/stop_orders.py`, `engine/tests/test_m19_probe.py` (new), `docs/development/DEVELOPMENT_SETUP.md`, this file.
- **Tests executed (VERIFIED, local, no network):** `engine/tests/test_m19_probe.py` 94 passed; with `test_order_boundary.py` 202 passed; full `engine/tests` 787 passed, 4 skipped (owner-only testnet tests). Mutations, each caught: placement count removed (11 fail), redirects followed (1), R1 cancel removed (2), redaction removed (2), host check removed (7). The section 11.3 grep over `spikes/m19` finds no match (also a test). `ruff`, `ruff format`, `mypy`, no-float check, Bandit (B107 fixed in code, not suppressed), Semgrep `p/python` and `p/secrets`, governance check: clean.
- **Security findings:** none open.
- **Revision of 25 Dec 2026 (the owner's review of PR #343; VERIFIED, local, no network, probe not run):** (1) a key or secret holding a CR, LF, space, control or non-ASCII character is refused before any request, naming the variable and never the value; a `ValueError` from building a request becomes a `GuardError` without its message, and `main` prints only the type name of any other error, so http.client's "invalid header value" text can no longer quote the key. (2) T4 tolerates only HTTP 400 `-2010` "Stop price would trigger immediately."; T8 only `-2010` "Duplicate order sent."; T6's first cancel only `-2011` "Unknown order sent." and then only when the order reports `PARTIALLY_FILLED` or `FILLED`; T6's repeat cancel only `-2011` "Unknown order sent."; T2 counts as a refusal for ADR-010 only as HTTP 400 `-2010` with a message other than insufficient balance, duplicate or immediate trigger. Every other error stops the run and the cleanup runs. (3) a 200 from `openOrders` that is not a list of objects, and an account answer without a balances list, stop the run (exit 2 if it happens in the cleanup) and `check` exits 1; neither is ever read as "no orders". (4) T5 after a lost answer: the new stop found by query becomes the tracked stop (T6 cancels it, not T2's); not found, T2's stop is queried and tracked again; found already filled, the run stops. (5) every sell-back (T7, T9x, R2) is capped at the BTC this run's buys added (the free-BTC gain, never above `executedQty`) less what it has already sold, counted before sending; BTC from elsewhere stays and R3 reports CLEANUP REQUIRED. Tests: `test_m19_probe.py` 161 passed (67 new); the new tests run against the previous script give 60 failures across all 17 new test functions; full `engine/tests` 1058 passed, 4 skipped. ruff, ruff format, mypy --strict, bandit (exit 0), semgrep 1.188.0 p/python + p/secrets (exit 0), governance check (765 files, 0 problems).
- **Second revision of 25 Dec 2026 (the owner's instruction on PR #343; VERIFIED, local, no network, probe not run):** T4 accepts either immediate-trigger text, "Order would trigger immediately." or "Stop price would trigger immediately.", still only as HTTP 400 `-2010`; `is_stop_refusal` excludes both, so neither counts as a T2 refusal for ADR-010. This replaces the single T4 text in item (2) above. CO-8a sections 6 and 12 now name both texts, as the owner approved on 25 Dec 2026. Tests: `test_m19_probe.py` 171 passed (10 new); removing the new text from the script fails 2 of them. Full `engine/tests` on Windows: 1199 passed, 4 skipped, 9 failed, all in `test_launcher.py`, which this PR does not touch. ruff, ruff format, mypy, bandit and the governance check: clean.
- **Known limitations:** (1) CO-8a names preconditions P0 to P3 but defines no P3; P0 and P2 are in the script, P1 is `engine.keycheck`. (2) Fix 4 says the T4 refusal is the only tolerated error, but section 6 also expects refusals from T8 (duplicate) and from T6's repeat cancel; each is tolerated only with its documented code and message (revised 25 Dec, below). A T2 refusal follows section 10: sell back (T7), then stop with exit 1. (3) R3 requires free BTC within one `stepSize` of P2. With the fee taken in BTC, T1 plus T9 can leave more dust than that and exit 2, so the owner checks rather than the script hiding it. (4) ADR-010 and CO-8 still show the old `probe` command; the AC9 docs PR after the run updates them. (5) Behaviour against the real testnet is NOT VERIFIED until the owner's authorised run.
- **Outstanding dependencies:** a backend slot (free: #317 holds one), CI, Claude Web's review, the owner's "merge N" (critical: exchange integration). Then the owner's written authorisation of named cases (CO-8a section 14) and the run on the owner's laptop.
- **Next recommended task:** TD-39 (#319), cancel on halt H-3 to H-5.

## 2026-12-25 TD-56 (#383): the one-command start runs the practice account's service (Claude Code, cloud session)
- **Objective:** `afrikafx start` starts and checks the service that records the practice account's prices and balance.
- **Implementation completed:** when the owner's account has a `simulated` starting balance equal to the bot's `dry_run_wallet`, the tool gives that account to the bot and the service and starts the service; otherwise it starts neither with the account and says what is missing. `status`, `stop` and `logs practicefeed` cover it.
- **Technical decisions:** bot and books get the same account or none, so they cannot disagree. The tool only reads the balance: it never sets one, approves a strategy or clears a halt.
- **Files changed:** `scripts/afrikafx.py`, `engine/tests/test_local_stack_tool.py`, `.github/scripts/local_start_check.py`, `.github/workflows/ci.yml` (log and clean-up commands), guides, ticket.
- **Tests executed:** `test_local_stack_tool.py` 60 passed, ruff and mypy clean (VERIFIED, local). CI `local-start` (VERIFIED on `a68df47`; its last check then read the bot's log, which could scroll away, and now asks the bot itself): without a balance the service is not started and the report says why; with one it is healthy and records equity, every halt stays, the bot reports no approved configuration, and a stop and start keeps it.
- **Security findings:** none.
- **Known limitations:** no dashboard screen sets the starting balance yet. Entries stay refused: no approved strategy or gate thresholds (#64). NOT VERIFIED on the owner's Windows laptop.
- **Outstanding dependencies:** the owner's "merge N" (critical: CI workflow).
- **Next recommended task:** #335 Part A, browser tests of a practice trade.

## 2026-12-25 S4-14 Part C (#72), Phase 4 run 5 backend 4: adversarial tests for caller keys, halt answers, cancel on halt and the ledger (Claude Code)
- **Objective:** attack the work merged since Part B, from an attacker's point of view; tests only.
- **Implementation completed:** caller keys (TD-33) and the halt check's request id (TD-36): other notations of an account id, an account named twice, two key ids, a captured request turned on another account, replayed or nearly matching halt answers. Cancel on halt (S4-07b): random mixes of entries, exits, stops, listed orders and two accounts; random exchange failure schedules. Capital ledger (S4-13 Part A): repeated runs over random trade histories; money missing from the exchange.
- **Files changed:** `risk/tests/test_adversarial_caller_keys.py`, `engine/tests/test_adversarial_part_c.py`, `db/tests/test_adversarial_halt_cancel.py`, `db/tests/test_adversarial_ledger.py` (all new), this file.
- **Tests executed (VERIFIED, local, throwaway database at migration 0026):** 26 + 8 + 16 + 7 = 57 passed. One mutation check per control is listed in the PR.
- **Security findings:** the permission gate and reconciler parts are **not in this PR**. Work on them stopped and was reported to the owner, as the run's instructions require. Nothing is skipped or marked as an expected failure here.
- **Known limitations:** #72 stays open: the gate and reconciler parts, and the separate required CI job, remain. The cross-account case of cancel on halt is guarded twice (the query and row-level security), so removing one guard alone does not fail a test.
- **Outstanding dependencies:** CI and review; the owner's decision on the held parts.
- **Next recommended task:** the owner's decision on the held parts of #72.

## 2026-12-25 TD-47 (#359): an accepted order with an unreadable answer is never recorded as rejected (Claude Web, cloud session)
- **Objective:** an order the exchange accepted never gets a final state from an answer that could not be read (review of #354).
- **Implementation completed:** `TestnetClient.place` takes an answer as a refusal only when its code is on a fixed list of clear refusals (Binance `errors.md`, read 25 Dec 2026; -1006 and -1007 mean "execution status unknown" and are not on it). An answer that is neither that nor our own order (id and pair compared) proves nothing: on the lookup nothing is sent; on the send the order is only looked up from then on, never sent again, because it may have been taken and the exchange's reads can lag. When the attempts run out `OutcomeUnknownError` leaves the row `new` for the reconciler. `cancel` and the amend are unchanged.
- **Files changed:** `engine/execution/client.py`, `engine/tests/test_execution.py`, `db/tests/test_order_lifecycle.py`, this file.
- **Tests executed (VERIFIED, cloud session):** 21 odd answers on the mocked exchange, each on the send, on the send and every lookup, on the send with the order then absent, and on the first lookup; six clear refusals; one database test. `engine/tests` 1,015 passed, 4 skipped (owner-only testnet tests); order lifecycle and halt tests passed on a fresh TimescaleDB. Ruff, mypy, no-float and Bandit clean.
- **Security findings:** none. No answer body reaches a message or a log.
- **Known limitations:** after a timeout or a 5xx a second send still follows a confirmed absence (rule R2 of #219, unchanged).
- **Outstanding dependencies:** #354 merges first (same file); independent review; the owner's "merge N" (critical: order placement).
- **Next recommended task:** the testnet worker of S4-22 (#327).

## 2026-12-25 TD-50: an order is never sent twice after a timeout (#364) (Claude Web, cloud session)
- **Objective:** a send that got no answer never leads to a second order.
- **Implementation completed:** one call of `TestnetClient.place` sends at most once; after a send without a clear refusal it only looks up. It sends nothing once it has waited 60 seconds. The reconciler expires a `new` row that the exchange does not know only after 2 minutes (the last send, its timeout, the 5-second receive window, 45 seconds for lagging reads and clocks); until then the run is stale and looks again.
- **Technical decisions:** the ticket's first option (never send again) is simpler than trusting an absence after a wait. It also covers a rate-limit answer to the send, so such an entry is missed rather than repeated.
- **Files changed:** `engine/execution/{client,follow,lifecycle,store}.py`, tests.
- **Tests executed (local, VERIFIED; mocked exchange, no order sent):** `engine/tests` 1,020 passed, 4 skipped (testnet key); lifecycle, halt cancel and reconciliation on a real TimescaleDB 69 passed. The tests in which the exchange takes the first send late fail without the change. ruff and mypy clean.
- **Security findings:** none.
- **Known limitations:** an order that never arrived is not repeated, so an entry can be missed. That is the safe failure.
- **Outstanding dependencies:** #362 merges first; an independent review and the owner's "merge N" (critical: order placement).
- **Next recommended task:** #277 Part A.

## 2026-12-25 TD-42 (#344) and TD-45 (#351): the practice books survive a restart and refuse impossible prices (Claude Web, cloud session)
- **Objective:** a practice account keeps trading after the bot restarts at any moment of an entry; a faulty bot cannot book an impossible price; the bot's order list always arrives.
- **Implementation completed (amends ADR-017, Provisional until merged):** the strategy base saves the approved stop and the approval's ids in Freqtrade's database before the order is placed, and places none if it cannot; `practice_fill_record` refuses `price_far_from_market`; the practice feed has its own database role `feed_app` and login `feed_login`; an ignored list of open orders is sent again on every loop, with one warning. From the review of #367: a list from before a report changes nothing (L-1), fills are reported before unfilled exits (L-2), and an exit reported unfilled can still be reported filled (L-3).
- **Technical decisions, OWNER DECISION REQUIRED with "merge N":** the price limits: half to twice the latest bid, a tenth to ten times if bid and fill are over 60 seconds apart. A tighter limit could refuse the real exit of a bot that was off overnight, and the books cannot be corrected afterwards.
- **Files changed:** migration 0029; `db/roles.py`; `risk/src/riskengine/{contracts,practice}.py`; `engine/strategy/{base,guards,risk_http}.py`; `engine/practicefeed/`; `infra/compose/`; `scripts/afrikafx.py`; `risk/e2e/practice_run.py`; tests; ADR-017 and four other documents.
- **Tests executed (VERIFIED, cloud session):** `risk/tests` on a real TimescaleDB 745 passed, coverage 99%; `db/tests` 848 passed and one grants list updated and re-run; `engine/tests` 1,052 passed, 4 skipped (testnet key); in the pinned Freqtrade 103 tests ran, where 17 backtest cases need Binance and run in CI. `risk/e2e/practice_run.py`: every check passed. ruff, mypy (388 files) and governance clean.
- **Security findings:** none. The feed can no longer write an approval, and the risk service no longer writes prices.
- **Known limitations:** the price check stops impossible prices, not optimistic ones. `afrikafx start` provisions the feed's login but does not start the feed yet. The bot and the risk service must be updated together.
- **Outstanding dependencies:** #367 and #376 merge first; independent review; the owner's "merge N" (critical: risk engine, grants).
- **Next recommended task:** #268.

## 2026-12-25 TD-59 (#396): the browser check runs as parts side by side (Claude Code, cloud session)
- **Objective:** the browser check finishes well inside its 30-minute limit, with every browser test it has.
- **Implementation completed:** the `e2e` job is a matrix of five parts: `chromium`, `firefox`, and three that share out the security-key test files. Each has its own stack, users and report. `governance-checks` still needs `e2e`, so one failing part blocks the merge. A script in the `web` job lists the tests of the unsplit run and of the parts and fails when they differ.
- **Files changed:** `.github/workflows/ci.yml`, `web/playwright.config.ts`, `web/scripts/check-e2e-parts.mjs` with its types and unit test, `BROWSER_TESTS.md`, `CI_CD_STRATEGY.md`, backlog, ticket.
- **Tests executed (VERIFIED, local):** the unsplit list is the same 56 tests before and after; the parts hold the same 56 (27 in `chromium`, 26 in `firefox`, 1 with security keys, and the 2 sign-ins in each part); with the tests of the open #395 added, the same 63. The script's unit test fails it on a test in no part, in two parts, and on a part without its sign-in. Times: in the PR's CI run.
- **Security findings:** none. No new permission, secret or action; the sign-in and request limits are unchanged.
- **Known limitations:** four more jobs per run. Two of the security-key parts only sign in until #395 and the later key screens bring their tests.
- **Outstanding dependencies:** #387 merges first (same workflow file); independent review; the owner's "merge N" (critical: CI workflow).
- **Next recommended task:** #335 Part A.

## 2026-12-25 TD-58 (#387): the quality check's tests run side by side (Claude Code, cloud session)
- **Objective:** the required checks finish well inside their limits, so merges do not wait for repeated runs.
- **Implementation completed:** the API suite moved to a new job `quality-api`, the backtest and risk service suites to `quality-services`; `governance-checks` needs both. `quality` keeps its name and everything else.
- **Files changed:** `.github/workflows/ci.yml`, `CI_CD_STRATEGY.md`, `DEFINITION_OF_DONE.md`, backlog, ticket.
- **Tests executed (VERIFIED, local):** a script compared both workflow files: the 13 steps of the old job (names, commands, environment) are the same set in the three jobs, and every other job is unchanged. Test counts and times: in the PR's CI run.
- **Security findings:** none. No new permission, secret, image or action.
- **Known limitations:** two more jobs per run; one may queue when the account's machines are busy.
- **Outstanding dependencies:** independent review; the owner's "merge N" (critical: CI workflow).
- **Next recommended task:** #335 Part A, after #373.

## 2026-12-25 TD-48 (#360) and TD-49 (#361): withdraw a configuration, approve its candle size (Claude Web, cloud session)
- **Objective:** the owner can take a strategy configuration out of force, and the bot trades only on the candle size that was approved.
- **Implementation completed (amends ADR-018, Provisional until merged):** `POST /api/v1/configs/{config_id}/withdraw` (account owner, step-up `strategy_config.withdraw`, audited) ends the configuration in force at once, also while halted. The strategy is then in cash: nothing older returns, a pending approval is cancelled with it, and the same content needs a new approval that waits 24 hours. A proposal must name one of 5m, 15m, 1h, 4h, 1d; the size is in the content hash, another size is a risk increase, the launcher sets it and its check compares it with what Freqtrade loaded. An approval from before names no size: it is read as 5m and its hash stays valid (**for the owner to confirm in the PR**).
- **Files changed:** migration 0028; `api/src/tradeapi/strategies/`, `owner/stepup.py`, `admin/store.py`; `risk/src/riskengine/{app,configuration}.py`; `engine/launcher/`; `risk/e2e/`; tests; generated API schema; ADR-018 and four other documents.
- **Tests executed (VERIFIED, cloud session):** see the PR. The end-to-end run with the real Freqtrade: the approved 5m is used although the strategy says 1d and the settings say 1m; a withdrawal with a position open puts the bot in cash, its stop still closes the position, and a new approval waits 24 hours.
- **Security findings:** none. Withdrawing needs the hardware key and the account's owner; another account's configuration is not found. `risk_app` and `trading_app` get no new right.
- **Known limitations:** no screen yet (S3-09b). The bot changes over within about a minute; from the withdrawal on, the risk service refuses its entries. The downgrade of 0028 refuses once a configuration is withdrawn or names a size.
- **Outstanding dependencies:** #358 merges first; independent review; the owner's "merge N" (critical: grants, risk engine).
- **Next recommended task:** #344 with #351.

## 2026-12-25 S4-23 (#328): the bot runs only the approved strategy configuration (Claude Web, cloud session)
- **Objective:** the strategy, pairs, allocation and parameters the bot uses are exactly the approved configuration in force; with none it stays in cash and says so.
- **Implementation completed (ADR-018, Provisional until merged):** the risk service hands the bot the configuration in force over the signed connection (`POST /v1/strategy-configurations`); `engine/launcher` starts the bot with exactly that, in cash when anything is unclear, and restarts it when the approval changes, keeping positions and stops. The gate compares strategy, version and pair of every request with the configuration in force. The approved allocation can only lower the A72 caps. The bot now runs as soon as its container starts: the owner's approval with the hardware key is the deliberate step.
- **Files changed:** `engine/launcher/`, `engine/strategy/{base,guards,risk_http}.py`, `risk/src/riskengine/{app,configuration}.py`, `risk/src/riskengine/gate/`, `db/migrations/versions/0027_risk_reads_configuration.py` (grants only), `infra/compose/`, `.github/workflows/ci.yml`, `risk/e2e/`, tests, ADR-018 and the architecture and runbook pages. `engine/config_loader.py` and its tests are removed: nothing called it, and its cases are now tested in `risk/tests/test_configuration*.py`.
- **Review (25 Dec 2026):** the decision under the account's lock now reads the time again, so a configuration changed during the decision counts; a two-version tampering test was added.
- **Tests executed (VERIFIED, cloud session):** `db/tests` 819 passed and the exact-grants test updated for 0027, then its file 11 passed; `risk/tests` 700 passed (coverage 98.86%), then 702 after the review fixes; `engine/tests` 952 passed, 4 skipped (owner-only testnet tests); 96 strategy tests inside the pinned Freqtrade, 17 of which need Binance and cannot run here (CI runs them). `risk/e2e/practice_run.py` with the real launcher and Freqtrade: every check passed, among them cash with nothing approved, no trade during the 24 hours, version 1 reported once in force, the change to version 2 with two positions open, and version 1 refused afterwards. The compose service itself: refuses `dry_run: false` with exit code 1, and starts in cash without an account. Ruff, mypy (379 files), no-float, Bandit and the governance check clean.
- **Security findings:** none. The bot still has no database access. Parameters stay in memory only and are in no log (searched in the end-to-end run). The guard runs last and still refuses `dry_run: false`.
- **Known limitations:** the gate still refuses every ordinary entry (thresholds #64, stop-distance limits, and the G2 result has no source yet), so only the end-to-end run, with those stubbed, trades. A configuration in force cannot be withdrawn, only replaced; two strategies in force mean cash. An approval names no candle size: strategies run on their own 5m. The old strategy's exit signals stop when the strategy changes; stops stay.
- **Outstanding dependencies:** independent review, CI, the owner's "merge N" (critical: risk engine, database grants, CI workflow).
- **Next recommended task:** the testnet part of S4-22 (#327), after #319.

## 2026-12-25 TD-39 (#319), Phase 4 run 5 backend 2: cancel on halt, findings H-3, H-4 and H-5 (Claude Code)
- **Objective:** close the three findings of Claude Web's review of #316 in `cancel_entries_on_halt` before the halt watcher (S4-12 Part B) calls it.
- **Implementation completed:** H-4: `ArithmeticError` (so `decimal.InvalidOperation`) joins the unreadable answers, so a number that is not a number fails only that order. H-5: inside the recording savepoint the stored `filled_quantity` is read back after `follow.sync`; below the exchange's `executedQty` it raises `FillsMissingError`, the savepoint rolls back and the order is `unrecorded` with its warning event; the next pass records it once the trades appear. This also covers a partial fill cancelled before its trades are visible, which would otherwise go `cancelled` with the fill lost. H-3: a local `new` order the exchange confirms absent (`-2013`) is counted `not_sent` with an info event (`halt_cancel_not_sent`), never a critical one; its row is unchanged and nothing expires or re-sends it here. A `submitted` order that is absent stays a critical failure. The audit row gains the `not_sent` count.
- **Review fixes (Claude Web, cloud session, 25 Dec 2026):** G-1: an answer of the wrong shape (`AttributeError`) fails only that order. G-2: only the first lookup of a cancel can say an order was never sent (`NotOnExchangeError`); one seen open and then gone is a failure. S-1 (second review): an answer cut short (`http.client.HTTPException`, also while reading an error answer) is `TransportError`, so the outcome is unknown and the pass goes on; an absurdly nested answer is unreadable.
- **Files changed:** `engine/execution/halt_cancel.py`, `engine/execution/client.py`, `db/tests/test_halt_cancel.py`, `engine/tests/test_execution.py`, `docs/architecture/RISK_ENGINE_ARCHITECTURE.md`, this file.
- **Tests executed:** lint, format, `mypy --strict`, `tradecore.nofloat` clean (VERIFIED). `engine/tests` 925 passed, 4 skipped (VERIFIED, includes the order-boundary test). `db/tests/test_halt_cancel.py` 27 passed on a fresh TimescaleDB in the cloud session (VERIFIED). Mutation checks (VERIFIED): removing H-4 fails 4 tests, H-5 fails 2, H-3 fails 1.
- **Security findings:** none. Only buys are selected; protective stops and exits are untouched; nothing places, amends, expires or re-sends an order.
- **Known limitations:** one info event per pass for each never-sent order while the halt lasts (accurate, not critical; the reconciler expires it under R1).
- **Outstanding dependencies:** CI, Claude Web's review, the owner's "merge N" (critical: order cancel path).
- **Next recommended task:** TD-38 (#318), caller keys K-3 to K-5.

## 2026-12-25 TD-46: the same backtest slippage on every candle size (#353) (Claude Web, cloud session)
- **Objective:** the same order in the same market costs the same in a backtest on any timeframe.
- **Implementation completed:** `backtest.minutes` gives the cost model the 1-minute volume and ATR at each fill, the inputs the calibration is fitted on; before, a 4h backtest used the 4h candle's. The runner and the walk-forward read 1m candles as well, refuse a pair without any, count the missing ones in the report and put a digest of them in the inputs hash. A calibration file names its timeframe; another one, or none, is refused. The buy-and-hold baseline uses the same rule. Report versions are now `s3-04/v2` and `s3-05/v2`, and the paper comparison refuses the old one.
- **Files changed:** `backtest/src/backtest/` (`minutes.py` new; `fills`, `calibrate`, `report`, `run`, `walkforward`, `walkforward_run`, `paper_compare`, `costs`), tests, ADR-005 (an implementation note; the decision is unchanged).
- **Tests executed (local, VERIFIED):** `backtest/tests` on a real TimescaleDB all 548 tests pass, coverage 98.5%. One order costs exactly the same on 1m, 5m, 15m, 1h, 4h and 1d candles for alpha 0.3, 0.7 and 1.0, and for a limit and a stop reached inside the candle. Control: with the old rule put back, 12 of the 14 new tests in `test_minutes.py` fail. ruff, mypy, no-float, Bandit and governance clean.
- **Security findings:** none. No calibrated value or result is in the repository (A32).
- **Known limitations:** a backtest now needs 1m candles for its whole period, so the download is larger. NOT VERIFIED: the running time on years of real data. A calibration file written before this change must be made again (none is known to exist).
- **Independent review (6d2882c, 25 Dec 2026):** changes required, one point, now fixed: a stop-loss whose 1-minute data was missing dropped out of the result, and the verdicts did not notice. An order that cannot be charged now makes the runner's verdict `inconclusive` and fails G1 and G2 with the count, the in-sample choice of variant included. Also: one database snapshot per run, and a lost connection is a failure, not a missing minute. Re-review of 1478ea2: one more path, also fixed: the paper comparison now refuses a backtest report that left an order out, and the sideways study refuses a report of the old version.
- **Outstanding dependencies:** the re-review, then the owner's "merge N" (critical: a financial calculation).
- **Next recommended task:** S4-23 (#328).

## 2026-12-25 TD-32 (#255): session lifetime and the list of your sessions (Claude Code, cloud session)
- **Objective:** a sign-in ends after 12 hours, or after 30 minutes without use (A67), and a user can see and end their own sessions.
- **Implementation completed:** migration 0030; both limits at every session lookup; `GET` and `DELETE /api/v1/auth/sessions`; page `/sessions`. A page's own refresh does not count as use. The confirmation dialog now reads the active account after the API bound the challenge (review note on #375).
- **Files changed:** `api/src/tradeapi/auth/`, `rbac/deps.py`, `settings.py`, `web/src/api/activity.ts`, `web/src/features/sessions/`, `web/e2e/sessions.spec.ts`, API schema; documents.
- **Tests executed (VERIFIED, local):** database and API suites, 309 web unit tests, types and lint pass. The browser test passed in Chromium: ending another session signs that browser out.
- **Independent review (`de8ac9e`, 25 Dec 2026):** changes required, all three fixed: a change made after an idle spell counted as background, so an active user could be signed out; a new session could be dated in the future (database only); a view switch started a new 12 hours.
- **Second review (`d85955d`):** passed after one change: a user's sign-in changes now happen one at a time (one lock per user), tested in both orders. With `main` merged (0030 follows 0029): 1,681 API, 863 database and 309 web tests pass locally.
- **Update on `main` at `b95e3f6` (after #375):** the page uses the shared page layout and has a "Your sessions" menu link. 1,703 API, 302 database (migrations, isolation, users) and 536 web tests pass; the sessions and menu browser tests pass in Chromium.
- **Security findings:** closes the ASVS 3.3.2 and 3.3.4 failures of the phase 2 review.
- **Known limitations:** an open price connection (public prices only) is not closed when its session ends. Everyone who signed in more than 12 hours before the update signs in again.
- **Outstanding dependencies:** the owner's "merge N" (critical: sign-in and a migration). Built on S2-05b (#221).
- **Next recommended task:** S2-21 (#294), the activity log.

## 2026-12-25 S2-05b (#221): security-key screens and the confirmation dialog (Claude Code, cloud session)
- **Objective:** each user registers, names, lists and revokes their own security keys, and confirms an important action with a key touch and a typed phrase.
- **Implementation completed:** page `/security-keys`; a reusable confirmation dialog for the later screens. The dialog opens only when the API's challenge is for the same action and payload. No API change, no library, no browser storage.
- **Files changed:** `web/src/features/security-keys/`, its page in the shared shell and a sidebar link, `web/src/api/security.ts`, `web/src/api/client.ts` (its request helper is now shared), `web/e2e/`, the `e2e` job's throwaway settings in `ci.yml`; documents.
- **Tests executed (VERIFIED, local):** unit tests, types and lint pass; the browser test passed in Chromium against the running API with real signatures: two keys, a wrong phrase (page and API), a revoked key, the last key. Screens looked at in 390 and 1440 pixels.
- **Security findings:** none. The page's checks help the user; every decision stays in the API.
- **Known limitations:** NOT VERIFIED with a physical key (A39). One key change uses up to 7 of the 20 requests a minute the API allows an address.
- **Outstanding dependencies:** the owner's "merge N" (critical: sign-in screens and a CI workflow).
- **Next recommended task:** #255 (session lifetime and the list of your sessions).

## 2026-12-25 S2-14b (#111): the exchange-key screen (Claude Code, cloud session)
- **Objective:** an account's owner saves, sees the status of, replaces and deletes their testnet key in the dashboard.
- **Implementation completed:** page `/exchange-key` on the merged S2-14a API, which is unchanged; the confirmation dialog knows the two actions; a refused key shows the API's reason.
- **Files changed:** `web/src/features/exchange-key/`, `web/src/app/(app)/exchange-key/page.tsx`, `web/src/api/` (`security.ts`; `client.ts` keeps the message of `key_refused` only), `web/src/features/security-keys/stepup.ts`, `web/e2e/`; documents.
- **Tests executed (VERIFIED, local):** unit tests, types and lint pass; the browser test passed in Chromium with a real sign-in, challenge and signature, and a generated fake key.
- **Update on `main` at `29b637f`:** 803 web tests, lint, types and the build pass.
- **Security findings:** none. The secret is in one request body only; the test looks for it in the page, its address and browser storage.
- **Known limitations:** NOT VERIFIED with a real testnet key: only the owner types one in. The browser test answers the save and delete itself (no testnet call in CI, A46). No menu link yet (#283).
- **Outstanding dependencies:** none for the merge: the owner wrote "merge 408" on 26 Dec 2026.
- **Next recommended task:** S3-09b (#55), the strategy approval form.

## 2026-12-25 S3-09b (#55): the strategy approval form (Claude Code, cloud session)
- **Objective:** the owner proposes, approves with a security key, cancels and withdraws a strategy configuration in the dashboard.
- **Implementation completed:** page `/strategies` on the merged S3-09a API, which is unchanged. It lists every configuration with its state, says when nothing is in force (the bot stays in cash), and shows every value again in the confirmation. The browser recomputes the fingerprint of the values on screen and refuses to ask for approval if it differs. The candle size (TD-49) is chosen, shown and covered by that check. Withdrawing the one in force (TD-48) names what the bot does next. With two strategies in force the page says that the bot runs none of them.
- **Files changed:** `web/src/features/strategy-approval/`, `web/src/app/(app)/strategies/page.tsx`, `web/src/api/`, `web/src/features/security-keys/` (the action, two styles), `web/e2e/strategies.keys.spec.ts`; documents.
- **Tests executed (VERIFIED, local):** unit tests, types and lint pass; the browser test passed in Chromium against the running API: a risk limit refused, a proposal, a changed list refused, and an approval refused because a new account starts stopped. The answers after that (approved, waiting 24 hours, cancelled, in force, withdrawn) are given by the test; the API's own tests cover them.
- **Combined with the read-only Strategies page (#293):** one page at `/strategies`. The owner's lists and form come first, then every version with its times and why it is not trading. All parts come from one reading, which is repeated after every action. The page is no longer read-only, so #293's browser test now expects the "Propose" button. 836 web tests, types, lint and the build pass; both `strategies` browser tests passed in Chromium.
- **Update on `main` at `6b69db2`:** 836 web tests, lint, types and the build pass.
- **Security findings:** none. The risk classification and the delay stay in the API and the database.
- **Known limitations:** the parameter names are typed by hand, because the API does not list what a strategy accepts.
- **Outstanding dependencies:** none for the merge: the owner wrote "merge 409" on 26 Dec 2026.
- **Next recommended task:** S2-21 (#294), the activity log page.

## 2026-12-24 S2-11 (#45) and TD-16 (#188): wider browser tests, rebuilt base images (Claude Code, cloud session)
- **Objective:** Playwright tests the running application in real browsers and blocks a merge when it fails (owner's directive, 24 Dec 2026).
- **Implementation completed:** builds on PR #181. New: sign-in once per user with saved sessions, wrong credentials, sessions, sign-out, restricted pages, service health, mode, halt banner, stale prices, empty states, failing backend; Firefox beside Chromium; video on failure; a `smoke` suite that is safe on the owner's own system; `docs/development/BROWSER_TESTS.md`. Base images moved to the 19 Dec 2026 builds, which hold the Debian fixes behind the 16 Trivy findings of 15 Dec.
- **Tests executed (VERIFIED, local, Chromium, against the running stack):** `smoke` 7 passed; the full suite needs the CI job. **CI (VERIFIED, `5c0616d`): 45 of 45 passed in Chromium and Firefox; Trivy and ZAP passed.**
- **Security findings:** none new. Trivy finds no fixable HIGH or CRITICAL in the rebuilt api and web images.
- **Update after the independent review of `0bf77cb` (25 Dec 2026):** changes were required, both made. (R-1) The auto-merge policy (A73) allowed any change under `web/e2e/`, so once `e2e` is required a PR could have deleted the tests that guard it and merged by itself; now only a new `*.spec.ts` file is eligible. (R-2) The ZAP and Trivy gates refuse a report that scanned nothing. Follow-up: only the api and web images are scanned (R-3, TD-52, #363).
- **Known limitations:** quick page reloads can be refused a live-price connection for about 10 seconds (TD-43, #347); the dashboard polls meanwhile. WebKit needs HTTPS. Signals, risk decisions, orders, reconciliation and halt controls have no browser test, because their screens or data do not exist yet.
- **Outstanding dependencies:** none. Merged as `e07614d` on 25 Dec 2026 on the owner's decision ("Merge 181"), after a second independent review of `c115411`: PASS.
- **Next recommended task:** browser tests for the practice trading loop as #325 to #331 merge, then #335.

## 2026-12-25 TD-52 (#363) and TD-15 items 2 and 3 (#184): every image scanned, no Docker socket, a signed-in ZAP scan (Claude Code, cloud session)
- **Objective:** a known vulnerability in any image we build blocks a merge, and ZAP sees the dashboard as a signed-in user, not only the login page.
- **Implementation completed:** the `images` job builds and scans `api`, `web`, `risk`, `marketfeed` and `practicefeed` with the same flags; the third-party Freqtrade image is counted for information and never blocks. Trivy reads a `docker save` copy, so no scanner holds the Docker socket. The `dast` job adds a second passive scan with the session of a throwaway CI user: a hook adds the cookie, opens 6 pages and 11 account reads, and checks the session before and after. The scan fails if any read is not answered 200, or if the cookie or a login secret is found in a report or the output (that file is deleted before upload).
- **Files changed:** `.github/workflows/ci.yml`, `.github/scripts/zap_login.py`, `.github/scripts/zap_session.py`, `.github/zap/signed_in_hook.py`, `engine/tests/test_ci_scan_coverage.py`; ticket, backlog and tooling inventory.
- **Tests executed (VERIFIED, local):** `test_ci_scan_coverage.py` 22 passed (one test fails when a Dockerfile is not in the scan list); `test_ci_scan_gates.py` unchanged and passing; sign-in and all 18 reads answered 200 against a local stack. The scans themselves run only in CI (see the PR).
- **CI (VERIFIED, `c4a4620`):** Trivy found 0 fixable CRITICAL or HIGH in each of the five images. The signed-in ZAP scan made 19 reads, every one answered 200, with 0 High alerts (1 Medium, 5 Low).
- **Security findings:** 13 fixable CRITICAL or HIGH in the third-party Freqtrade image (information only; we pin its digest, so moving to a newer build is a separate change).
- **Known limitations:** #363 was filed as TD-50, which #364 also uses; it is now TD-52. #184 stays open for item 4 (the owner's testnet key check).
- **Outstanding dependencies:** the owner's "merge N" (critical: CI and security workflow).
- **Next recommended task:** TD-43 (#347).

## 2026-12-25 S2-15h (#278): AfrikaFX brand and design-system documents (Claude Code, cloud session)
- **Objective:** one written reference for the name, logo, colours, type, status words and components, so that no screen ticket decides them again.
- **Implementation completed:** `docs/brand/BRAND_GUIDELINES.md`, `DESIGN_SYSTEM.md` and `ASSET_REGISTER.md`; decision A74 (D1, D2, D3); the S2-15 spec updated to Concept 2 and the 15 Dec palette, with the replaced sections marked as a record.
- **Files changed:** the three documents, the S2-15 and S2-15h specs, `docs/decision-register.md`, `docs/README.md`, `docs/roadmap/BACKLOG.md`, `docs/roadmap/issues/README.md`, this register.
- **Tests executed (VERIFIED, local):** governance check passed; all 108 contrast pairs recomputed from the hex values and equal to the document (103 pass, 5 decoration-only).
- **Security findings:** none. Documents only.
- **Known limitations:** no logo or font file is added (#281, #280). NOT VERIFIED: trademark, company-name, domain and legal checks (C1); none has been started.
- **Outstanding dependencies:** #206 (the S2-15 spec).
- **Next recommended task:** S2-15b (#279), the colour and type tokens.

## 2026-12-25 S2-15b (#279) and S2-15b-2 (#280): colours, themes, type and fonts (Claude Code, cloud session)
- **Objective:** the dashboard uses the approved AfrikaFX colours and fonts from one file, dark by default and light when the device asks for it.
- **Implementation completed:** `web/src/app/tokens.css` holds every colour, size and spacing value; `globals.css` uses only tokens; the chart reads its text and grid colours from them and follows a theme change without a reload. Inter 4.1 and Space Grotesk 2.0.0 are served by the application with their licences. Source labels share one neutral dashed style, so LIVE no longer has the red of a halt.
- **Files changed:** `web/src/app/{tokens.css,globals.css,layout.tsx,fonts/}`, `web/src/features/overview/{CandleChart.tsx,chartTheme.ts}`, `web/src/{design-tokens,fonts}.test.ts`, `web/NOTICE`, `docs/brand/`, `docs/tooling-inventory.md`, ticket files, this register.
- **Tests executed (VERIFIED, local):** web suite 387 passed, with every earlier test unchanged; lint, types and production build passed; pages opened in Chromium at 1440 and 375 px in both themes with no console error and no sideways scrolling.
- **Security findings:** none. The content security policy, sign-in, sessions and backend are unchanged; no package added.
- **Known limitations:** the price-tile label stays at 0.65 rem because an earlier test fixes that size; S2-15i (#282) replaces it. Candle colours come with S2-15e (#285).
- **Outstanding dependencies:** #278.
- **Next recommended task:** S2-15i (#282), the shared components.

## 2026-12-25 S2-15i (#282) and S2-15j (#283): shared components and the page shell (Claude Code, cloud session)
- **Objective:** one tested set of components, and one shell with the owner's 13-item menu, the current state and the halt banner on every signed-in page.
- **Implementation completed:** `web/src/components/` (data states, status badge, figures, table, chart container, dialogs, tabs, tooltip, filters, menu item). The shell has a sidebar (collapsible; icons on tablets; a drawer on phones), a top bar (environment, bot, price age) and the halt banner. Signed-in pages moved to the `(app)` route group; addresses are unchanged. Ten items are PLANNED and are not links.
- **Files changed:** `web/src/{components,features/shell,features/overview,app}/`, page wrappers in orders, backtests and gate, `web/src/lib/money.ts`, `web/eslint.config.mjs`, `web/e2e/shell.spec.ts`, `docs/brand/DESIGN_SYSTEM.md`, ticket files, this register.
- **Tests executed (VERIFIED, local):** web suite 490 passed; lint, types and production build passed. In Chromium with mocked answers: banner on Orders and Not trading, drawer keeps and returns the focus, no sideways scrolling at 320, 375, 800 and 1440 px in both themes.
- **Review findings fixed (25 Dec):** after an account switch, the halt banner and the bot state could show the previous account for up to 15 s; both are now keyed by the account (`web/e2e/account-switch.spec.ts` fails without the change). RUNNING in the top bar now says when no strategy is loaded or the strategy is unknown.
- **Security findings:** none. `proxy.ts`, `api/client.ts`, `session.ts` and the backend are unchanged; no package added.
- **Known limitations:** the API gives no halt state to the admin view, so that view says so in words. The environment reads UNVERIFIED until S2-15d (#287). Orders, Research and Overview move onto the new components in #285 and #286.
- **Outstanding dependencies:** #278, #279, #280.
- **Next recommended task:** S2-15c (#284) and S2-15a (#281).

## 2026-12-25 S2-18 (#291), S2-19 (#292), S2-17 Part B (#290): Markets, Performance and System Health pages (Claude Code, cloud session)
- **Objective:** three more menu items open real pages fed by reads that already exist.
- **Implementation completed:** Markets shows the three approved pairs with source, exchange time and freshness, and one candle chart with a text summary and a table. Performance shows the seven served metrics with basis, scope and time. System Health shows each service and the bot as reported, with the time of the check. The menu now has 6 live items and 7 PLANNED. Price and candle loading moved unchanged from the Overview into a shared file.
- **Files changed:** `web/src/features/{markets,performance,system,overview,shell}/`, `web/src/app/(app)/`, `web/src/lib/`, `web/src/components/`, `web/e2e/market-pages.spec.ts`, `docs/brand/DESIGN_SYSTEM.md`, ticket files, this register.
- **Tests executed (VERIFIED, local):** web suite 516 passed; lint, types and production build passed; seen in Chromium with mocked answers at 320, 375 and 1440 px in both themes, no console error and no sideways scrolling.
- **Security findings:** none. No backend, session or client change; no package added.
- **Known limitations:** 24 h change and volume are UNAVAILABLE and the equity, daily and per-pair views PLANNED, because no read serves them. For #290 the API reports three states and one shared check time: it never reports "degraded" or a last successful time, so #290 stays open until that criterion is decided.
- **Outstanding dependencies:** #282, #283.
- **Next recommended task:** S2-15e (#285) and S2-15k (#286).

## 2026-12-25 S2-15e (#285) and S2-15k (#286): Overview, Orders and Research on the design system (Claude Code, cloud session)
- **Objective:** the three first screens use the shared components, and no number stands without its unit, kind, source and time.
- **Implementation completed:** the Overview adds available balance, closed trades and win rate from served data; prices, portfolio and metrics show unit and time; the chart has a text summary and a table, takes candle colours from tokens, and labels its source as served. Orders, fills and backtest runs use the shared table; on phones each row's details name the other values. Figures that no read serves are left out (D6).
- **Files changed:** `web/src/features/{overview,orders,backtests,markets}/`, `web/src/components/`, `web/src/app/{tokens,globals}.css`, `docs/brand/DESIGN_SYSTEM.md`, ticket files, this register.
- **Tests executed (VERIFIED, local):** web suite 532 passed, with the earlier Overview, paging and label tests unchanged; lint, types and production build passed; seen in Chromium with mocked answers at 320, 375 and 1440 px in both themes, no console error and no sideways scrolling of the page.
- **Security findings:** none. No backend, session or client change; no package added.
- **Known limitations:** USDT is written by the page for net P&L, because the metrics read names no currency and every approved pair is quoted in USDT (A30).
- **Outstanding dependencies:** #290, #291, #292.
- **Next recommended task:** S2-15d (#287) and S2-20 (#293).

## 2026-12-25 S2-15d (#287) and S2-20 (#293): environment label and Strategies page (Claude Code, cloud session)
- **Objective:** say which environment this is only when the backend verified it, and show which strategy configuration is in force and why the bot is not trading.
- **Implementation completed:** the top-bar label names LOCAL DRY-RUN, PAPER TRADING or TESTNET only for a known mode that `GET /api/v1/environment` calls verified; an error, a ten-second timeout or anything else is ENVIRONMENT UNVERIFIED; it is read every 60 s. `/strategies` lists every version with the API's own state, pairs and times, its settings, and the gate's reasons. Read-only.
- **Files changed:** `web/src/api/reads.ts` (GET only; `client.ts` unchanged as both tickets require), `web/src/features/{shell,strategies}/`, `web/src/app/(app)/strategies/`, `web/src/components/StatusBadge.tsx`, `web/src/lib/usePolled.ts`, `docs/brand/DESIGN_SYSTEM.md`, ticket files, this register.
- **Tests executed (VERIFIED, local):** web suite 594 passed; lint, types and production build passed; seen in Chromium with mocked answers at 320, 375 and 1440 px in both themes, no console error. The new browser test `web/e2e/strategies.spec.ts` runs in CI only: NOT VERIFIED until the PR runs it.
- **Security findings:** none. No write path, no backend, session or client change; no package added.
- **Known limitations:** approving and cancelling a configuration stay outside this page (#55). The label's answer is checked in code, because the generated API types gain this endpoint only with #277.
- **Outstanding dependencies:** #277 on `main` (until then the label reads ENVIRONMENT UNVERIFIED); #282, #283.
- **Next recommended task:** S2-15f (#288).

## 2026-12-25 S2-15c (#284): the AfrikaFX name on every page (Claude Code, cloud session)
- **Objective:** the product carries its approved name, line and tagline, with sign-in unchanged.
- **Implementation completed:** `web/src/lib/brand.ts` holds the name, product line and tagline. Titles read "Page · AfrikaFX"; the sidebar, sign-in and sign-out pages show the name as text.
- **Files changed:** `web/src/lib/brand.ts`, `web/src/components/Wordmark.tsx`, page titles in `web/src/app/`, `web/src/features/shell/Shell.tsx`, ticket file, this register.
- **Tests executed (VERIFIED, local):** web suite 495 passed, every earlier test unchanged; lint, types and production build passed; titles read from the running pages; sign-in seen in Chromium at 1440 and 375 px in both themes.
- **Security findings:** none. `web/src/features/auth/` is unchanged.
- **Known limitations:** the authenticator app and the API document still say "Trading platform" (`auth/totp.py`, `settings.py`, `app.py`): backend files, outside this ticket. The logo follows in the next entry (#281).
- **Outstanding dependencies:** #282, #283.
- **Next recommended task:** S2-18 (#291).

## 2026-12-25 S2-15a (#281): the AfrikaFX logo and icons (Claude Code, cloud session)
- **Objective:** the approved artwork is in the application, safe to serve and registered.
- **Owner's sign-off (25 Dec 2026, 13:13 UTC):** chose "Logo approved" on "Approve the final AfrikaFX logo artwork?".
- **Implementation completed:** 13 SVG and 5 PNG files in `web/public/branding/`. Sign-in and sign-out show the stacked logo, the menu shows the symbol beside the name, and the browser tab has its icon. The pages import the files instead of using `app/icon.svg`, because the sign-in gate redirects that path before sign-in and `web/src/proxy.ts` may not change.
- **Files changed:** `web/public/branding/`, `web/src/components/Logo.tsx`, `web/src/app/{layout.tsx,globals.css,login,logout}`, `web/src/features/shell/`, `web/src/branding.test.ts`, `docs/brand/`, ticket file, this register.
- **Tests executed (VERIFIED, local):** web suite 552 passed; lint, types and production build passed. Signed out, the logo and both icons answer 200 from the running build; seen in Chromium at 375 and 1440 px in both themes, no console error.
- **Security findings:** none. The test refuses scripts, images, links, filters, gradients and embedded data in any SVG.
- **Known limitations:** no trademark search or legal review has been made (C1); internal use only.
- **Outstanding dependencies:** #284.
- **Next recommended task:** S2-18 (#291).

## 2026-12-25 S2-16 Part A: which environment this is, verified by the server (#277) (Claude Web, cloud session)
- **Objective:** one server-side answer to "is this development, testnet or paper trading?", so the dashboard never guesses.
- **Implementation completed:** `tradecore.environment.verify` (one pure function, for the risk service to share in Part B) and `GET /api/v1/environment` for any signed-in user. The declared `TRADING_MODE` is checked against the bot's configuration with the bot's own start guard. Anything unset, unknown, unreadable or inconsistent, and any production host anywhere in the exchange settings, is `unverified` with fixed reasons. The API logs the answer at start.
- **Technical decisions:** the API image carries `engine/guard`, and compose mounts `engine/config` read-only, so the check uses the bot's own rules and file. Compose declares `paper`, because it starts the bot in dry-run only. A configuration without a market-data host is unverified, because Freqtrade would then use the production host. The exchange-key check is left out: its testnet host is fixed in code, not configured.
- **Files changed:** `libs/tradecore/src/tradecore/environment.py`, `api/src/tradeapi/{environment,app,settings}.py`, `api/Dockerfile`, `infra/compose/compose.yaml`, `api/openapi.json`, `web/src/api/schema.ts`, tests, SYSTEM_ARCHITECTURE, LOCAL_STACK_RUNBOOK.
- **Tests executed (local, VERIFIED):** the library, API and engine suites 2,843 passed, 24 skipped (they need a database or a testnet key); both new modules 100% covered. The guard was loaded from the image's folder layout. The image and the full stack are checked in CI. ruff and mypy clean.
- **Security findings:** none. No host, URL, path or key in an answer or a log line (tested).
- **Known limitations:** the answer describes the configuration file; an override in the bot's own environment is not seen, although its command line also forces dry-run. No testnet mode of the bot exists yet, so `testnet` cannot verify today.
- **Outstanding dependencies:** Part B (#277 stays open), an independent review and the owner's "merge N".
- **Next recommended task:** #360 with #361.

## 2026-12-25 TD-43 (#347): a closed page's live-price connection is freed at once (Claude Code, cloud session)
- **Objective:** reloading or leaving a dashboard page gives its live-price connection back immediately, so quick reloads keep live prices.
- **Implementation completed:** `WS /api/v1/ws/prices` listens for the browser's close while it relays. When it arrives, the relay is cancelled, its Redis subscription is closed, and then the session's place is freed. The limit of 5, the session check, the origin check and the message format are unchanged.
- **Files changed:** `api/src/tradeapi/market/ws.py`, `api/tests/market/test_ws_prices_release.py`, `web/e2e/price-connection.spec.ts`; ticket and backlog.
- **Tests executed (VERIFIED, local):** 3 new tests against a real server: ten quick reloads, a page that vanishes without a close message, and a sixth connection that is really open (still refused). All 3 fail on the old code. The new browser test failed on the sixth open against the old API, and passed 3 times out of 3 against the new one. The S2-07 tests pass unchanged.
- **Security findings:** none. What a browser sends on this connection is read and ignored.
- **Known limitations:** none known.
- **Outstanding dependencies:** the owner's "merge N".
- **Next recommended task:** S2-05b (#221).

## 2026-12-25 TD-51: a stop placed and replaced within one loop reaches the record (#366) (Claude Web, cloud session)
- **Objective:** every order the practice bot places is on our record, however short its life; and the `practice end-to-end` check no longer fails by chance.
- **How it was found:** the check failed on #357, which does not touch this code, at "every order of the bot is on record once". Reproduced on purpose (VERIFIED): the price falls in the moment after the bot places a stop, so in the same loop it cancels the stop and sells at market. No list of open orders ever held that stop. #346 named this as a known limitation.
- **Implementation completed:** with a trade's fills the strategy base also reports each exit order that closed without a fill (`POST /v1/practice/closed-orders`), and repeats it until it arrives; entries wait until then, exits never. No migration: the existing database function records it, and the books still decide whether an order filled.
- **Files changed:** `engine/strategy/{base,risk_http}.py`, `risk/src/riskengine/{app,contracts,practice}.py`, `risk/e2e/practice_run.py` (now hits this case every time), tests, ADR-017, RISK_ENGINE_ARCHITECTURE, the TD-51 spec.
- **Tests executed (local, VERIFIED):** end to end 37 of 37 with the change; without the change in the strategy base the same run fails at that check. `risk/tests` on a real TimescaleDB 670 passed; `engine/tests` 1,001 passed, 4 skipped (testnet key); in the pinned Freqtrade 93 tests ran, where 17 backtest cases need Binance and run in CI. ruff, mypy and governance clean.
- **Security findings:** none. The new route is signed and bounded like the other practice reports and can never approve an entry. No limit changed.
- **Known limitations:** practice accounts only. The bot and the risk service must be updated together, as the local stack does.
- **Outstanding dependencies:** an independent review and the owner's "merge N" (critical: risk service and bot reporting).
- **Next recommended task:** #364.

## 2026-12-24 S2-17 Part A (#290): service health and the bot's state on the Overview (Claude Code, cloud session)
- **Objective:** the dashboard says in words which services are healthy, whether the mode is practice, and whether the bot is trading (owner's directive, 24 Dec 2026, section 4).
- **Implementation completed:** `GET /api/v1/system/health` (signed in) and `GET /api/v1/bot` (the bound account only); a status strip on the Overview, refreshed every 15 s. "Practice" is shown only when the bot itself reports `dry_run: true`; a failed read is unknown, never healthy. `RISK_HEALTH_URL` gives the API the risk service's liveness URL, no key. Live-price health comes from `GET /api/v1/prices`, so TD-11's price-stream rule is unchanged.
- **Tests executed (VERIFIED, local):** `api/tests/test_system_unit.py`, settings, route declarations, OpenAPI contract and price-stream tests 54 passed; web 247 passed; seen in Chromium against the running stack with the bot down (Binance is blocked in the cloud container).
- **Security findings:** none. No answer carries a host, URL, key or account id (tested).
- **Known limitations:** Part B: the separate System Health page, the top-bar pill on every page (after S2-15j) and last-success times. The verified environment is #277.
- **Outstanding dependencies:** none. The owner approved the merge on 25 Dec 2026 ("merge 345"), after #348, #350, #346 and #342.
- **Next recommended task:** the browser tests of #181.

## 2026-12-24 S3-14: 15m and 4h candles (#323) (Claude Web, cloud session)
- **Objective:** store, check, serve and chart all five research timeframes named in the owner's directive (5m, 15m, 1h, 4h, 1d).
- **Implementation completed:** migration 0025 widens the `candles.timeframe` check; the downloader, its gap report, the backtest loader, the candles API, its OpenAPI types and the Overview chart accept both. 1m stays for calibration.
- **Files changed:** `db/migrations/versions/0025_candle_timeframes.py`, `engine/downloader/store.py`, `backtest/src/backtest/candles.py`, `api/src/tradeapi/market/routes.py`, `api/openapi.json`, `web/src/`, tests, architecture documents.
- **Tests executed (local, VERIFIED):** main suite 3,425 passed, 55 skipped, one old test that used `1h` as its invalid example corrected and re-run; `db/tests` on fresh TimescaleDB 809 passed; dashboard 226 passed; ruff, mypy, ESLint, TypeScript, no-float and governance clean.
- **Security findings:** none. Public market data; no key, grant or policy changed.
- **Known limitations:** NOT VERIFIED: a real download of the new timeframes. Binance's archive host is blocked from the cloud session, so it needs the owner's machine or an evidence workflow run.
- **Limit on use (#353, TD-46):** slippage is fitted on 1m candles but applied to the backtest's own candle, so no backtest on 15m, 1h, 4h or 1d counts as evidence for G1 or #64 until #353 is done.
- **Outstanding dependencies:** none. #346 merged first, so 0025 now follows 0026 (re-pointed; `db/tests` 828 passed). Independent review of `7cf505e`: PASS. The owner approved the merge on 25 Dec 2026 ("merge 342"). #323 stays open until a real download is recorded.
- **Next recommended task:** S3-15 (#324), scheduled updates and gap repair.

## 2026-12-24 S4-22 (practice part): the bot's orders on the dashboard, and a halt cancels a waiting entry (#327) (Claude Web, cloud session)
- **Objective:** every order the practice bot places is on our record once, with its approval and fills, and is visible to its owner; a halt cancels an unfilled entry without a manual step.
- **Implementation completed:** migration 0026 (`practice_orders`); `POST /v1/practice/orders` (the bot's complete list of open orders) and the order as placed inside each fill report; the orders and fills API serves practice rows as `simulated`; the strategy base reports open orders when they change, saves the approval on an unfilled entry and cancels an unfilled entry on a halt (`check_entry_timeout`); an entry known to have closed stops counting as exposure before its 15 minutes.
- **Technical decisions:** a separate table, because `orders` accepts the testnet venue only (A46). Whether an order filled comes from the books, never from the bot. A halt that cannot be read cancels too. Order type `stop` is new in the API.
- **Files changed:** `db/migrations/versions/0026_practice_orders.py`, `risk/src/riskengine/{app,contracts,practice}.py`, `engine/strategy/{base,guards,risk_http}.py`, `api/src/tradeapi/orders/`, `api/openapi.json`, `web/src/api/schema.ts`, `risk/e2e/practice_run.py`, tests, documents.
- **Tests executed (local, VERIFIED):** risk service and feed on a real TimescaleDB 660 passed, coverage 99%; `db/tests` 817; API with database and Redis 1,557; `engine/tests` 804 passed, 4 skipped (they need a testnet key); strategy base inside the pinned Freqtrade 99% covered, where 17 backtest cases need Binance and run in CI. ruff, mypy (364 files), no-float, Bandit and governance clean.
- **End to end (VERIFIED, `risk/e2e/practice_run.py`, 35 of 35 checks):** the pinned Freqtrade with the real service and database: both entries are on record while they wait; a halt cancels the third entry, the record shows it, and once cleared it is approved again; at the end every order of the bot is on record once, in the state it ended.
- **Security findings:** none. The API role gets named columns only and no approval id.
- **Known limitations:** the testnet part of #327 is not built: the reconciler's schedule, the halt cancel and the weekly ledger still have no service, and TD-39 (#319) comes first. There is no weekly ledger job for practice accounts. An order that is placed and cancelled within one bot loop is not recorded. A restart within the loop that placed an entry still loses its approval (TD-42, #344).
- **Outstanding dependencies:** none. Independent review of `22de39b`: PASS. The owner approved the merge on 25 Dec 2026 ("merge 346"). 0025 (#342) merges after this, so it is re-pointed to follow 0026. Follow-up: TD-45 (#351).
- **Update after the independent review of `1ae9202` (24 Dec 2026):** changes were required, all made. (R1, #349, TD-44, merged on its own as #350) CI's end-to-end job failed for a real reason: if the price had passed the approved stop before Freqtrade first set it, only the -10% backstop stayed. The base now sets the stop at the price, so the trade closes at market; the run was changed to hit this case every time, failed before the fix and passes after it. Backtests do not have the gap (read in the pinned source). (R2) A wrongly cancelled entry could give its room away and still fill: such a fill now halts, a list carries its time so that a late one changes nothing, and an order listed as open again counts again and halts. (R3) The runbook now says when clearing a halt helps. Re-run (VERIFIED): `risk/tests` 667 (coverage 99%), `db/tests` 822, `engine/tests` 868, end to end 35 of 35.
- **Also known:** a fill that is booked while its order is refused has no order row, so the dashboard does not show it. The halt cancel waits while the market host does not answer.
- **Next recommended task:** S4-23 (#328).

## 2026-12-24 TD-44: a trade whose price has already passed its stop closes at once (#349) (Claude Web, cloud session)
- **Objective:** no open trade is left with only the 10% backstop when an approved stop exists.
- **Implementation completed:** if the price is at or below the approved stop when Freqtrade asks for it, the strategy base sets the stop at the price itself, so Freqtrade closes the trade at market. Before, it answered 0, which Freqtrade ignores.
- **How it was found:** CI's `practice end-to-end` job failed at random on #340 and #346, at "its stop closes it at a loss". The independent review of #346 confirmed the cause in the pinned Freqtrade: entry 500, stop 491.01, first price 486.20, no exit until 449.
- **Files changed:** `engine/strategy/base.py`, its container test, `risk/e2e/practice_run.py` (one price move now fills the entry and passes its stop, so the case is hit every time), the TD-44 spec.
- **Tests executed (local, VERIFIED):** end to end 30 of 30 with the fix; the same step failed without it. In the pinned Freqtrade 89 tests ran: 72 pass and 17 backtest cases need Binance and run in CI. `engine/tests` 852 passed, 4 skipped. ruff, mypy and governance clean.
- **Security findings:** none. No limit changed.
- **Known limitations:** backtests do not have the gap, by reading the pinned source, not by a run. On a real exchange the stop order would be refused as triggering at once, and Freqtrade then exits at market (INFERRED; testnet runs are not authorised).
- **Outstanding dependencies:** none. Independent review of `beedee5`: PASS. The owner approved the merge on 25 Dec 2026 ("merge 350").
- **Next recommended task:** #346.

## 2026-12-24 TD-40 (#321): one-command local start and stop, and the API's local settings (Claude Code, cloud session)
- **Objective:** the owner starts the whole practice-mode stack with one PowerShell command, sees the dashboard in the browser, and stops it with one command (owner's directive, 24 Dec 2026).
- **Implementation completed:** `afrikafx.cmd` and `scripts/afrikafx.py` (start, status, owner, logs, stop; standard library only); compose passes the WebAuthn, origin and dry-run-bot settings to `api` only; the API treats an empty setting as unset (`env_ignore_empty`), and an empty required secret still stops it. **Defect fixed:** `engine/marketfeed/Dockerfile` did not copy the `backtest` and `risk` workspace members, so the live-price image could not be built from `main`; no CI job built it.
- **Files changed:** the above, `infra/compose/`, `.github/workflows/ci.yml` (jobs `local-start` and `windows-tool`), `.github/scripts/local_start_check.py`, tests, RUN_IN_BROWSER, LOCAL_STACK_RUNBOOK, SECRETS_MANAGEMENT.
- **Tests executed (VERIFIED, cloud container):** first start, owner login, dashboard sign-in in Chromium, stop and start with the data kept, price socket 101 for the dashboard's origin and 403 for another (checked by hand; the browser tests will cover it, because TD-11 allows no other code to name the price stream). `engine/tests/test_local_stack_tool.py` 45 passed; `test_api_settings.py` 23 passed. Binance is blocked there, so the bot's own health and the `simulated` portfolio are proven by CI `local-start` (see the PR).
- **Security findings:** none. No secret value is printed (tested); a protected key is never regenerated once a database exists; ports stay on 127.0.0.1; no halt, risk limit, `dry_run` or bot state is changed.
- **Known limitations:** no strategy trades yet (#325 to #331); a failed service is not restarted (#332); the start command does not start `practicefeed` (#341) yet. NOT VERIFIED on the owner's Windows computer.
- **Outstanding dependencies:** the owner's "merge N" (critical: auth settings and a CI workflow).
- **Next recommended task:** service health and practice-mode indicators on the dashboard (#290), then the browser tests of #181.

## 2026-12-24 Governance: A73 list tightened (#307) (Claude Web, cloud session)
- **Objective:** close a gap found by running the merged policy (`d77d42f`) against every open PR: #206, the M19 testnet order authorisation package, was held only for being a draft.
- **Implementation completed:** nothing named for the testnet or M19 can auto-merge, nor Phase 8 and 9 tickets, nor `docs/sprint-1/`. #206 carries `needs:owner-decision` until this merges.
- **Known limitations:** A73 is not in force: the ruleset does not require `automerge-policy` and `CodeQL` yet.
- **Outstanding dependencies:** the owner's "merge N" (critical: merge rules).
- **Next recommended task:** the ruleset step, then one trial PR.
- **Update, 25 Dec 2026:** #348 merged (`23f0743`). The owner added `automerge-policy` and `CodeQL` to the required checks at 08:32 UTC (VERIFIED by reading ruleset 28615675: active, no bypass, branch must be current), so **A73 is in force**. Trial on #355, part 1 (VERIFIED): with auto-merge on and the label `needs:owner-decision`, both `automerge-policy` and `governance-checks` turned red. Part 2 is this PR itself: a documents-only PR merged by GitHub auto-merge.

## 2026-12-24 S4-20 and S4-21 (practice part): the practice account's own books, joined to the dry-run bot (#325, #326) (Claude Web, cloud session)
- **Objective:** the owner's decision A72: a reliable equity and balance source for practice mode that is not Freqtrade's database, with all five limits operating together.
- **Implementation completed:** ADR-017; migration 0024 (append-only simulated fills, last prices, balance and check functions); `riskengine.practice` and `POST /v1/practice/fills`; `engine/practicefeed`; the strategy base reports fills and refuses entries until every fill has arrived; the feed asks Binance's public market-data host for bids, because the dashboard's price stream is display-only; a named volume for the bot's own trades.
- **Defects found and fixed:** (1) the 0011 check on `risk_approvals` refused every approval without reasons, so the first real approval would have failed with 503; (2) computed stops were off the price tick, so the exchange-filter check refused them.
- **Files changed:** `db/migrations/versions/0024_practice_account.py`, `risk/src/riskengine/{practice,app,limits,contracts}.py`, `engine/practicefeed/`, `engine/strategy/{base,guards,risk_http}.py`, `config/practice_filters.toml`, `infra/compose/compose.yaml`, `.github/workflows/ci.yml`, `risk/e2e/`, tests, documents.
- **Tests executed (local, VERIFIED):** main suite 3,511 passed, 56 skipped (they need a database or a testnet key), after 2 failures of the display-only price rule were fixed and re-run; risk service and feed on a real TimescaleDB 649 passed, coverage 98.99%; `db/tests` 808 (one grants list updated and re-run); strategy base inside the pinned Freqtrade: every test that needs no market list passes, coverage 99%; the backtests there need Binance and run in CI. ruff, mypy (362 files), no-float, Bandit and governance clean.
- **End to end (VERIFIED, `risk/e2e/practice_run.py`, 23 of 23 checks):** the pinned Freqtrade, risk service, feed and PostgreSQL with a fake market. Two entries approved, filled and booked; the 60% and 30% caps refuse; the bot restarts with open positions; an exit made while the risk service is down is booked when it returns; the 2% daily loss refuses the bot's next entry; a halt refuses first; our books equal the bot's orders after every step. The 10% floor and 0.5% boundaries are proved through the service on a real database, not in this run.
- **Security findings:** none. The feed holds no exchange key and no service key.
- **Known limitations:** production still refuses every entry: the gate thresholds (#64) and stop-distance limits have no approved values, and the end-to-end run stubs both in a test-only factory. Freqtrade fills a gapped stop at its limit price, so practice results are optimistic. A bot restart between an order and its fill halts the account. Testnet accounts still have no balance source.
- **Outstanding dependencies:** #338 first; then the owner's "merge N" (critical: risk engine, migration with RLS, CI).
- **Update after the independent review of `30c1c66` (24 Dec 2026):** three findings blocked the merge, all fixed. (1) The feed stamped its snapshot before asking for prices, so equity was unknown while a coin was held; the 2% and 10% stops did not see an open loss (they failed closed). Now tested through the real HTTP request. (2) The end-to-end run reached the 2% loss only on some runs and could not tell a loss from unknown equity; it is now deterministic, checks the recorded cause and equity with coins held, has 30 checks, and `governance-checks` needs it. The "23 of 23" above did not prove the 2% step. (3) ADR-017 wrongly said the owner can clear a refused fill. Also fixed: a fill outside the 15 minutes its approval was reserved now halts instead of passing the caps. Follow-ups in TD-42 (#344). Re-run (VERIFIED): `risk/tests` 636, `db/tests` 808, main suite 3,514 (one new test corrected and re-run alone), end to end 30 of 30 twice.
- **Next recommended task:** S4-22 (#327), start the background workers.

## 2026-12-24 S4-04 Part B: exposure caps for practice and testnet accounts (#62) (Claude Web, cloud session)
- **Objective:** apply the owner's caps (A72): 30% of equity per pair and 60% in total, in practice mode as on testnet, on top of the unchanged 0.5%, 2% and 10%.
- **Implementation completed:** ADR-016 and register row A72; ceilings and required keys in `tradecore.config` and `config/risk.toml`; `riskengine.limits` gives the caps to `simulated` and `testnet` accounts only and nothing to any other; the service builds its pre-trade inputs from the file; compose mounts the file into the risk service. An entry above a cap is refused, never shrunk.
- **Files changed:** `libs/tradecore/src/tradecore/config.py`, `config/risk.toml`, `risk/src/riskengine/{limits,app,pipeline}.py`, `risk/src/riskengine/checks/`, `infra/compose/compose.yaml`, tests, ADR-016, FINANCIAL_SAFETY_SPEC, RISK_ENGINE_ARCHITECTURE, S4-04.
- **Tests executed (local, VERIFIED):** main suite 3,450 passed, 55 skipped (they need a database or a testnet key); `risk/tests` on a fresh TimescaleDB 584 passed, coverage 99.19%; ruff, mypy (352 files), no-float, Bandit and the governance check clean.
- **Security findings:** none.
- **Known limitations:** the service still refuses every entry: the permission-gate thresholds (#64) and the stop-distance bounds have no approved values, and no exposure or exchange-filter source is wired yet.
- **Outstanding dependencies:** the owner's "merge 338" (critical: risk limits).
- **Next recommended task:** S4-20 and S4-21 for practice accounts (#325, #326): the balance, equity and exposure source.

## 2026-12-24 Governance: controlled auto-merge, A73 (#307) (Claude Web, cloud session)
- **Objective:** the owner's instruction of 24 Dec 2026, 17:13 UTC: GitHub auto-merge for eligible PRs, never for changes that need the owner's decision.
- **Implementation completed:** `.github/scripts/automerge_policy.py` (allowlist, no network) and `.sh` (reads the live PR); the `automerge-policy` workflow; a second look at the end of `governance-checks`; A73 in the decision register; MERGE_POLICY, CLAUDE.md, EXECUTION_PROTOCOL, GIT_WORKFLOW, CI_CD_STRATEGY and the PR template brought into line. A63 (PR #308) is replaced.
- **Tests executed:** `engine/tests/test_automerge_policy.py` and `test_governance_check.py`: 72 passed. Ruff, mypy and actionlint clean. The script was run against six real PRs: #337 was held only for being a draft, #181, #228, #317, #320 and #338 for the files they change (VERIFIED). CI: see the PR.
- **Security findings:** auto-merge waits only for required checks, and CodeQL is not one today. MERGE_POLICY "Settings" step 3 adds it.
- **Known limitations:** NOT VERIFIED until this is on `main`: the check turning red on a real PR when auto-merge is switched on. One GitHub account for the owner and Claude (O14), so the review rule is not enforced by GitHub. Dashboard PRs stay owner-merged until the `e2e` job is required (#45, PR #181).
- **Outstanding dependencies:** OWNER DECISION REQUIRED: "merge N" (critical: CI workflow and governance documents), then the ruleset change.
- **Next recommended task:** the ruleset change, then one eligible documents-only PR as the first trial.

## 2026-12-24 Full-system completion audit: 16 missing tickets filed (Claude Web)
- **Objective:** the owner's completion directive (24 Dec 2026, 16:33 UTC): audit `main`, find missing work and create scoped issues for it.
- **Implementation completed:** specs and issues for work no ticket covered: TD-40 #321, TD-41 #322, S3-14 #323, S3-15 #324, S4-20 to S4-26 #325 to #331, S6-14 to S6-16 #332 to #334, S7-09 #335, S7-10 #336. TD-45 #351 and TD-46 #353 were added after the reviews of #346 and #342. On 25 Dec TD-47 #359 (from the review of #354; to be fixed before any testnet order), TD-48 #360 TD-49 #361 (from S4-23, #358) and TD-50 #364 (from the review of #362, also before any testnet order), and the missing BACKLOG and index rows were added. Specs only, none READY.
- **Files changed:** the ticket files under `docs/roadmap/issues/`, `BACKLOG.md`, this file. No code.
- **Tests executed (VERIFIED, cloud session, `c2bd319`):** API, risk service and dashboard run from source with a throwaway owner: sign-in and pages work; both halts start on; with halts off the risk service answers `reconciliation_pending`; `/portfolio` is `unavailable`. `publish_issues.py` dry run for phases 2, 3, 4, 6 and 7: 0 to create after filing. `test_publish_issues.py` and `test_governance_check.py`: see the PR.
- **Security findings:** none new.
- **Known limitations:** Freqtrade and the price relay were not run (Binance is blocked from the session). BACKLOG and `issues/README.md` rows are left out to avoid conflicts with #270 and #306; add them after those merge. The issues were created through the REST API with the same title, labels and milestone as `publish_phase_issues.sh`.
- **Outstanding dependencies:** OWNER DECISION REQUIRED: the testnet execution ADR (S4-24); whether a test-only strategy may trade on testnet if none passes G2 (ADR-008).
- **Next recommended task:** TD-40, then S4-20, once Claude Web refines and marks them READY.

## 2026-12-24 Owner decisions of 24 Dec 2026 recorded (A64 to A70) (Claude Web, cloud session, docs only)
- **Objective:** record the owner's written decisions of 24 Dec 2026, 15:56 UTC.
- **Implementation completed:** register rows A64 (capped DCA dropped, ADR-015), A65 (#214 wording), A66 (#254 Part A), A67 (#255 lifetimes), A68 (exposure caps 30% and 60%, testnet only), A69 (#94 local failure tests) and A70 (deferred or withheld: #289, #71, #64, #307). C6 resolved, O1 kept unset. Ticket states and the documents that named C6 brought into line. No code, configuration or limit changed.
- **Conflict named:** the owner's message calls 1% per trade and 3% daily loss the existing controls. The approved limits are 0.5% and 2% (A3, A5) and stay unchanged; see A68.
- **Tests executed:** governance check (result in the PR).
- **Security findings:** none.
- **Known limitations:** the approved tickets are not READY; each needs refinement to the full standard first. S2-15g's file is only in PR #306, which records its move to Phase 8.
- **Outstanding dependencies:** the owner's "merge N" (critical: governance document).
- **Next recommended task:** refine S4-04 Part B, TD-32, TD-31 Part A and S7-02 Part A.
- **Update, 24 Dec 2026, after #317 merged (`c2bd319`):** `main` merged in; the only conflict was this register, every entry kept. A71 records the average-cost convention adopted with the owner's "merge 317"; 05-accounting section 5.3, the ADR-002 note and the S4-13 ticket (Part A DONE) say so. O1 stays unset.

## 2026-12-23 S4-13 Part A (#71), Phase 4 run 4: capital ledger and sweep instruction (Claude Code, cloud session)
- **Objective:** post realised P&L, fees and accepted roundings to the append-only `capital_ledger`, check it against the exchange balance, and compute the weekly sweep instruction from realised, free USDT only. **O1 is undecided, so no instruction is produced.**
- **Implementation completed:** `engine/ledger/`: `accounting` (average cost, pure, Decimal), `store`, `sweep` (`min(profit x ratio, free USDT)` rounded down to 0.01; no default ratio), `weekly` (posts and compares inside a reconciliation pass; a difference is `ledger_difference`, L2 for that account; then at most one instruction per ISO week). `engine/reconcile/runner.py`: an optional further check in the same pass. `TestnetClient.free_balance` (read only). Migration 0023: a posting happens once, `trading_app` cannot write `sweep_confirmed`, `sweep_confirm()` and `sweep_instructions()`. API: `GET /capital/sweeps`, `POST /capital/sweeps/confirm` (account owner, hardware-key step-up). `config/capital.example.toml` sets no value. CI's no-floats check now also covers `engine/ledger`. OpenAPI and `schema.ts` regenerated.
- **Tests executed (VERIFIED, local, throwaway TimescaleDB and Redis):** `test_ledger.py` with `test_capital_ledger.py` 61 passed; migrations, capital ledger and isolation 268 passed; reconciliation, orders, lifecycle, adversarial fills and halt 130 passed; risk service, roles, equity and daily loss 69 passed; API capital, RBAC, OpenAPI and owner suites 853 passed; the other API suites and `risk/tests` passed (three rate-limit tests failed only while parallel suites shared one Redis, and passed on their own; the step-up action list test needed the new action); `engine/tests` 736 passed, 4 skipped (testnet orders, owner's machine only). Mutations: the free-USDT cap removed (4 fail), a default ratio instead of O1 undecided (1 fails), the balance comparison removed (2 fail). `ruff`, `mypy` (348 files), no-floats, Bandit, governance: clean. The full suite with coverage gates: see the PR's CI run.
- **Security findings:** none. Nothing here can move money: the exchange calls are reads, and no key with transfer permission exists (A8).
- **Known limitations:** average cost is a proposal (05-accounting section 5.3), OWNER DECISION REQUIRED. A fee in BNB blocks the postings until a price source is approved. Coins held before the platform have no known cost, so selling them blocks the postings. Nothing schedules the job yet, and a deposit or a confirmed sweep still looks unexplained to the reconciler and would halt the account (fail-safe): both belong to Part B with S4-12 Part B. A share cut by the free-USDT cap is not carried over once that instruction is confirmed. No screen yet.
- **Outstanding dependencies:** #314, #315 and #316 merged on 24 Dec 2026; `main` is merged in. #71 stays open for O1 and Part B.
- **Next recommended task:** Claude Web's review of this PR.
- **Update, 24 Dec 2026 (Claude Web's review of #317 at `8e3afdc`):** G-1 fixed: a difference first seen on the second pass is recorded as `unconfirmed` in an "explained" run, and the job instructed on it. It now instructs only if the last pass's ledger comparison agreed and the run holds no unconfirmed difference (`Run.unconfirmed`); two tests (the ledger off, the balance moved), and the next run halts. G-5: CI now has a coverage gate for `engine/ledger` (>= 95%; 98.54% locally). VERIFIED locally: `test_ledger.py` and `test_capital_ledger.py` 63 passed; mutation with the G-1 check removed: 2 fail. G-2 (no instruction during a halt), G-3 (sweeps against the daily-loss and floor checks) and G-4 (deposits have no posting path) are recorded under Part B in the ticket and must be closed before O1 gets a value; with no ratio nothing can be instructed today. Merging adopts the average-cost convention: OWNER DECISION REQUIRED.

## 2026-12-16 S4-07b (#235), Phase 4 run 2 scope 2: cancel open entry orders on an L2 halt (Claude Code)
- **Objective:** on an L2 (or L3) halt of an account or of the platform, cancel that account's open entry orders, never a protective stop, never an exit; idempotent; audited; other accounts untouched.
- **Implementation completed:** `engine/execution/halt_cancel.py`: `halted_at_l2` (the account's row or the platform's) and `cancel_entries_on_halt` (under the S4-10 account lock, every live buy order is cancelled through `TestnetClient.cancel`, which looks the order up first and refuses a protective stop, an order list or an unknown type with no DELETE; the order's state is then recorded from the exchange answer with `follow.sync`; a failed cancel writes a critical `risk_events` row `halt_cancel_failed` and leaves the halt in force; one `audit_log` row `halt.cancel_entries` per pass with counts and the source label). It never places or amends and never imports `lifecycle`. **Stacked on #309**: it needs `engine.execution.follow`, which #309 moves out of the placing module. Nothing calls it on a schedule yet: the halt watcher is wired with S4-12 Part B.
- **Files changed:** `engine/execution/halt_cancel.py`, `db/tests/test_halt_cancel.py`, RISK_ENGINE_ARCHITECTURE, this file.
- **Tests executed (VERIFIED, local, throwaway TimescaleDB, mocked exchange):** `db/tests/test_halt_cancel.py` 7 passed: two entries cancelled while a protective stop and an exit are kept; a second pass sends no DELETE; no halt or L1 sends nothing; a platform L2 cancels too; a failed cancel keeps the halt and writes one critical event; another account is untouched. `engine/tests/test_order_boundary.py` and `test_execution.py` 200 passed. Mutations: exits not excluded (1 fails), no halt check (3 fail). `ruff`, `mypy` (333 files), Bandit: clean. No testnet run.
- **Security findings:** none.
- **Known limitations:** the `testnet_orders` integration test is not written here (it runs only when the owner names the run). The halt watcher is not wired.
- **Outstanding dependencies:** #309 merged; a free backend slot for its PR; CI; Claude Web's review; the owner's "merge N" (critical: order cancel path).
- **Next recommended task:** TD-33 (#261) on TD-36's branch.
- **Update, 16 Dec 2026 (run 3, Claude Web's B-1 and B-2):** `halted_at_l2` sets the account and the platform scope transaction-locally inside a savepoint that is rolled back after the read, so the caller's settings are restored and no platform scope leaks; the pass sets the account transaction-locally again after each commit. The live entries are read by a local query filtered by `account_id` explicitly (buys only). Tests: after a pass the scope is unchanged and `trading_app` sees no platform `audit_log` row; a superuser session cancels only this account's entries. `db/tests/test_halt_cancel.py` 9 passed; mutations: the scope kept (B-1 test fails), no account filter (B-2 test fails).
- **Update, 23 Dec 2026 (Phase 4 run 4, cloud session; #309 to #311 merged):** `main` (`0945660`) merged in, so the diff against `main` is this ticket's own four files. VERIFIED locally, throwaway TimescaleDB, mocked exchange, no testnet run: `db/tests` halt cancel, reconciliation and isolation 218 passed; `test_migrations.py` 58 passed; `engine/tests` 688 passed, 4 skipped (owner-only testnet tests). Mutations re-run: exits not excluded (1 fails), no halt check (3 fail), no account filter (1 fails). `ruff`, `mypy` (343 files), Bandit, governance check: clean. #235 stays open: the owner's testnet run and the halt watcher (S4-12 Part B) remain.
- **Update, 23 Dec 2026 (Claude Web's H-1 and H-2 on `bbd7b65`):** H-1: an order the exchange still shows open after the cancel attempts counts as failed, with the critical event (`OrderStillOpen`). H-2: each order is recorded in its own savepoint, so unreadable fills, a refusal, a malformed answer or a fill the database refuses write one `halt_cancel_unrecorded` warning and the pass goes on to the next entry; the row stays live and the next pass records it. The audit row gains the `unrecorded` count. VERIFIED locally: `test_halt_cancel.py` 14 passed; with reconciliation, isolation and order lifecycle 238 passed; `engine/tests` 688 passed, 4 skipped; Claude Web's two probes pass. Mutations: H-1 check removed (1 fails), H-2 handling removed (4 fail). `ruff`, `mypy`: clean. H-3 (a `new` order that never reached the exchange fails on every pass) stays open for S4-12 Part B's watcher wiring.

## 2026-12-16 TD-33 (#261), Phase 4 run 3: per-account risk-service caller keys, with N2 (Claude Code)
- **Objective:** close the tenant-isolation gap between service callers: with one shared key, any holder could ask for any account's approvals or halt answers.
- **Implementation completed:** `riskengine.auth`: `X-Risk-Key-Id`, covered by the signature (`METHOD\nPATH\nTIMESTAMP\nKEY_ID\n` + body); `parse_key_map` / `key_map_from_env` (`RISK_SERVICE_KEYS_FILE`, a secret JSON file: key id to account, current key, previous key during a rotation, enabled), validated at start (an invalid file stops the service, never showing a key); `authenticate_caller` (missing, malformed, unknown or disabled key id refused; per-key rotation). Service: with a key map every request needs its key id and the shared key is not accepted (no fallback); a body for another account is 403 `account_mismatch` on `/v1/approvals` and `/v1/halt-check`, nothing decided or recorded; answers are signed with the caller's own key. Bot: `HttpRiskClient(key_id=...)` sends and signs the key id; the strategy base reads `RISK_SERVICE_KEY_ID`. TD-36's halt-check body is unchanged. Docs: SECRETS_MANAGEMENT 6.2 (with N2: a rotation pauses that account's entries until both sides hold the new key), RUNBOOK, RISK_ENGINE_ARCHITECTURE, ADR-003 note. No key, key id or mapping committed; tests generate throwaway keys.
- **Tests executed (VERIFIED, local):** `risk/tests/test_caller_keys.py` 29 passed (A's key for B and B's for A refused on both endpoints; A's previous key accepted, B's previous and B's current under A's id refused; no key id, the shared key, an unknown, malformed or disabled key id refused; the key id is covered by the signature; answers signed with the caller's key; the bot signs exactly as the service verifies; eight invalid key maps stop the service without showing a key; single-key mode unchanged when the file is unset). Mutations: the halt-check account comparison removed (1 fails), a silent fallback to the shared key (2 fail). `risk/tests` and `engine/tests`: 1039 passed, 8 skipped. `ruff`, `mypy`: clean.
- **Security findings:** this closes #261 (pending review).
- **Known limitations:** compose and CI still run single-key mode (no key map file), which is unchanged behaviour; a deployment with a second account must set the key map. Stacked on TD-36.
- **Outstanding dependencies:** TD-36 (#314) merged first; CI; Claude Web's review; the owner's "merge N".
- **Next recommended task:** S4-13 Part A.
- **Update, 23 Dec 2026 (Phase 4 run 4, cloud session; Claude Web's L-1 to L-3):** TD-36's branch with `main` (`0945660`) merged in.
  - L-1 fixed in code. Disabling an account raises its L2 halt (0008), but `platform_clear_halt` (0013) can clear that halt while the account stays disabled, so the halt alone did not meet requirement 5. Migration 0022 adds `risk_account_active` (one boolean, session account only, `risk_app` may execute it and still cannot read `accounts`); with per-account keys both endpoints refuse a disabled account with 403 `account_disabled`, record nothing, and answer 503 if the status cannot be read. No new account status.
  - L-2 (a 401 is signed with the shared key, so the bot reads it as unverified) documented and tested. L-3 (the key map is read only at start) in the RUNBOOK.
  - VERIFIED locally, throwaway TimescaleDB: `risk/tests` with the database 554 passed; `engine/tests` and `risk/tests` without it 1141 passed, 9 skipped; `test_migrations.py` 60 passed (0022 round trip, 0021 frozen by hash); risk service, isolation and gate database tests 200 passed. Mutations: the disabled-account check removed (4 fail), the account comparison removed (2 fail). `ruff`, `mypy` (344 files): clean.
  - Known limitation: single-key mode (today's default, one account) does not check the status; there the L2 halt set on disabling is the only guard.
- **Update, 23 Dec 2026 (Claude Web's K-1 and K-2 on `1d4f672`):** the key map is refused, and the service does not start, when a secret (current or previous, enabled entry or not) appears in more than one entry or equals `RISK_SERVICE_KEY` or `RISK_SERVICE_KEY_PREVIOUS` (K-1), or when any JSON key is written twice (K-2, the TD-30 rule, now `contracts.unique_keys`). No error shows a key. VERIFIED locally: `test_caller_keys.py` 47 passed; `risk/tests` with the database 567 passed; risk service, daily loss and equity database tests 54 passed. Mutations: K-1 check removed (12 fail), K-2 hook removed (1 fails). `ruff`, `mypy`: clean. Still open, low: K-3 (compose passes no key map; needed before a second account), K-4 (single-key mode does not check the account status), K-5 (`/v1/approvals` does not count `account_mismatch` or `account_disabled`).

## 2026-12-15 TD-36 (#267), Phase 4 scope 5: the halt check carries a request id the answer must echo (Claude Code)
- **Objective:** close #264 finding N1: a signed "not halted" answer could be replayed within the freshness window, because two checks for the same account in the same second had the same request signature.
- **Implementation completed:** `POST /v1/halt-check` body is exactly `{"account_id", "request_id"}`, both canonical non-nil uuids (TD-30); anything else, the old shape included, is 400 `invalid_request`, `malformed_body`. Every 200 answer echoes `request_id` inside the signed body (the F1 response signature covers it); the service stores nothing (option A). `HttpRiskClient.halt_reason()` sends a fresh uuid4 per check and returns `halt_unknown` (no entry) for an answer whose signed body does not echo its own id. No change to halt semantics, `read_halt`, limits or the approvals endpoint. S4-09 ticket and RISK_ENGINE_ARCHITECTURE updated; the Freqtrade container test's fake service echoes the id.
- **Files changed:** `risk/src/riskengine/app.py`, `engine/strategy/risk_http.py`, `risk/tests/test_halt_check.py`, `risk/tests/test_halt_check_db.py`, `risk/tests/test_response_signature.py`, `engine/tests/test_risk_http.py`, `engine/strategy/container_tests/test_risk_service_in_freqtrade.py`, the two docs, the TD-36 ticket, this file.
- **Tests executed (VERIFIED, local):** `risk/tests` and `engine/tests` 1010 passed, 8 skipped; `risk/tests/test_halt_check_db.py` 6 passed (throwaway TimescaleDB). New: two same-second checks carry different signatures; each answer echoes its own id; the old body and every bad request id are malformed; each check sends a fresh id; an answer captured for one check is refused for another; an answer without this check's id is `halt_unknown`. Mutations: the bot without its echo check (4 fail), the service without its echo (2 fail). `ruff`, `mypy` (325 files), Bandit: clean.
- **Security findings:** this closes N1.
- **Known limitations:** both sides change together. A bot from before this change gets 400 from the new service, and the new bot gets an answer without its id from an old service; both read as `halt_unknown`, so no entry is made (fail closed). TD-33 (#261) touches the same files and is stacked on this branch.
- **Outstanding dependencies:** CI; Claude Web's review; the owner's "merge N".
- **Next recommended task:** TD-33's PR.
- **Update, 23 Dec 2026 (Phase 4 run 4, cloud session; #309 to #311 merged, so a slot is free):** `main` (`0945660`) merged in; the only conflict was this register. #309's reconciliation read and this ticket's echo are both kept in `app.py`; the module docstring now describes the new body. VERIFIED locally (throwaway TimescaleDB): halt check, response signature, client and engine tests 738 passed, 4 skipped (owner-only testnet tests); `test_halt_check_db.py` and `test_risk_service_db.py` 55 passed. Mutations re-run: the bot without its echo check, 4 fail; the service without its echo, 6 fail; restored, 112 pass. `ruff`, `mypy` (341 files): clean. The Freqtrade container test runs in CI (`stack` job).

## 2026-12-16 S4-12 Part A (#70), PR #309: Claude Web's review fixes R-1 to R-3 (Claude Code)
- **Objective:** the owner chose "fix #309 first, then merge" (15 Dec 2026, 22:47 UTC). R-1: a fill during a run caused a false L2 (three races). R-2: the risk read relied on RLS alone. R-3: `Schedule` failures were silent, and nothing starts it yet.
- **Implementation completed:** migration 0019 changed in place (unmerged): `fills_through BIGINT` (NULL only when stale) and a matching `reconciliation_record` argument. Runner: balances read first, then open orders and trades; fills counted by id after the baseline's `fills_through`; the baseline taken only from a run with no in-flight or unconfirmed difference; an order missing from the open list with a trade in this run's list is in flight; a pass with an unexplained difference waits out the 10 s window and re-reads under the same lock, and only differences present in both passes are recorded unexplained (no conflict with ADR-011 found: the re-read waits out its own in-flight window). Risk read: every subquery names the account. `Schedule._once` logs the error type; S4-12 Part B wires the schedule and `on_fill()`.
- **Tests executed (VERIFIED, local, throwaway TimescaleDB):** failing first on head `ffe0506`: race 1 (double count) `unexplained` instead of clean, race 2 (fill between the trade lists and the balances) `unexplained`, race 3 (order filled after the sync) `unexplained` instead of explained, a transient difference `unexplained` instead of no halt. After the fix: `db/tests/test_reconciliation.py` 25 passed (the four race tests and the R-2 superuser test included); `engine/tests/test_reconcile.py` and `risk/tests/test_reconciliation_gate.py` 49 passed (R-3 log test included). Mutation: the time window restored in place of the id window, the double-count test fails. `db/tests/test_isolation.py`, `test_risk_service.py`, the 0019 round trip, the 0018 hash and `risk/tests/test_risk_service_db.py`: 245 passed. `ruff`, `mypy`: clean.
- **Security findings:** none new.
- **Known limitations:** the re-read holds the account lock for 10 s when a pass finds an unexplained difference (a submit waits; intended). `myTrades` paging (default 500, no `fromId`) is noted for Part B.
- **Outstanding dependencies:** CI; Claude Web's re-review; the owner's "merge 309".
- **Next recommended task:** restack #310 and #311 (C2).

## 2026-12-15 S4-06 Part A (#64), Phase 4 scope 3: the trade-permission gate, no invented value (Claude Code)
- **Objective:** ADR-008's gate before sizing: eight independent checks, cash by default; the owner sees why each strategy and pair is idle.
- **Implementation completed:** `riskengine.gate` (eight checks; every failing reason reported; an exception refuses `<check>_error`; thresholds only from `config/permission_gate.toml` with `approved = true`, none set, so `<check>_not_configured`; unwired inputs `<check>_input_unavailable`; regime reason names the proposed rule; ML drift passes while no model ships); wired as check 2 of the pre-trade steps (the S4-04 stub replaced; the test flag kept because the later-check tests depend on it, production never sets it); every gate refusal recorded in `risk_events` (info, strategy, pair, reasons); migration 0021 `not_trading_because()` for the API (`api_app` still cannot read `risk_events`); `GET /api/v1/not-trading-because` (viewer, active account only); the dashboard page "Not trading because" with a shell link. Stacked on #310 (0020) and #309 (0019).
- **Tests executed (VERIFIED, local, throwaway TimescaleDB and Redis):** `risk/tests` 405 passed (new `test_permission_gate.py`: each condition refuses independently, band edges pass, every reason reported, unavailable inputs refuse, missing and unapproved values refuse, an exception in each check refuses, malformed configurations refused, the repository config sets no value, production refuses with each check's reason); risk DB tests 96 passed (new: a gate refusal is recorded with every reason); 0021 function, 0020 hash and 0021 round trip, API route (cross-account), RBAC declaration and OpenAPI contract: 22 passed; web: lint, typecheck, 17 files 226 tests passed. Mutations: approval ignored (1 fails), exception swallowed (8 fail), function without the account filter (2 fail). `ruff`, `mypy` (341 files), Bandit on the changed Python: clean.
- **Security findings:** none.
- **Known limitations:** no threshold is approved and no market input is wired, so every entry is refused at the gate (intended). The API shows the latest recorded refusal per strategy and pair; a pass is not recorded yet. Playwright for the page waits for #181.
- **Outstanding dependencies:** #309 and #310 merged first; CI; Claude Web's review; the owner's "merge N"; the threshold values (owner decision, listed in the PR).
- **Next recommended task:** Phase 4 scope 4 (TD-33), built on its branch while the workstream A cap is full.

## 2026-12-15 TD-35 (#266), Phase 4 scope 2: the API reads only the order and fill columns it serves (Claude Code)
- **Objective:** #266 items 1 and 2 (item 3, the cursor range, is done in #271): enforce S4-16's "never served" list in the database, not only in the query code.
- **Implementation completed:** migration 0020 (follows 0019; stacked on PR #309 until it merges): revokes 0018's table-level SELECT for `api_app` on `orders` and `fills` and grants column-level SELECT on exactly `orders (id, account_id, venue, pair, side, order_type, quantity, price, state, filled_quantity, created_at, updated_at)` and `fills (id, account_id, order_id, quantity, price, fee, fee_asset, filled_at)`. The RLS policies use `account_id` only, which is granted. Downgrade restores 0018's grant.
- **Files changed:** `db/migrations/versions/0020_orders_column_grant.py`, `db/tests/test_orders.py`, `db/tests/test_migrations.py`, this file.
- **Tests executed (VERIFIED, local, throwaway TimescaleDB and Redis containers):** `db/tests/test_orders.py` and the 0020 round trip: 35 passed (new: `has_column_privilege` for every column of both tables, granted exactly for the listed ones; `SELECT client_order_id`, `source_id`, `exchange_order_id`, `trade_id` and `SELECT *` as `api_app` are permission denied). S4-16 API tests (`api/tests/orders`, `test_orders_cursor_unit.py`) unchanged: 21 passed. Mutation: with the whole-table grant added back, the 7 TD-35 tests fail; restored, they pass. `ruff`, `mypy`: clean.
- **Security findings:** none new; this closes #265's L1.
- **Known limitations:** stacked on #309 (0019); it is rebased onto `main` when #309 merges.
- **Outstanding dependencies:** #309 merged first; CI; the owner's "merge N" (critical: grant change).
- **Next recommended task:** Phase 4 scope 3 (S4-06 Part A).

## 2026-12-15 S4-12 Part A (#70), Phase 4 scope 1: reconciler, run records, order trace (Claude Code)
- **Objective:** reconcile each account with the exchange on start, every 60 s and on every fill (ADR-011 R1 to R7); record every run; trace an order to its approval; refuse entries until the account is reconciled.
- **Implementation completed:** migration 0019 (`reconciliation_runs`, append-only, forced RLS; `reconciliation_record`, SECURITY DEFINER, session account only, an `unexplained` run raises L2 for that account through `halt_apply` with a critical `risk_events` row in the same transaction, a `stale` run a warning; `v_order_trace`, `security_invoker` and `security_barrier`, no identifier output, granted to no application role). `engine/reconcile/`: `classify` (pure, Decimal only, ADR-011 tolerances: 10 s in flight, one `LOT_SIZE` step for a base asset, 1e-8 for USDT fees), `runner.run` (under the S4-10 account lock; applies live orders' exchange state first; any exchange read failure is a `stale` run that confirms no balance) and `Schedule` (start, 60 s, at once on a fill). `TestnetClient`: read-only `open_orders`, `balances`, `step_sizes`, `trades` on the existing retry path (an unanswered read is `OutcomeUnknownError`); fill times now kept to the millisecond with integer arithmetic. `engine.execution.follow`: `account_lock`, `sync` and `reconcile` moved unchanged out of `lifecycle` (re-exported), so the reconciler never imports the one placing module (A0, ADR-014; the boundary test caught the first draft). Risk service: right after the halt, refuses `reconciliation_pending` (no success since the latest start run), `reconciliation_stale` (last success over 120 s ago, database clock), `reconciliation_unexplained` or `reconciliation_unknown` (unreadable); `decide_safely` requires the state. 0018 frozen by hash; 0019 round trip; `reconciliation_runs` in the isolation probes.
- **Finding, fixed before the PR:** a plain (definer) trace view returned every account's orders, because the migration role is a superuser in compose and CI and superusers bypass row-level security even with FORCE. Now `security_invoker`; a catalog test checks `pg_class.reloptions`.
- **Tests executed (VERIFIED, local, throwaway TimescaleDB container on port 55432, never the owner's volume):** `db/tests/test_reconciliation.py` 19 passed; `risk/tests/test_risk_service_db.py`, `test_adversarial_db.py` and the reconciliation file together 109 passed; the affected DB, risk and engine files (isolation, migrations with the 0019 round trip and 0018 hash, order lifecycle, orders, adversarial fills, every risk test, the reconciler, order boundary, execution, adversarial part B, testnet orders) 981 passed, with the risk-service DB tests failing only on the local 50-connection limit (Windows async psycopg; rerun green as above). `engine/tests/test_reconcile.py` and `risk/tests/test_reconciliation_gate.py` 47 passed. Mutation checks, each failing as intended and restored: unknown-order check removed (1 fails), in-flight window ignored (8), rounding tolerance removed (5), pipeline step removed (6), staleness ignored (3), view without `security_invoker` (2: cross-account and catalog), `reconciliation_record` without its L2 call (2). `ruff`, `ruff format`, `mypy` (331 files): clean; Bandit on the changed Python: no issue; governance check: 0 problems.
- **Security findings:** the trace view leak above (fixed). No key, key id or account identifier recorded; differences carry kinds, pairs or assets and Decimal strings only.
- **Known limitations:** `v_order_trace` is granted to no application role: under `security_invoker` a reader needs `orders.client_order_id` (the join key) and `risk_approvals`, which the review forbids for the API (decision needed). A deposit, withdrawal or testnet balance reset outside the platform is unexplained and halts the account (the safe failure). Simulated accounts: the label is carried (R7); no simulated exchange source exists yet. Exits are not affected (contract v1 has no sell side). Part B (stop presence, induced-difference testnet run) stays BLOCKED; #70 stays open.
- **Outstanding dependencies:** CI; Claude Web's review; the owner's "merge N" (critical).
- **Next recommended task:** Phase 4 scope 2 (TD-35, stacked on this PR's migration), scope 3.

## 2026-12-15 Phase 4 status report (scope 10) (Claude Code)
- **Objective:** one status report for Phase 4 after this run: per issue, its state and PR; the tests; the owner inputs and what each unlocks; open risks. Not a completion report.
- **Implementation completed:** `docs/reports/phase-04-status.md`.
- **Tests executed:** governance check (see the PR).
- **Security findings:** none new (the v_order_trace finding is recorded in #309).
- **Known limitations:** TD-33 (#261), S4-07b (#235), S4-13 (#71), S4-14 Part C and the side scopes S1 (#223 comparative study) and S3 (local stack run-through) were not started in this run.
- **Outstanding dependencies:** the owner's "merge N" (non-critical docs).
- **Next recommended task:** the owner's merges of #309, #310, #311; then TD-36's PR, TD-33, S4-07b.
- **Update, 16 Dec 2026 (Phase 4 run 2):** the report records #309's review fixes (R-1 race under open risks), the restack of #310 and #311, and the CI results Claude Web noted; the S4-06 ticket gains a Part B notes paragraph with #311's low findings L-1 to L-3.

## 2026-12-15 Test follow-ups for #272 and #273 (#72, #223), Phase 4 side scope S2 (Claude Code)
- **Objective:** Claude Web's review items on #272 (L-1, L-2) and #273 (the owner brief's nine cases, the candidates input, the regime statistics).
- **Implementation completed:**
  - #272 L-1: `test_a_delete_is_sent_only_for_a_plain_entry_order` accepts only the exceptions the client documents for `cancel` (`ProtectiveStopError`, `ExchangeError`, `OutcomeUnknownError`); any other exception fails it.
  - #272 L-2: `db/tests/test_adversarial_fills.py`: the same trade id redelivered with another quantity (smaller, larger, equal) is a duplicate or refused; the recorded total never changes.
  - #273: the known answers are mapped to the brief's cases by number; gaps added: case 3 at 0.0001% beyond the band (100 and 120.00012), case 5 (a window crossing the period start is not counted by `data_coverage`), case 7 (a zero or negative close never qualifies in `sideways_runs` or `data_coverage`), case 8 (the first qualifying day is sideways, the day before is not), case 9 (the reason names the rule and counts only); case 2 asserts the sideways reason.
  - #273: `load_candidates` refuses any JSON number in the `--candidates` file (numbers must be strings; `r` may be null); `regime_stats` takes trades in entry-day order, names its metric "sequential per-regime trade drawdown" in the output, and reports "R unavailable" when R was not recorded (never derived).
- **Files changed:** `engine/tests/test_adversarial_part_b.py`, `db/tests/test_adversarial_fills.py`, `backtest/src/backtest/sideways_sensitivity.py`, `backtest/tests/test_sideways_sensitivity.py`, this file.
- **Tests executed (VERIFIED, local):** `engine/tests/test_adversarial_part_b.py` 13 passed; `db/tests/test_adversarial_fills.py` 16 passed (throwaway TimescaleDB); `backtest/tests/test_sideways_sensitivity.py` and `test_g1.py` 77 passed, the study file 49 after the last change. Mutations: an undocumented exception from `cancel` fails the L-1 test; JSON numbers accepted fails the candidates test; no entry-day sort fails the order test (each mutant first survived a weaker version of the test, which was then strengthened). `ruff`, `mypy` (325 files): clean.
- **Security findings:** none.
- **Known limitations:** no rule changed: `SIDEWAYS_DAYS`, `SIDEWAYS_BAND` and the "proposed" status are untouched (owner deferred, 15 Dec 2026).
- **Outstanding dependencies:** CI; the owner's "merge N" (non-critical).
- **Next recommended task:** side scope S1 (#223 comparative study) when the research catalog's recorded runs are available locally.

## 2026-12-15 Phase and issue sync to GitHub, A62 (#275) (Claude Code, project thread)

- **Objective:** on the owner's validation and approval of all phases needed for deployment (15 Dec 2026, 15:17 and 15:18 UTC), confirm every phase, milestone and issue is on GitHub in sync with the Markdown specs; file what is missing; record A62.
- **Implementation completed:** compared every spec file in `docs/sprint-1/issues/` and `docs/roadmap/issues/` with all 143 GitHub issues (REST, open and closed): every existing spec had an issue, no duplicate spec IDs (VERIFIED). Gaps were work implied but never ticketed. Filed 30 issues, none READY: S2-15 epic #276 and S2-16 #277 (specs in open PR #206, bodies copied with a sync note), S2-15a to S2-15k #278 to #289 (15 Dec AfrikaFX pack), S2-17 to S2-21 #290 to #294 (system health and bot state, Markets, Performance, Strategies, activity log), S2-22 #295, S3-13 #296, S4-17 #297 (risk status and stop verification reads), S4-18 #298, S4-19 #299, S5-10 #300, S6-11 #301 (logs, metrics, dashboard), S6-12 #302 (notifications), S6-13 #303, S8-05 #304 (O22 data protection), S8-06 #305 (go-live cutover runbook); tracking issue #275. Each is in its phase milestone. Milestones set on 23 issues that had none; stale `status:ready`/`status:blocked` labels removed from 7 closed issues (#42, #49, #58, #59, #135, #141, #142).
- **Files changed:** 28 new spec files; BACKLOG, issue index and phase tables (2, 3, 4, 5, 6, 8); decision register (A62); this register.
- **Tests executed:** none needed for docs; governance check run before the PR (result in the PR).
- **Security findings:** none. No secrets, hosts or personal data in any spec.
- **Known limitations:** S2-15 and S2-16 spec files stay in PR #206 until it merges. Phase 7 and 9 had no gaps (S7-06/S7-07 cover finding fixes; S9-03 covers maintenance). Issues #41 (S2-07) and #43 (S2-09) look done but are open: owner check (INFERRED).
- **Outstanding dependencies:** OWNER DECISION REQUIRED for "merge N" of this PR (it edits the decision register); C12 (S2-15g); O22 (S8-05).
- **Next recommended task:** Claude Web refines S2-15h and S2-16a for the frontend track.
- **Update, 24 Dec 2026 (owner: refresh #306 for review; Claude Web, cloud session):** `main` (`5f3eab6`) merged in; the only conflict was this register, resolved keeping every entry. S2-15g (#289) moved to Phase 8 on the owner's decision of 24 Dec 2026 (15:56 UTC); C12 stays undecided. Milestone counts re-read from GitHub. A62's text is unchanged.

## 2026-12-15 S4-16 (#234), batch 14 F3: "Show older" cannot append a page twice (Claude Code)
- **Objective:** Claude Web's review of #271: a double tap on "Show older" could request and append the same page twice.
- **Implementation completed:** `singleFlight(flag, run, onBusy)` in `web/src/features/orders/view.ts`: one request at a time per list, the flag set synchronously before any re-render and cleared when the call settles (success or failure). `OrdersClient` keeps one flag per list (`useRef`) and a loading state; the button is `disabled` and `aria-busy` while a page loads and reads "Loading older…". No new dependency.
- **Files changed:** `web/src/features/orders/{view.ts,Orders.tsx,OrdersClient.tsx,Orders.test.tsx}`, this file.
- **Tests executed (VERIFIED, local):** `vitest run src/features/orders`: 18 passed (4 new: a second tap in flight is not requested, a later tap is; a failure clears the state; both buttons disabled while loading). Mutation: without the in-flight check, the double-tap test fails (1 failed, 17 passed); without `disabled`, both button tests fail (2 failed, 16 passed); restored, 18 passed. Full web suite: 16 files, 220 passed. `pnpm run lint` and `pnpm run typecheck`: clean.
- **Security findings:** none.
- **Known limitations:** no browser-level tap test (the web package has no DOM test environment; adding one is a new dependency). BACKLOG's S4-16 row is updated by the sync PR #270, not here, to avoid a conflict.
- **Outstanding dependencies:** CI; the owner's "merge N" (non-critical).
- **Next recommended task:** batch 14 step G after #270 merges; steps 1 and 6.

## 2026-12-15 S2-11 (#45), batch 14 F2: the e2e seed runs only in GitHub Actions CI (Claude Code)
- **Objective:** the owner accepted `.github/scripts/e2e_seed.py` on the TD-11 price-writer allow-list (15 Dec 2026) only with a CI-only guard proven by tests.
- **Implementation completed:** `require_ci()` runs first in `main()`, on both paths (users and `--prices-only`): unless `GITHUB_ACTIONS` and `CI` are both exactly `"true"` it exits 1 with "refused", before any key is read, any connection is opened or any file is written. The workflow passes both variables into the api container for the prices path (`exec -T -e GITHUB_ACTIONS -e CI api`). Positive Playwright account-name assertions use `{ exact: true }`; the negative `toHaveCount(0)` checks stay substring matches (stricter). `main` merged in.
- **Files changed:** `.github/scripts/e2e_seed.py`, `.github/workflows/ci.yml` (one line), `engine/tests/test_e2e_seed_ci_only.py` (new), `api/tests/test_price_stream_display_only.py`, `web/e2e/overview.spec.ts`, this file.
- **Tests executed (VERIFIED, local):** the new file and the TD-11 and scan-gate tests: 59 passed. Refusal: 15 variable cases (each variable missing, empty, `false`, `True `, `TRUE`, `1`, `yes`, and both missing) on both paths, with `create_engine` and `redis.Redis.from_url` patched to fail the test if called, and the users file checked unwritten. Allowed only with both exactly `"true"` (both paths). The allow-list holds `.github/scripts/e2e_seed.py` as the only entry outside the code trees, no pattern; the import check still catches `redis`, `redis.asyncio`, `tradeapi.market`, `engine.marketfeed` and `websockets` in a synthetic module. No Dockerfile copies the build context root or `.github`, and compose mounts nothing from `.github`. Every price written is `simulated`. Mutation: with `require_ci()` removed, 30 refusal tests fail (30 failed, 4 passed); restored, 34 passed. `engine/tests`: 695 passed, 4 skipped. `ruff`, `ruff format`, `mypy` (330 files), `bandit` on the seed: clean. Governance check: 0 problems.
- **Security findings:** the Debian base-image findings stay (A56; see the PR for the table). No `.trivyignore`, no apt pins.
- **Known limitations:** the e2e job itself runs only in CI (the browsers are not run on the owner's machine).
- **Outstanding dependencies:** CI on the new head; TD-16 (#188) for `images`; the owner's "merge N" (critical).
- **Next recommended task:** batch 14 F3.

## 2026-12-08 S2-11 (#45): CI web checks, Playwright, Trivy and ZAP (Claude Code)
- **Objective:** test and scan the dashboard, its end-to-end flows and the container images on every PR (A43), and make `governance-checks` require the new jobs.
- **Implementation completed:** `web` job: `pnpm audit --audit-level high`. New jobs: `e2e` (compose db, redis, api and web; two seeded users with their own accounts; a recorded price fixture labelled `simulated`; Playwright in Chromium), `images` (api and web images; Trivy fails on CRITICAL/HIGH with a fix available), `dast` (ZAP baseline against the dashboard; fails on High). Reports kept as artifacts for 30 days. `governance-checks` needs all three. Trivy and ZAP run as images pinned by digest; actions pinned by SHA; `contents: read`; no secrets (every value generated per run).
- **Files changed:** `.github/workflows/ci.yml`, `.github/scripts/{ci_random_env.sh,e2e_seed.py,trivy_count.py,zap_gate.py}`, `web/playwright.config.ts`, `web/e2e/`, `web/package.json`, `pnpm-lock.yaml`, `.gitignore`, `engine/tests/test_ci_scan_gates.py`, `docs/tooling-inventory.md`, this register.
- **Tests executed:** ruff, mypy, `pytest engine/tests/test_ci_scan_gates.py` (11 passed); web typecheck and lint; `pnpm audit --audit-level high` ("No known vulnerabilities found").
- **Results:** the new jobs run only in CI (the e2e stack and the browsers are not run on the owner's machine, which is low on memory). See the PR.
- **Security findings:** see the PR and the scan reports.
- **Known limitations:** stacked on S2-10 (#170), which is held for the owner's screenshot review. The canary PR (vulnerable dependency plus an XSS sink) is opened after this PR's own run is green, then closed unmerged.
- **Outstanding dependencies:** #170 merge; the owner's "merge N".
- **Next recommended task:** S2-05b (step-up screens), after S2-11.

## 2026-12-15 Docs: batch 14 F1 on the sync PR (#231, PR #270) (Claude Code)
- **Objective:** batch 14 F1. Bring PR #270 up to date with the merges of #269, #271, #272 and #273 and apply Claude Web's R1.
- **Implementation completed:** `main` (`87c7f7f`) merged in; conflicts in BACKLOG and this file resolved keeping every entry and #269's TD-35 to TD-37 rows and ticket files. R1: TD-33's N1 contract replaced by "N1 is TD-36 (#267), its own PR, using #267's design", and N2 (rotation pauses entries until both sides hold the new key) added to its scope; BACKLOG Now table replaced by batch 14's (step 8 TD-33 + N2, 8b TD-36, 9 TD-37 with #268's rule; "Claude Web to reconcile" removed); O14 "partly resolved, owner to confirm"; status block: migrations completed to 0018, #181 listed once (HELD); TD-36 READY (Claude Web, 15 Dec 2026, after #269 merged at `87c7f7f`); TD-37 held until A61 is in effect; DONE rows for S3-12 Part C (#273), S4-14 Part B (#272) and S4-16 Part B (#271). The three "probably resolved" queue items keep "owner to confirm". No historical decision row changed.
- **Files changed:** `docs/roadmap/BACKLOG.md`, `docs/progress-register.md`, `docs/decision-register.md` (O14 queue line only), TD-33, TD-36 and TD-37 ticket files.
- **Tests executed:** see the PR (governance check).
- **Security findings:** none.
- **Known limitations:** none beyond the owner's confirmations already listed.
- **Outstanding dependencies:** the owner's "merge N" (critical: governance document); step G (A61 recording) follows this merge.
- **Next recommended task:** batch 14 F2, F3, then step G after this merge.
- **Update, 24 Dec 2026 (owner: refresh #270 for review; Claude Web, cloud session):** `main` (`5f3eab6`) merged in; conflicts in this register and the S4-06, TD-33 and TD-36 tickets resolved keeping every entry, with the two TD states set to DONE. BACKLOG brought to what is really merged (#274, #309 to #316), the Now table rewritten, TD-38 (#318) and TD-39 (#319) added with their ticket files, the status block re-read from GitHub, and `docs/reports/phase-04-status.md` updated. The decision register is unchanged by this update. Rows for the tickets the owner decided on 24 Dec are left to PR #320, which records those decisions. After #317 merged (`c2bd319`, 24 Dec, 16:17 UTC) `main` was merged in again and its rows here, in BACKLOG and in the Phase 4 report set to merged. The same was done after #320 merged (`1833be6`, 24 Dec, 17:01 UTC; #53 and #214 closed), and again after #338, #341 and #339 merged (24 Dec, evening).

## 2026-12-14 Docs: sync before batch 13 (#231) (Claude Code)
- **Objective:** batch 13 step 0. Bring BACKLOG, the register status and the decision-register owner queue up to date after the 14 Dec merges, and refine the batch's tickets.
- **Implementation completed:** BACKLOG: DONE with commits for #246 `cfd4221`, #219 `1303026`, #258 `1e377dc`, #259 `848d9a4`, #260 `aad5027`, #263 `08bf31a`, #265 `d51f879`, #264 `94d8baf` (merged during this PR; `main` merged in); the stale duplicate TD-21 row removed; batch 13 Now table; done owner actions removed (A1.3, "merge 246", "merge 219"); line 3 wording only. Register status block refreshed from GitHub (milestones, migrations 0001 to 0018, CI head, A59 wording). Decision-register owner queue only: Phase 2 start, O14 and A48 detail marked "probably resolved, owner to confirm" with evidence; an A1.3 line added as resolved (14 Dec 13:11 UTC, #258); no historical decision row changed. Ticket control sections (READY) for S3-12 Part C, S4-14 Part B, S4-06 Part A, S4-16 Part B and TD-33 (+N1).
- **Not done, on purpose:** the batch asked to file "TD-35" for #264's N3 and N2. Claude Web's #269 (open) already filed TD-35 (#266, #265's L1 and L2), TD-36 (#267, N1) and TD-37 (#268, N3), so a new TD-35 would duplicate a number. #268's N3 rule (rate above the approved entry price) differs from batch 13's (quantity x |rate - stop| above the approved risk amount), and N2 (rotation pauses entries) has no ticket. Flagged for Claude Web; step 9 waits for A61 anyway.
- **Files changed:** `docs/roadmap/BACKLOG.md`, `docs/decision-register.md` (owner queue only), five ticket files, this file.
- **Tests executed (VERIFIED):** `python .github/scripts/governance_check.py`: 0 problems.
- **Security findings:** none.
- **Known limitations:** the three "probably resolved" items need the owner's confirmation. The A61 recording PR (after the owner's approval) will close #204 and supersede #205.
- **Outstanding dependencies:** the owner's "merge N" (critical: governance document).
- **Next recommended task:** batch 13 steps 1 to 4.

## 2026-12-15 S3-12 Part C (#223), batch 13 step 2: sideways-rule sensitivity study (Claude Code)
- **Objective:** evidence for the owner's #223 decision. No rule changed: `SIDEWAYS_DAYS` 60, `SIDEWAYS_BAND` 0.20 and the "proposed" status stay; every G1 verdict stays provisional.
- **Implementation completed:** keyword `days` and `band` (defaults = the proposed rule) on `g1.within_sideways_band`, `sideways_runs`, `g1()`, the new public `g1.data_coverage`, and `regime.classify_at` and `classify`. New `backtest.sideways_sensitivity` and CLI: the 5 x 5 grid; runs and label shares per pair; criterion 1 per period in reference mode and per pair; the comparative part for candidate runs; JSON and CSV only outside the repository. Doc `docs/research/SIDEWAYS_SENSITIVITY.md` (how to run, no results).
- **Finding (#223 brief case 6):** `sideways_runs` slid by list position, so a run could span a missing or repeated day. Fixed: a window must be consecutive calendar days (`g1.consecutive_days`). Failing-first: the two new tests fail on `main`'s code and pass now. The existing boundary test's two-run fixture (the same 60 dates repeated) is replaced with 120 consecutive days, with the same expectation; the old fixture also passes on the fixed code (Claude Web's review, 15 Dec 2026).
- **Tests executed (VERIFIED, local):** `backtest/tests`: 481 passed, 2 skipped before the last additions; the study's file: 40 passed; `sideways_sensitivity.py` 100%, `g1.py` 100%, `regime.py` 100%, package 97%. Mutation: with the repository-path refusal removed, 4 tests fail. `ruff`, `ruff format`, `mypy` (322 files): clean. The owner brief's nine known-answer cases are not in the repository; nine cases covering the same situations are named in the test file for Claude Web to map.
- **Security findings:** none. Reason texts name the rule and counts only (A32).
- **Known limitations:** the local run used public Binance Vision daily candles and illustrative periods (the research catalog and private store need the database, which was unavailable locally), so the comparative part was skipped. Results are outside the repository; the matrix is in the batch report.
- **Outstanding dependencies:** the owner's "merge N" (non-critical); the owner's #223 decision.
- **Next recommended task:** batch 11e B2 after the owner's rule.

## 2026-12-15 S4-14 Part B (#72), batch 13 step 5: adversarial tests for S4-09 and S4-10 (Claude Code)
- **Objective:** attack the merged risk client (S4-09) and order client and lifecycle (S4-10) with fakes, and show every attack fails closed. Tests only; no production code changed.
- **Implementation completed:** `engine/tests/test_adversarial_part_b.py`: random well-formed forged signatures (property); genuine answers swapped between two requests in flight (reordering); every prefix of an approve body and of a clear halt answer (truncation, both signed for the full body and for the prefix); a halt landing between approval and send, which also spends the approval; any amount from 0 to 2 in steps of 1e-8 is confirmed only when above 0 and within the approved quantity (property); the same client order id placed 2, 3 and 5 times gives one order; any schedule of timeouts, lost answers, 5xx and 429 looks the order up before every send and never creates two orders (property); a DELETE is sent only for a plain entry order, over random order types and list ids (property). `db/tests/test_adversarial_fills.py`: 12 seeded sequences of shuffled, partly repeated partial fills through the 0017 functions (total equals the distinct trades; `partially_filled` until full, then `filled`), and one trade too many refused with nothing changed.
- **Tests executed (VERIFIED, local):** the new engine file: 13 passed; `engine/tests`: 649 passed, 4 skipped. Mutation: with `require_cancellable` removed from `cancel`, the DELETE property fails. `ruff`, `ruff format`, `mypy` (322 files): clean. The database file is **NOT VERIFIED locally** (Docker Desktop failing on this machine after the disk filled); CI's `database` job runs it.
- **Security findings:** none: no attack succeeded, so no TD was filed.
- **Known limitations:** the separate required CI job for the adversarial layer stays out of scope (a critical workflow change).
- **Outstanding dependencies:** the owner's "merge N" (non-critical: tests only).
- **Next recommended task:** batch 13 steps 1, 6 and 8 (critical, Track A).

## 2026-12-15 S4-16 Part B (#234), batch 13 step 4: orders and fills screen, and #265 finding L2 (Claude Code)
- **Objective:** a phone-first, read-only screen of the signed-in user's own orders and fills, every value labelled; and L2: a fill cursor whose id overflows bigint is 422, not 503.
- **Implementation completed:** `/orders` page (`web/src/features/orders/`: pure `view.ts`, presentational `Orders.tsx`, `OrdersClient.tsx`); the API client's `orders` and `fills`; an "Orders and fills" link in the shell, account view only. One card per row; labels TESTNET, SIMULATED or UNAVAILABLE (never LIVE); no id of any kind shown; "Show older" while the API gives a cursor; a failed further page keeps the rows and says so; 401 to login, admin context and no active account get their own states; 403, 404 and 503 never invent a value. L2: `fill_cursor` refuses an id above 2**63 - 1 (`invalid_cursor`, 422).
- **Tests executed:** L2 unit tests (`api/tests/test_orders_cursor_unit.py`): 6 passed; with the guard removed, 3 failed (VERIFIED, local). A database route test for L2 was added to `api/tests/orders/`. Vitest component tests (`web/src/features/orders/Orders.test.tsx`): **NOT VERIFIED locally**: the C: drive was full (0 bytes, then about 1.5 GB) and the web install could not complete; CI's `web` job is the evidence. The Playwright case waits for #181.
- **Security findings:** none.
- **Known limitations:** L1 (column-level grant) is TD-35 #266, not here. No screenshot yet (local build not possible).
- **Outstanding dependencies:** CI green; the owner's "merge N" (non-critical).
- **Next recommended task:** batch 13 steps 5, 6 and 8 (#264 merged).

## 2026-12-14 S4-09 (#67): batch 11e fixes F1, F2, G1, S1 and compose wiring, branch work (Claude Code)
- **Objective:** the required fixes from Claude Web's review of the S4-09 branch (batch 11e fixes, 14 Dec ~17:50 UTC). A1.3 option A was approved by the owner on 14 Dec 2026 13:11 UTC with seven requirements; options B and C are rejected. Still no PR until #246 merges (Track A cap).
- **Implementation completed:**
  - S1: the `riskengine.app` docstring (and RISK_ENGINE_ARCHITECTURE 2.1, this register) now say "approved by the owner, 14 Dec 2026 13:11 UTC" and list the seven requirements.
  - F1 answer authentication: `riskengine.auth.response_signature`; both endpoints sign every answer (refusals and errors included) with the current key, bound to the request's own `X-Risk-Signature` (header `X-Risk-Response-Signature`; contract v1, additive). The client verifies with `hmac.compare_digest` and refuses: `risk_answer_unverified` for an approval, `halt_unknown` for the halt check. Docs: RISK_ENGINE_ARCHITECTURE 2.1 and caller contract, ADR-003 notes, ADR-009.
  - F2: the client's opener is `build_opener(ProxyHandler({}), _NoRedirect)`, built per call.
  - G1: `base.py` imports `risk_http` inside `_http_risk_client` only; the S3-01 guard lets strategies import only `TradeSignalStrategy`, `DEFAULT_FEE_RATE`, `EXIT_STOP_MISSING` and `RISK_CONFIG_ENV` from `engine.strategy.base` (the base's `__all__`, pinned by a test).
  - Compose (dry-run only): `freqtrade` gets `RISK_SERVICE_KEY`, `TRADEPLAT_RISK_URL=http://risk:8100`, `TRADEPLAT_ACCOUNT_ID`, `TRADEPLAT_CONFIG_VERSION`; an empty value now also keeps `RefuseAllRiskClient`. `.env.example` documents the two new settings. New CI stack step: in `docker compose config` (profiles included) the key is in exactly `freqtrade` and `risk`, the three settings only in `freqtrade`; in the running stack the key is set in `risk` and `freqtrade` and absent from `api`; the Freqtrade log never shows it.
  - TD-33 (#261, per-account caller keys) filed in #258, spec only.
- **Tests executed (VERIFIED, local):** see the batch report; client tests `engine/tests/test_risk_http.py` 76 passed (22 new: 8 bad-signature kinds for approvals and for the halt check, error answers, replay from an earlier request, a fixed known answer, the real service's signature verifying in the client, the proxy test with a control that shows an ordinary opener does use the proxy). Mutation: removing `ProxyHandler({})` fails the proxy test; skipping verification fails 21 tests. Guard tests 166 passed (G1: 10 forms through the base refused, the 4 public names pass). `risk/tests/test_response_signature.py` (15): every answer kind of both endpoints is signed and bound. Container tests in the pinned Freqtrade 2026.11 image: **83 passed** (new: an unsigned answer gives no stake and no confirmation; proxy variables ignored; empty settings refuse all). Compose check: passes on this branch and fails on the previous compose (`['risk']`). `ruff`, `ruff format`, `mypy` (291 files): clean.
- **Security findings:** none open. Described by class: answers from the risk service were not authenticated (fixed, F1); the transport honoured proxy variables (fixed, F2); the import guard could be bypassed through the base module (fixed, G1).
- **Known limitations:** two halt checks for the same account in the same second carry the same request signature, so an answer is replayable only within that second (the body is fixed by the contract). During a TD-20 rotation a caller still on the previous key cannot verify answers signed with the current key and refuses every entry until it switches (fail closed; the spec says "current key"). The shared key remains until TD-33. NFR-02 latency and the approved-entry dry run still wait for S4-04 Part B and S4-06 (the service refuses every entry).
- **Outstanding dependencies:** "merge 246" (then merge main in and open the critical draft PR), Claude Web's critical review, the owner's "merge N".
- **Next recommended task:** the RecursionError TD PR after #246 merges.

## 2026-12-14 S4-09 (#67, folds TD-21 #217): Freqtrade risk client, branch work (Claude Code)
- **Objective:** batch 11e A1, to the refined S4-09 ticket. No entry without a fresh, recorded, signed approval; none while halted or with an unreadable halt. The PR opens only when #246 or #219 merges (Track A cap); this branch includes #246 (merged in at `4a0b63d`) to build against its final contract.
- **Implementation completed:** (d, own commit `382f2ef`, A1.3 option A, approved by the owner 14 Dec 2026 13:11 UTC; B and C rejected) `POST /v1/halt-check` on the risk service: signed like approvals, body limit first, 200 `halted` false/true with fixed words and levels, 503 `halt_unknown`, 401/400/413 `halted: true`, records nothing. (a-c, e) `engine/strategy/risk_http.py` (standard library only): a signer identical to `riskengine.auth`; `size()` = one signed `POST /v1/approvals`, the stake from the approved quantity only; `approve()` uses the cached approval once, within `APPROVAL_TTL_SECONDS` (10 s, may only be lowered), for at most its quantity, then the halt-check as the last step; every failure a refusal with a fixed reason. Prices at 8 places, entry rounded up and stop down (rounding can only shrink the size). `base.py` selects it in dry-run when the four settings are present (else `RefuseAllRiskClient`); `order_filled` stores `approval_id` and `client_order_id`. The S3-01 import guard gets one pinned exemption (only `risk_http.py` may import `urllib`; only `base.py` may import `risk_http`; every strategy is refused both). (f) ADR-009, RISK_ENGINE_ARCHITECTURE 2.1, EXCHANGE_INTEGRATION, the TD-21 evidence table.
- **Tests executed (VERIFIED, local):** `risk/tests` + `engine/tests` on a fresh TimescaleDB with coverage: 821 passed, 3 failed. The 3: `test_strategy_imports[risk_http.py]` (the guard; fixed by the pinned exemption: 224 passed afterwards in the client, import, guard and halt-check tests) and the two `test_the_deepest_body_within_the_limit...` cases of #246, which also fail on #246's own head `4a0b63d` on this Windows machine (a `RecursionError` in the JSON decoder; Windows CPython's lower C recursion limit) and pass in #246's Linux CI: environment-limited, not changed. Coverage: `risk_http.py` 100%, `guards.py` 100%, `risk_client.py` 100%, `riskengine/app.py` 99%, `auth.py` 100%, `halt.py` 100%. Container tests in the pinned Freqtrade 2026.11 image (all compose mounts): **81 passed**, `base.py` 99% (gate 95%). `ruff`, `ruff format`, `mypy` (290 files): clean.
- **Security findings:** none. The guard exemption is a deliberate change to a security control and is listed for review.
- **Known limitations:** NFR-02 latency p99 on the local stack and the dry-run integration are **NOT VERIFIED**: compose does not yet pass the four settings or `RISK_SERVICE_KEY` to the Freqtrade container (distributing that key is an owner decision), so the compose bot still refuses every entry. The real service refuses every entry until S4-06 and S4-04 Part B. #219's import-boundary test is not on `main` yet; it is re-run when this branch takes `main` after #219 merges. The TD-21 testnet case is not run.
- **Outstanding dependencies:** the owner's A1.3 option (A, B or C); #246 or #219 merging (cap) before the PR opens; then "merge N".
- **Next recommended task:** B1.

## 2026-12-14 S4-16 Part A (#234), batch 11e C1: orders and fills read API (Claude Code)
- **Objective:** an account's orders and fills, read only, newest first, labelled, with nothing identifying and nothing from another account. Started once #219 merged (`1303026`).
- **Implementation completed:** migration `0018_orders_read_api` (`GRANT SELECT ON orders, fills TO api_app`; downgrade revokes); `tradeapi.orders` (store with literal keyset queries naming every column; routes `GET /api/v1/accounts/{account_id}/orders` and `/fills`, `account_viewer`, session account only, 404 otherwise, 422 `invalid_cursor`, 503 `unavailable`); `api/openapi.json` and `web/src/api/schema.ts` regenerated; the route pins in `test_startup_check`; `api/src/tradeapi/orders` added to CI's no-float check. Ticket refined (Part A section), SYSTEM_ARCHITECTURE route table, BACKLOG row.
- **Files changed:** `db/migrations/versions/0018_orders_read_api.py`, `db/tests/test_migrations.py` (0017 frozen; 0018 downgrade test), `db/tests/test_orders.py`, `api/src/tradeapi/orders/*`, `api/src/tradeapi/app.py`, `api/tests/orders/*`, `api/tests/rbac/test_startup_check.py`, `api/openapi.json`, `web/src/api/schema.ts`, `.github/workflows/ci.yml`, the docs above, this file.
- **Tests executed (VERIFIED, local, throwaway TimescaleDB and Redis as in CI):** `api/tests/orders api/tests/rbac db/tests/test_orders.py`: 772 passed. `db/tests/test_migrations.py db/tests/test_isolation.py`: 232 passed. `test_openapi_contract`: passed; `tsc --noEmit`: clean; `ruff`, `ruff format`, `mypy` (316 files): clean; no-float check: clean.
- **Security findings:** none. A deliberate grant change (critical): `db/tests/test_orders.py` asserted that `api_app` reads none of the order tables; it now names the readers per table (`api_app` reads `orders` and `fills`, never `order_transitions`, never writes), and a new test proves the API role sees only the session account's rows.
- **Known limitations:** no dry-run (simulated) orders are recorded in these tables yet, so every item is `testnet`. Part B (the screen) is not done. Exchange order ids are withheld until a review decides they are safe to show.
- **Outstanding dependencies:** Claude Web's review and the owner's "merge N" (critical: grant migration).
- **Next recommended task:** S4-16 Part B, stacked on this PR.

## 2026-12-14 TD-34 (#262): a parser recursion error is a malformed body (Claude Code)
- **Objective:** batch 11e fixes, after #246 merged. A JSON body nested deeply enough to exhaust the decoder (possible within 16 KiB on Windows CPython) reached the catch-all and answered 503 `internal_error`. It already failed closed; now it gets the documented `malformed_body` refusal.
- **Implementation completed:** `riskengine.app._approve`: `except (ValueError, RecursionError)` around `json.loads`; the module docstring no longer says the case cannot happen. The halt-check endpoint is not on `main`; the same change goes onto the S4-09 branch with its own test. New ticket `TD-34-risk-json-recursion-error.md`, issue #262, BACKLOG row.
- **Files changed:** `risk/src/riskengine/app.py`, `risk/tests/test_contract_notations.py`, `docs/roadmap/issues/phase-04/TD-34-risk-json-recursion-error.md`, `docs/roadmap/BACKLOG.md`, this file.
- **Tests executed (VERIFIED, local Windows):** `risk/tests/test_contract_notations.py`: 87 passed, including #246's two deepest-body tests that failed on Windows before. New `test_a_recursion_error_in_the_parser_is_a_malformed_body_not_an_error` forces the error on every platform. With the old `except ValueError`, 3 failed (the new test and both deepest-body cases).
- **Security findings:** none open (robustness of input parsing; it failed closed before).
- **Known limitations:** none.
- **Outstanding dependencies:** the owner's "merge N" (critical: risk service).
- **Next recommended task:** S4-09's PR.

## 2026-12-14 S3-11 C2 (#57): backtest pages show a provisional G1 verdict (Claude Code)
- **Objective:** batch 11e C2, stacked on B1 (#259): when the API marks a verdict provisional (#223), the pages say so.
- **Implementation completed:** `web/src/features/backtests/view.ts`: a provisional verdict reads e.g. "fail (provisional)", with the API's fixed reason; a verdict without the flag is read as provisional (fail safe); "not evaluated" is never provisional. `Backtests.tsx`: the detail page shows "Provisional: <reason>" under the verdict.
- **Files changed:** `web/src/features/backtests/{view.ts,Backtests.tsx,Backtests.test.tsx}`, this file.
- **Tests executed (VERIFIED, local):** `pnpm exec vitest run src/features/backtests`: 22 passed (4 new: provisional badge and reason, approved shows the plain verdict, not evaluated never provisional, a missing flag reads as provisional; existing fixtures gain the new field). `pnpm test`: 15 files, 202 passed. `pnpm typecheck`, `pnpm lint`: clean.
- **Security findings:** none.
- **Known limitations:** no new screenshots (a text change inside the existing badge and one line on the detail page). Stacked on #259; its diff includes B1 until #259 merges.
- **Outstanding dependencies:** #259 first; the owner's "merge N" (non-critical, UI only).
- **Next recommended task:** A2, C1 and A3 once #219 merges.

## 2026-12-14 S3-11 B1 (#57, #223): G1 verdict marked provisional while the sideways rule is open (Claude Code)
- **Objective:** batch 11e B1, finding R1 of Claude Web's review of #252: `g1.py` said no real verdict is recorded before the owner decides the sideways rule, but the runner records one on every new run. No criterion changes.
- **Implementation completed:** `backtest/g1.py`: `SIDEWAYS_RULE_STATUS = "proposed"` and a corrected docstring (verdicts are recorded and marked provisional until #223). `backtest/run.py`: every run writes `g1rule_sideways` with that status (the key never starts with `g1_`, so it is never read as a criterion). `backtest/store/catalog.py`: metrics stay Decimal strings, with one narrow exception: a `g1rule_*` key may hold only `"proposed"` or `"approved"`. API `VerdictOut`: `provisional` (true for an evaluated run unless its marker is `"approved"`; absent counts as provisional) and the fixed `provisional_reason` "The sideways-period rule awaits the owner's decision (#223)"; the marker is never shown as a metric; `not_evaluated` runs get `provisional: false`. `api/openapi.json` and `web/src/api/schema.ts` regenerated.
- **Files changed:** `backtest/src/backtest/{g1,run}.py`, `backtest/src/backtest/store/catalog.py`, `api/src/tradeapi/backtests/routes.py`, `api/openapi.json`, `web/src/api/schema.ts`, `backtest/tests/{test_runner,test_runner_db}.py`, `api/tests/backtests/test_backtests.py`, `web/src/features/backtests/Backtests.test.tsx` (the fixtures name the new required `provisional` field; CI's first run on this PR failed type-checking without it, fixed in `4be9250`), this file.
- **Tests executed (VERIFIED, local, fresh TimescaleDB and Redis):** `api/tests/backtests`, the OpenAPI contract, `backtest/tests/test_runner_db.py`, `test_store_catalog.py`: 31 passed. `backtest/tests` (no database): 442 passed, 2 skipped. New: the runner records the marker; the catalog accepts only a rule status besides Decimal strings; the API shows `provisional: true` with the marker and without it, `false` for `"approved"`, unchanged `not_evaluated`; the forbidden-field hook still checks every response. `ruff`, `ruff format`, `mypy` (293 files): clean.
- **Security findings:** none.
- **Known limitations:** the catalog exception is a design choice: the batch text names the string `"proposed"`, and the catalog accepted only Decimal strings, so a narrow allow-list keeps every other metric Decimal-only. Runs recorded before this change have no marker and are shown as provisional.
- **Outstanding dependencies:** the owner's "merge N" (non-critical); B2 waits for the #223 rule.
- **Next recommended task:** C2 (the marker on the pages, stacked on this PR).

## 2026-12-14 Docs: backlog sync before batch 11e (#257) (Claude Code)
- **Objective:** batch 11e step 0. Bring BACKLOG.md and the ticket files up to date after the 14 Dec merges, record the refined S4-09 ticket, and give #254 and #255 their proposed-scope files.
- **Implementation completed:**
  - BACKLOG.md: DONE with commits for TD-28 isolation (#240 `badee17`, cause still NOT VERIFIED), TD-29 (#239 `3d9b4ef`), S4-04 Part A (#237 `1eddd46`), S4-14 Part A (#244 `7633d66`), S5-09 Part A (#238 `4886837`), S6-10 Part A (#241 `26a6b55`), S6-09 Part A (#251 `bbdfeac`), S7-01 Part A (#250 `b76ecce`), S7-04 Part A (#249 `86bb42f`), S3-11 Part A (#252 `2cacb50`) and Part B (#253 `07ad29a`, Playwright case after #181), S2-12 Part A (#256 `9f4c60e`). The docs PRs #243 (A60, `8f53397`), #236 (`adffa24`) and #248 (`e69c452`) are in the "Last updated" line. #242, #246 and #219 are still open. "Now" is batch 11e with its "Start when" column; stale BLOCKED entries fixed (S4-09 builds now; S3-11 Part B done except Playwright); PD-2 removed from Owner actions (A60).
  - `S4-09-freqtrade-risk-client.md`: refined to the full standard from batch 11e A1.0 (16-field headings kept; the rest under "Ticket control"), including the A1.3 options. TD-21 marked "folded into S4-09". Issue #67's title and body synced with the file.
  - `S3-11-backtest-ui-gate-report.md`: Part A and Part B as merged (limits 1 to 5), and B1. `S2-12-auth-threat-model-review.md`: Part A as merged, Part B (screens after #181, headers and CSP, the O7 package).
  - New `TD-31-credential-lifecycle.md` (#254) and `TD-32-session-lifetime-and-list.md` (#255) with "Proposed scope, OWNER DECISION REQUIRED"; BACKLOG rows added. #254 and #255 retitled `[TD-31] ...` and `[TD-32] ...` so the publisher counts them as published and never creates a duplicate.
- **Files changed:** `docs/roadmap/BACKLOG.md`, `docs/roadmap/issues/phase-04/S4-09-freqtrade-risk-client.md`, `docs/roadmap/issues/phase-04/TD-21-s4-09-halt-recheck-before-send.md`, `docs/roadmap/issues/phase-03/S3-11-backtest-ui-gate-report.md`, `docs/roadmap/issues/phase-02/S2-12-auth-threat-model-review.md`, `docs/roadmap/issues/phase-02/TD-31-credential-lifecycle.md`, `docs/roadmap/issues/phase-02/TD-32-session-lifetime-and-list.md`, `docs/roadmap/issues/phase-04/TD-33-per-account-risk-service-keys.md`, this file.
- **Tests executed (VERIFIED):** `python .github/scripts/governance_check.py`: 0 problems. Publisher dry runs for Phases 2, 3 and 4: "0 to create" each (TD-31 and TD-32 skip as #254 and #255; S4-09's changed title reported only).
- **Issue-to-PR map (open work, batch 11e):** #184 item 1 -> PR #242 (merged 14 Dec, `b5aab39`; BACKLOG updated); #245 -> PR #246 (critical, open); #68 -> PR #219 (critical, open); #57 and #223 B1 -> PR #259; C2 -> PR #260 (stacked on #259); #67 and #217 -> `feat/67-freqtrade-risk-client` (branch only; PR when #246 or #219 merges); #257 -> this PR.
- **Batch 11e fixes (14 Dec, Claude Web review):** A1.3 wording changed from "awaits the owner's confirmation" to "Approved by the owner, 14 Dec 2026 13:11 UTC" (BACKLOG Now row and S4-09 row; S4-09 ticket A1.3 heading and Owner approvals row), with the owner's seven requirements and options B and C marked rejected. New `TD-33-per-account-risk-service-keys.md` (critical, spec only; tenant isolation between service callers, described by class) and its BACKLOG row; published as #261 with the Phase 4 publisher (dry run first: 1 to create).
- **Security findings:** none.
- **Known limitations:** none.
- **Outstanding dependencies:** the owner's "merge N" (docs, not a governance document).
- **Next recommended task:** B1 (G1 provisional marker), then C2 stacked on it.

## 2026-12-14 S4-10 (#68, PR #219), batch 11d C0.3: the A0 boundary (Claude Code)
- **Objective:** the A0 boundary that ADR-014 (Approved, A60) needs before #219 merges: no service can reach the placing calls, and `cancel` never deletes a protective stop.
- **Implementation completed:** (a) `engine/tests/test_order_boundary.py`: an AST import-graph scan of every first-party module (`engine`, `riskengine`, `tradeapi`, `tradecore`, `backtest`; nothing executed). It fails if any module under `risk/`, `api/`, `engine/strategy`, `engine/marketfeed`, `engine/recorder` (also `engine/user_data`, `engine/guard`), or any service entry point (every `__main__` module, and `tradeapi.app` / `riskengine.app` from the Dockerfiles), can reach a module that calls `.place(` or `.amend_quantity(` or names the exchange order endpoint itself. The placing modules outside tests are pinned to `engine.execution.lifecycle` (S4-10's place-at-most-once), and no non-test module imports it; a self-test proves the scan catches a placer. The M19 probe (`spikes/m19/stop_orders.py`) is a standalone script outside every package. (b) `TestnetClient.cancel` looks the order up first and sends no DELETE unless the lookup answers with a plain entry order (`LIMIT`, `LIMIT_MAKER`, `MARKET`, not in an order list): `STOP_LOSS`, `STOP_LOSS_LIMIT`, any order-list (OCO) leg, an unknown or missing type or list id, an absent order or an unanswered lookup are refused (`ProtectiveStopError`, `ExchangeError`, `OutcomeUnknownError`) with no DELETE. `ExchangeOrder` now carries `order_type` and `order_list_id`. (c) No Freqtrade change. Main merged in (register: both sides kept).
- **Files changed:** `engine/execution/client.py`, `engine/tests/test_execution.py` (fake exchange answers now carry `type` and `orderListId` as Binance does; the two scripted cancel cases start with the lookup answer), `engine/tests/test_order_boundary.py` (new), this file.
- **Tests executed (VERIFIED, local, fresh TimescaleDB 2.32.2-pg16 container):** `uv run pytest db/tests engine/tests`: **1211 passed, 4 skipped** in 935 s (the 4 skips are the `testnet_orders` cases, skipped without `TESTNET_ORDERS=1` and a key; none was run). Boundary: 96 passed (94 roots plus the pin and the detector self-test). A0 cancel: 11 passed. R1 to R6 re-run and passing: `test_r1_reconcile_never_places_a_recorded_order_that_never_reached_the_exchange`, the R2, R3, R4 cases in `engine/tests/test_execution.py` and `db/tests/test_order_lifecycle.py`, the four R5 lock tests, `test_r6_the_pattern_check_is_an_explicit_refusal_not_an_assert`. `ruff`, `ruff format`, `mypy` (294 files), Bandit over `engine/execution`: clean. No testnet call of any kind.
- **Security findings:** none.
- **Known limitations:** `engine.execution.lifecycle` still holds S4-10's placing path (used only by tests and, once authorised, the S4-10 testnet runs); the boundary test pins it and proves no service reaches it. Whether it should stay after A2 is for Claude Web's A0 re-review. R7 (bounded reconcile wait) is A2's, not here.
- **Outstanding dependencies:** Claude Web's re-review of A0, then the owner's "merge 219" (critical).
- **Next recommended task:** B0 (S3-11 Part A).

## 2026-12-11 S4-10 (#68, PR #219): review changes R5 and R6 (Claude Code)
- **Objective:** Claude Web's required changes R5 and R6 to #219 (batch 10, step R-219).
- **Implementation completed:**
  - **R5:** `submit` and `reconcile` hold one session-level advisory lock per account (`lifecycle.account_lock`, keys `(5410, 32 bits of SHA-256 of the account id)`): `submit` from before the insert until after its last commit, `reconcile` for its whole pass. A reconcile during an in-flight send waits, then applies what the send placed; it never expires a `new` row still being sent. If the session's transaction has failed, the connection is invalidated, which releases the lock. R1 is kept: reconcile still never places.
  - **R6:** `order_ids.py` checks the Binance pattern with `if not BINANCE_PATTERN.fullmatch(value): raise ValueError(...)` instead of an `assert`.
  - Docs: EXCHANGE_INTEGRATION. No migration change (0017 still revises 0016).
- **Tests executed (local, VERIFIED):** `ruff`, `ruff format`, `mypy` (284 files), the no-float check and Bandit on `engine/execution` are clean. New tests: a reconcile started while a send is held open waits on the account's advisory lock (seen in `pg_locks`), the row stays `new`, then the send's result is applied (`submitted`), reconcile counts it as applied and nothing is re-sent; the lock is free after an unknown outcome; a failed transaction invalidates the session and frees the lock; the lock keys; R6's explicit refusal. Full `db/tests` on a fresh TimescaleDB: **691 passed**. `engine/execution` coverage from the unit and database tests: 98% (gate 95%), `lifecycle.py` 100%.
- **Security findings:** none.
- **Known limitations:** **A0 (ADR-014 import boundary) is not done:** the owner's written PD-2 approval of ADR-014 has not been given, so per batch 10 nothing else was done for it. Two submits for one account now run one after the other, and a reconcile waits for at most one send's worst case. The exchange-side in-flight gap (INFERRED) is unchanged. The testnet runs are still not authorised; #68 stays open.
- **Outstanding dependencies:** Claude Web's re-review, then the owner's "merge 219" (critical).
- **Next recommended task:** R-228, the tile label CSS fix.

## 2026-12-10 S4-10 (#68, PR #219): review changes R1 to R4 (Claude Code)
- **Objective:** Claude Web's required changes to #219 (batch 9, step A1); everything else unchanged.
- **Implementation completed:**
  - **R1:** `reconcile()` never places an order. A row still `new` and confirmed absent moves to `expired` ("not placed before restart; not re-sent"), counted as `expired_unplaced`; the caller decides again through the risk service.
  - **R2:** after a send with no definitive answer, a later definitive refusal (other than -2013 on the lookup) raises `OutcomeUnknownError`, so `submit()` leaves the row `new`.
  - **R3:** no redirects. `hosts.no_redirect_opener()` is used by `engine/execution/client.py` and `engine/keycheck`, and a 3xx is a definitive refusal.
  - **R4:** `CircuitOpenError` maps to `OutcomeUnknownError` in place, lookup, amend and fills; reconcile rolls back and goes on. `cancel()` bypasses the breaker's cool-down.
  - Migration 0017 is unchanged (R1 uses the existing `new -> expired` move). Docs: EXCHANGE_INTEGRATION.
- **Tests executed (local, VERIFIED, throwaway TimescaleDB):** `ruff`, `ruff format`, `mypy` (281 files) and the no-float check are clean. `engine/tests`: 403 passed, 4 skipped (`testnet_orders`). New tests:
  - R1: reconcile expires an unsent order and sends nothing, twice.
  - R2: unit tests for a lookup refusal and a POST refusal after an unanswered send, and a refusal with no earlier send staying a refusal; plus a database test, where the row stays `new` and the next reconcile finds and applies the order.
  - R3: a 302 answer is refused; local servers show a 302 to another host is not followed and that host never receives `X-MBX-APIKEY`; keycheck's default opener refuses redirects.
  - R4: an open breaker is an unknown outcome for place, lookup, fills and amend; a cancel goes through during the cool-down; reconcile with an open breaker rolls back twice and finishes.
  - Two rejected-path tests (lifecycle 100%).
  - Coverage of `engine/execution` from the unit and database tests together: 98% (gate 95%).
  - Full `db/tests` on a fresh TimescaleDB: 687 passed.
- **Security findings:** none. R3 closes a header leak to a redirect target.
- **Known limitations:** **the in-flight gap (INFERRED):** a lookup right after a timed-out send can answer -2013 while the order is still in flight; backoff and Binance's duplicate check for open ids mitigate it. The testnet runs are still not authorised; #68 stays open.
- **Outstanding dependencies:** Claude Web's re-review, then the owner's "merge 219" (critical).
- **Next recommended task:** A2, TD-18 to TD-20.

## 2026-12-10 S4-10 (#68): order lifecycle, deterministic ids, retries, partial fills (Claude Code)
- **Objective:** model every order our code places, with deterministic client order ids, lookup before any resend, partial fills, rate-limit backoff and a complete state history; Binance Spot Testnet only (FR-19, NEW-6, NFR-05, A46).
- **Implementation completed:**
  - `engine/execution/`: `hosts.py` (allowlist `testnet.binance.vision` only, checked on every request and in config validation), `order_ids.py`, `states.py`, `ratelimit.py` (`Retry-After`, used-weight pause, backoff with full jitter, a circuit breaker that emits one L1 `exchange_errors` event), `client.py` (signed `urllib` client; place, look up, cancel, amend by `keepPriority`, fills; key via keycheck first), `store.py` and `lifecycle.py` (record and commit before the send; reconcile at start).
  - **Migration 0017** (revises 0016; one head): `orders`, `order_transitions` (append-only) and `fills`, with forced RLS. Writes only through `order_create`, `order_transition` and `fill_record`, for `trading_app` and the session account; the state machine is in the database too. 0016 is now frozen by hash.
  - CI's no-float check covers `engine/execution`; the pytest marker `testnet_orders` is registered.
- **Design decisions for review:** (1) The standard library, not CCXT and not httpx: no new dependency (`engine/keycheck` uses `urllib`; the ticket's "httpx-based" was inaccurate). (2) A lookup comes before **every** send, the first included. Binance accepts a re-used client id once the earlier order is filled, so only a lookup makes a duplicate request safe. (3) An unknown outcome is never retried blindly. When the attempts run out, `OutcomeUnknownError` leaves the order `new`, and `reconcile` places it only if the exchange confirms it absent. (4) An order that was once submitted and is now absent is reported, never re-sent. (5) A late fill of a cancelled order is recorded, but the state stays cancelled. (6) Every delay is whole milliseconds, so `engine/execution` joins the no-float check.
- **Tests executed (local, VERIFIED, throwaway TimescaleDB):** `ruff`, `ruff format`, `mypy` (281 files) and the no-float check are clean. `engine/tests -m "not testnet_orders"`: all passed; the unit tests give `client.py` 97%, `hosts`, `order_ids` and `states` 100%, `ratelimit` 99%. `db/tests/test_orders.py` and `test_order_lifecycle.py`: 33 passed, covering duplicate requests (one exchange order, one row), a restart mid-order (reconciles to one), partial fills counted once, illegal moves refused, another account refused, and the production venue refused. `test_isolation.py`, with the three tables in the cross-account probes, passed. Full `db/tests` on a fresh container: 683 passed (migration round trip, the 0017 downgrade shape and the frozen 0016 hash included).
- **Testnet evidence: NOT RUN (not authorised).** The four `testnet_orders` tests (duplicate request, restart mid-order, amend and cancel, a fill read back in full) are written and skipped. They need the owner's written approval of these runs (from the M19 package) and the testnet key on the owner's machine. CI never runs them.
- **Security findings:** none. Keys only from the environment, keycheck first, never logged. Errors never carry the signed URL (tested). The production host is refused in code, in config validation and in the database (`venue` check).
- **Known limitations:** the acceptance criterion "duplicate-request and restart tests show exactly one exchange order **on testnet**" is met against the mocked exchange only, until the owner authorises the runs. Freqtrade's own orders are not yet observed into `orders` (S4-12 reconciler). The breaker's L1 event goes to a callback; wiring it to `risk_events` comes with its caller (S4-08).
- **Outstanding dependencies:** the owner's "merge N" (critical: order paths, exchange integration, a migration with RLS and grants, a CI workflow change). Then the owner's authorisation of the testnet runs.
- **Next recommended task:** the owner's decision on the S4-10 testnet runs; S4-07b (#65) is blocked until S4-10 merges.

## 2026-12-11 TD-30 (#245): the approval contract accepts only its documented notations (Claude Code)
- **Objective:** close the input-validation gap that S4-14 Part A (#244) found in the approval contract. The owner started it on 11 Dec 2026 as the first Track A task. Critical: risk-engine logic.
- **Implementation completed:** `riskengine.contracts`: money strings are plain ASCII decimals with no superfluous leading zero (`[0-9]`, never `\d`); `signal_ts` must be an ISO-8601 string with an explicit offset, so a Unix time as a number or a string is refused; `request_id` and `account_id` must be canonical lower-case hyphenated UUIDs, not nil (`canonical_uuid`, which the service also uses to name a row). `riskengine.app`: a duplicate JSON key at any depth is `malformed_body`. The pipeline, the limits, the halt, the floor and the daily-loss logic are unchanged. Docs: the contract docstring, RISK_ENGINE_ARCHITECTURE section 5, the TD-30 ticket file and the BACKLOG row.
- **Tests executed (local, VERIFIED, throwaway TimescaleDB as in CI):** `pytest risk/tests --cov=risk/src --cov-branch --cov-fail-under=80`: **276 passed**, coverage **99.34%** (after merging main with #237: **405 passed**, 99.46%) (`contracts.py` 100%). New: `test_contract_notations.py` (86, no database: positive, negative, boundary, a Hypothesis property, and service cases where a spy proves that no refused notation reaches the decision) and `test_contract_notations_db.py` (7: recorded 200 `invalid_request`, no row for a non-canonical id, nothing recorded for a duplicate key, documented forms still reach the pipeline). Against `main`'s code the new tests give **36 failed, 57 passed**. With the fix they all pass. #244's 73 adversarial tests also pass on top of this change. `ruff`, `ruff format` and `mypy` (276 files) are clean.
- **Mutation evidence (VERIFIED):** `\d` for `[0-9]`: 3 failed; leading zeros allowed: 5; timestamp check off: 11; UUID check off: 7; nil UUID allowed: 1; duplicate keys allowed: 3.
- **Security findings:** the gap is closed. It always failed closed: before this change such a request could not be recorded, and no approval was ever possible.
- **Known limitations:** a signal time far in the past or future is still in contract: freshness is a pipeline rule (S4-04), not a notation. A recursion guard was considered and left out, because within the 16 KiB bound (TD-18) no JSON document is deep enough to exhaust the parser (tested at the limit).
- **Outstanding dependencies:** critical engineering review (Claude Web), then the owner's "merge N".
- **Next recommended task:** S4-09 (#67) after #237 merges; S2-12 Part A and S3-11 Part A in their tracks.

## 2026-12-14 TD-15 item 1 (#184), batch 11d C0.2: forged and replayed step-up assertions (Claude Code)
- **Objective:** prove that a forged or replayed WebAuthn assertion on the key submission changes nothing: no key, no exchange call, no counted submission, no sign-count move, and a `auth.stepup.failed` audit row.
- **Implementation completed:** tests only, in `api/tests/keys/test_exchange_keys.py` (no production code changed). Forged: signed by an unregistered key, signature tampered, `authenticatorData` tampered after signing (higher counter), `clientDataJSON` tampered after signing. Replayed: the consumed challenge with its succeeded assertion; an assertion bound to another payload (another key hint), to another account of the same owner, and to another session. Each checks (a) 403 `step_up_failed` and no key stored; (b) exactly one new `auth.stepup.failed` row with its reason and no `auth.stepup.ok` row; (c) the injected key checker, a spy, is not called; (d) the submission counter is unchanged and the owner then gets every remaining submission and then 429 (5, or 4 after the replay case's own genuine one); (e) the stored sign count is unchanged. Main merged in (register: both sides kept).
- **Files changed:** `api/tests/keys/test_exchange_keys.py`, this file.
- **Tests executed (VERIFIED, local, fresh TimescaleDB 2.32.2-pg16 and Redis 8.12 containers):** `uv run pytest api/tests/keys api/tests/owner/test_stepup.py`: **75 passed** in 196 s. New tests, each PASSED: `test_a_forged_assertion_is_refused_and_changes_nothing[signed_by_another_key]`, `[signature_tampered]`, `[authenticator_data_tampered]`, `[client_data_tampered]`, `test_a_replayed_assertion_with_its_consumed_challenge_is_refused`, `test_an_assertion_bound_to_another_payload_is_refused`, `test_an_assertion_bound_to_another_account_is_refused`, `test_an_assertion_bound_to_another_session_is_refused` (8 passed). `ruff check`, `ruff format`, `mypy`: clean. CI on the new head: see #242.
- **Security findings:** none. Every forged case is refused with reason `assertion`, every replayed or rebound case with reason `challenge`.
- **Known limitations:** unchanged (TD-15 items 2 to 4 wait for #181 and the first testnet key).
- **Outstanding dependencies:** Claude Web's review and the owner's "merge 242" (critical: auth).
- **Next recommended task:** C0.3 (#219 A0 boundary).

## 2026-12-11 TD-15 item 1 (#184): count key submissions after the step-up (Claude Code)
- **Objective:** batch 10 Track C3. A session without the hardware key must not be able to use up the owner's five key submissions per hour.
- **Implementation completed:** `PUT /api/v1/accounts/{id}/exchange-key` now runs `verify_step_up` first and counts the attempt after it succeeds and before the exchange call; a failed step-up is not counted (the step-up rules throttle it). Limit, audit-once rule and 429 unchanged.
- **Tests executed (local, VERIFIED):** `ruff`, `ruff format`, `mypy`: clean. `api/tests/keys` with a throwaway TimescaleDB and Redis: 33 passed. New: seven attempts without a step-up are refused (403) and not counted, after which the owner still has five submissions (the sixth is 429): **fails on the old order, passes on the new**; a key the exchange refuses still counts after the step-up (both orders).
- **Security findings:** none; the change closes the limit-exhaustion path from TD-15.
- **Known limitations:** items 2 to 4 of TD-15 stay open (#181 and the owner's first testnet key).
- **Outstanding dependencies:** the owner's "merge N" (critical: auth).
- **Next recommended task:** none left in batch 10 without the owner; the final report follows.

## 2026-12-14 S3-11 Part B (#57): backtest pages (Claude Code)
- **Objective:** batch 11d C1, stacked on S3-11 Part A (#252). A runs list and a run detail page that read only Part A's endpoints, with every value labelled and nothing invented.
- **Implementation completed:** `web/src/app/backtests/page.tsx` and `web/src/app/backtests/[id]/page.tsx`; `web/src/features/backtests/` (`view.ts`, pure: labels SIMULATED/UNAVAILABLE, verdict pass/fail/inconclusive/not evaluated, win rate held back when it would stand alone, gates for sign-in, forbidden, not found and unavailable; `Backtests.tsx`, presentational; `BacktestsClient.tsx`, reads the session first, so only the admin context calls the API, and a 401 goes to the login page). Report bodies and charts are an explicit UNAVAILABLE state with the API's reason; no chart is drawn and no sample curve exists. `web/src/api/client.ts`: `backtests()` and `backtest(id)` (path parameters encoded). CSS classes in `globals.css` (no inline style; CSP unchanged, no new style hash). No new package.
- **Files changed:** `web/src/api/client.ts`, `web/src/app/globals.css`, `web/src/app/backtests/page.tsx`, `web/src/app/backtests/[id]/page.tsx`, `web/src/features/backtests/{view.ts,Backtests.tsx,BacktestsClient.tsx,Backtests.test.tsx}`, this file.
- **Tests executed (VERIFIED, local):** `pnpm exec vitest run src/features/backtests`: 18 passed (no number on screen when the backend answers nothing, errors or is unreachable; an empty list says so in words; UNAVAILABLE never a placeholder; six labels per list row and never LIVE or TESTNET; report and charts UNAVAILABLE with reasons and no SVG; each verdict badge and "not evaluated"; criteria as met or not met without values; win rate never alone; role gating: only the admin context, the viewer context and a 403 get the forbidden state, a 401 signs in). Full `pnpm test`: 15 files, 198 passed. `pnpm typecheck` and `pnpm lint` (no warnings): clean. `pnpm build`: the routes `/backtests` and `/backtests/[id]` are built. Screenshots at 390 px (in a 390 px iframe: headless Edge will not lay out narrower than about 500 px) and 1440 px, from simulated fixtures with a visible SAMPLE FIXTURE banner, on the unmerged branch `screenshots/57-backtest-pages`.
- **Security findings:** none.
- **Known limitations:** the Playwright end-to-end case waits for #181 (S2-11); it is not stubbed or faked. The Phase 3 gate report needs real G1/G2 runs and is not in this Part. No link to `/backtests` is added to the shell yet (the admin view has no navigation); the page is reached by its address.
- **Outstanding dependencies:** #252 (Part A) first; then the owner's screenshot review and "merge N" (non-critical, UI only).
- **Next recommended task:** D1 (S2-12 Part A threat model).

## 2026-12-14 S3-11 Part A (#57): backtest report read API, PostgreSQL metadata only (Claude Code)
- **Objective:** batch 11d B0 (owner-approved 11 Dec 2026). A read API over the research catalog for the backtest pages (Part B), with no report bodies, and the G1 verdict recorded by every new run.
- **Implementation completed:** `api/src/tradeapi/backtests/` (`store.py`: named columns only, never `object_key` or `backend`; `routes.py`: `GET /api/v1/backtests` paged and filtered by strategy, `GET /api/v1/backtests/{run_id}`, `platform_admin` declaration, every value labelled `simulated` or `unavailable`, `report_body` and `charts` always `unavailable` with a reason, `verdict.status` `pass`/`fail`/`inconclusive`/`not_evaluated`). `backtest/src/backtest/run.py`: G1 (criteria unchanged) runs on every new run; the `research_runs` verdict is G1's and the metrics carry `g1_<criterion>` flags (`"1"`/`"0"`, no values); the report body keeps the runner's 2x-cost verdict and adds the G1 verdict and reasons; the summary line adds `g1=`. `report.py`: the Markdown shows the G1 verdict and reasons. `api/openapi.json` and `web/src/api/schema.ts` regenerated. Docs: SYSTEM_ARCHITECTURE API table and the five hard limits; S3-11 spec Part A and Part B sections.
- **Files changed:** `api/src/tradeapi/backtests/{__init__,store,routes}.py`, `api/src/tradeapi/app.py`, `api/tests/backtests/{__init__,conftest,test_backtests}.py`, `api/openapi.json`, `web/src/api/schema.ts`, `backtest/src/backtest/{run,report}.py`, `backtest/tests/{test_runner,test_runner_db}.py`, `docs/architecture/SYSTEM_ARCHITECTURE.md`, `docs/roadmap/issues/phase-03/S3-11-backtest-ui-gate-report.md`, this file.
- **Tests executed (VERIFIED, local, fresh TimescaleDB and Redis containers):** `api/tests/backtests` and the OpenAPI contract: 11 passed (known answers, failed criterion without its value, not-evaluated history, unavailable never invented, empty list, 404/422, labels, paging bounds and order, owner/admin allowed and trader/viewer/viewer-context owner 403 and anonymous 401, no `backtest`/`boto3` in the locked `tradeapi` closure). Every response of the module passes a forbidden-field hook (no object key, bucket, backend, host, path or parameter; no `live`). One run of `api/tests/rbac`, `backtest/tests/test_runner_db.py` and `backtest/tests/test_store_catalog.py` against the database: 721 passed, 2 failed; the 2 failures were `test_startup_check`'s pinned route list, which did not yet name the two new routes; after pinning them as `platform_admin`, `test_startup_check`: 11 passed. The matrix adds 24 cases for the two routes (2 routes x 6 principals x own/other account), all passed in that run. `backtest/tests` (no database): 334 passed, 2 skipped (the database cases, run above). `ruff`, `ruff format`, `mypy` (283 files), Bandit: clean. CI's first run found 3 blocking Semgrep findings (`avoid-sqlalchemy-text`: SQL built with f-strings in `store.py`); fixed by three fully literal statements, not suppressed. Pinned Semgrep 1.188.0 locally on the changed files: 0 findings. The full `api/tests` with the 90% gate runs in CI.
- **Security findings:** none.
- **Known limitations:** the five hard limits (report bodies and charts unavailable; pre-G1 runs `not_evaluated`, no back-fill; metrics only as written; serving bodies needs a read-only worker and the owner's S3 approval, A42). G1's sideways rule is still a proposal (#223, OWNER DECISION REQUIRED): a real run recorded before that decision carries a G1 verdict that depends on it; none was made here. `research_runs` is append-only, so the tests filter on their own strategy names (an "empty store" is an empty filtered list).
- **Outstanding dependencies:** the owner's "merge N" (non-critical: no migration, grant or dependency).
- **Next recommended task:** C1 (S3-11 Part B pages, stacked on this PR).

## 2026-12-14 S2-12 Part A (#46): API and tenant-isolation threat model and internal review (Claude Code)
- **Objective:** batch 11d D1. Threat model rows and an OWASP ASVS L2 internal review for the merged backend surface (Part B, the screens and the external-review package, comes later).
- **Implementation completed:** `docs/security/THREAT_MODEL.md` section 5: 30 STRIDE rows (A-1 to A-30) over login, TOTP, the WebAuthn step-up, sessions, invitations, exchange keys, the audit chain, crypto-shredding, RLS, RBAC, the throttle and no-lockout rule, the price endpoints and WebSocket relay, the read endpoints, and the risk service's caller authentication and approval contract; each with its control, the test that proves it and the residual risk. Two stale rows (I5, I6) now point to section 5. `docs/reports/SECURITY_REPORTS/phase-02-review.md` (new folder): ASVS 4.0.3 L2 V2, V3, V4 (with the multi-tenant items MT-1 to MT-5) and V7, each pass, fail or N/A with evidence; O7 stated (not named). `docs/security/SECURITY_CONTROLS.md` 5.6: links only.
- **Files changed:** `docs/security/THREAT_MODEL.md`, `docs/reports/SECURITY_REPORTS/phase-02-review.md`, `docs/security/SECURITY_CONTROLS.md`, this file.
- **Tests executed (VERIFIED):** a script checked every `file::test` citation in both documents against `main` at `1eddd46`: 188 citations, 0 missing. Rows whose evidence is not on `main` link the PR or issue that adds it (#242, #246, #249, #217, #232). `governance_check.py`: 0 problems.
- **Security findings:** two, filed as `type:security` and described by class only: #254 (ASVS V2: no password change, no breached-password screening, no notification of authentication changes or OTP reuse) and #255 (ASVS V3: account-view sessions last up to 7 days without an idle timeout; no session listing). Summary: V2 20 pass, 5 fail, 8 N/A; V3 12/2/3; V4 14/0/0; V7 12/0/2. Nothing is fixed in this PR.
- **Known limitations:** an internal review by the same AI that wrote most of the code; it is not the independent review A7 requires, and not a penetration test. O7 (external reviewer) is not named. Physical keys are not exercised (S6-02).
- **Outstanding dependencies:** the owner's "merge N" (docs, not a governance document); decisions on #254 and #255; naming O7.
- **Next recommended task:** A1 (S4-09) on its branch.

## 2026-12-14 S6-10 Part A (#92), batch 11d C0.1: investor wording added to the demo runbook (Claude Code)
- **Objective:** close the one gap in #241: the investor wording that was marked NOT INCLUDED.
- **Implementation completed:** `docs/operations/LOCAL_DEMO_RUNBOOK.md` section 1 now holds the owner's wording verbatim (quoted from batch 11d), and directly under it the rule for leaving out its second sentence until the owner authorises testnet order runs (M19 cases, S4-10 and S4-07b runs). Main merged in (register conflict: both sides kept).
- **Files changed:** `docs/operations/LOCAL_DEMO_RUNBOOK.md`, this file.
- **Tests executed:** `python .github/scripts/governance_check.py` locally; CI on the new head (see the PR). VERIFIED in the PR body.
- **Security findings:** none (docs only).
- **Known limitations:** none new. Until testnet order runs are authorised, the presenter must use the replacement second sentence; the runbook says so next to the wording.
- **Outstanding dependencies:** the owner's "merge 241" (docs, not a governance document).
- **Next recommended task:** C0.2 (#242).

## 2026-12-11 S6-10 Part A (#92): local demo runbook (Claude Code)
- **Objective:** batch 10 Track C2. One document for the owner-led local demo: start-up, environment check, walkthrough, halt drill, shutdown, and what must never be shown or said.
- **Implementation completed:** `docs/operations/LOCAL_DEMO_RUNBOOK.md` (commands copied from LOCAL_STACK_RUNBOOK and RUNBOOK; each step labelled VERIFIED or NOT VERIFIED; a "not available yet" table with tickets; no host, key, account id or IP beyond 127.0.0.1); operations index updated.
- **Verified on this machine (11 Dec 2026):** stack up with five services healthy (after `down` to clear a stale network); local database migrated 0011 to 0016; the API image had to be rebuilt before `/ready` answered 200 (a new runbook step); health `ok`; Freqtrade `pong`; risk healthy; halt rows readable (both halted); dashboard `/` to `/login` 307, `/login` 200; shutdown with `down`. Not run: sign-in (owner's credentials), role provisioning (roles existed), the halt clear (owner's action). No order was placed, amended or cancelled.
- **Security findings:** none. Only `POSTGRES_PASSWORD` was read from the local `.env`, by a wrapper that never prints it; no other key touched.
- **Known limitations:** **the investor wording from the demo plan's section 6 is not included**: that plan is not in the repository or on this machine; the runbook marks the gap and points to 10-investor-description.md meanwhile.
- **Outstanding dependencies:** the owner's "merge N" (non-critical, docs); #236 first (built on it).
- **Next recommended task:** C3, TD-15 item 1.

## 2026-12-11 S4-04 Part A (#62): pre-trade checks without cap values (Claude Code)
- **Objective:** batch 10 Track A1. The real pre-trade checks in their fixed order, with no owner-approved cap values: every entry is still refused.
- **Implementation completed:** `riskengine/checks/` (typed `PreTrade` inputs; steps 2 to 7: gate stub, stop validation, sizing through `tradecore.sizing` with fees, exposure caps, exchange filters, deterministic client id). With no caps the cap check refuses with `exposure_caps_not_configured`; the gate refuses with `permission_gate_not_implemented` until S4-06, its stub only behind a flag nothing in production can set. `not_implemented` replaced. RISK_ENGINE_ARCHITECTURE section 3 lists every refusal string. No migration.
- **Tests executed (local, VERIFIED):** `ruff`, `ruff format`, `mypy` (277 files), no-float over `risk/src`, Bandit over `risk/src`: clean. `risk/tests` on a fresh TimescaleDB: **239 passed**, riskengine coverage **99.45%** (gate 80%), `checks` 100%, `pipeline.py` 100%. New `test_pre_trade.py`: every refusal path; boundaries (stop distance ±1 tick, minimum notional ±1 step, pair and total cap ±1 unit); property tests at 10,000 examples each (approved risk ≤ 0.005 × equity including fees; no approval with unknown equity, a breached floor, a paused day or no caps).
- **Security findings:** none.
- **Known limitations:** the service passes no `PreTrade` yet (no filters cache, stop bounds, exposure source or caps), deliberately; stop-distance bounds also need values before any approval. The client-id scheme exists here and in #219 until they share one function.
- **Outstanding dependencies:** Claude Web's review and the owner's "merge N" (critical: risk engine). Part B: the owner's cap ADR and values.
- **Next recommended task:** B1, S3-11 Part A.

## 2026-12-11 TD-28 (#232): deterministic lockout tests (Claude Code)
- **Objective:** batch 10 Track C1. Make `api/tests/auth/test_no_lockout.py` pass or fail for a reason; tests only.
- **Implementation completed:** every test draws its own victim and attacker addresses (`fresh_address()` in 100.64.0.0/10; one `addr` fixture); the pair-delay test deletes its rows by email **or** address before each step. Bounds unchanged (the 60 s bound, the one-hour cap and every step). The throttle code is unchanged. Docs: TESTING_STRATEGY.
- **Finding (VERIFIED from the code):** the batch's inferred cause does not hold: the throttle reads the database clock (`SELECT now()`), and the test rows are already written with the database's `now()`; the fake clock only drives the Redis request window. A wait of 240 s at five failures means a scope counted more failures than the test wrote, or a last failure ahead of the throttle's clock. **Root cause: NOT VERIFIED.** The flake reproduced in CI a second time on #239 (old test, 00:22 UTC, `assert 240 <= 60`); locally neither the old file (5 of 5, and the pair test alone 10 of 10) nor the new one fails.
- **Tests executed (local, VERIFIED):** `ruff`, `ruff format`, `mypy`: clean. With a throwaway TimescaleDB and Redis: the file passed **50 consecutive runs, 50 of 50** (about 00:00 to 00:38 UTC, the window in which CI failed twice).
- **Security findings:** none.
- **Known limitations:** because the cause is not confirmed, the PR says "Refs #232", not "Closes": the isolation removes the cross-test sources the code allows, but whether it removes the CI flake is INFERRED until CI runs near 00:00 UTC stay green.
- **Outstanding dependencies:** the owner's "merge N" (non-critical, tests only); #236 first (built on it).
- **Next recommended task:** C2, the local demo runbook.

## 2026-12-11 TD-29 (#233): daily-archive candles (Claude Code)
- **Objective:** batch 10 Track B3. The public candle downloader also reads Binance Vision daily archives after the last month, so the store reaches the last complete UTC day.
- **Implementation completed:** `daily_archive_url`; `--daily` in `python -m engine.downloader` reads every day after `--end` up to yesterday (UTC), each checksum-verified like the monthly files (a mismatch stops the run before that file is inserted); an unpublished day is skipped and counted; the stored-row and gap counts cover the extended range. Same three pairs, public data, no key. Stacked on #236.
- **Tests executed (VERIFIED):** `ruff`, `ruff format`, `mypy` (274 files): clean. `engine/tests/test_downloader_cli.py` and `test_binance_vision.py`: 30 passed; `binance_vision.py` 100%, `__main__.py` 98% (the `__main__` guard). No network in the tests.
- **Local load (VERIFIED from the database):** daily archives 1 to 9 Dec 2026 (the last complete UTC day at run time), 5m: 2,592 rows inserted per pair, 0 gaps; a rerun inserted 0. Each of BTC/USDT, ETH/USDT and BNB/USDT now holds 519,536 5m candles, 2022-01-01 00:00 to 2026-12-09 23:55 UTC. No data committed.
- **Security findings:** none (https-only fetch unchanged; checksum before parsing).
- **Known limitations:** the 2023-03-24 gap (16 candles per pair, Binance halt, INFERRED) is unchanged; Binance publishes each daily file a few hours after the day ends, so a run just after midnight UTC skips the newest day and counts it missing.
- **Outstanding dependencies:** the owner's "merge N" (non-critical); #236 first (stacked).
- **Next recommended task:** C1, TD-28.

## 2026-12-11 S5-09 Part A (#82): causal research regime classifier (Claude Code)
- **Objective:** batch 10 Track B2. A research-only regime label per day (trend, range, sideways, unknown) that cannot see the future and shares S3-12's sideways definition.
- **Implementation completed:** `backtest.regime.classify` and `classify_at` (daily closes; window `SIDEWAYS_DAYS`; sideways by `g1.within_sideways_band`; trend when the net move exceeds `SIDEWAYS_BAND`; otherwise range; unknown for a short or broken window). `g1.within_sideways_band` extracted from `sideways_runs` so there is one definition. Stacked on #236 (step 0), as the batch says. Docs: TESTING_STRATEGY.
- **Tests executed (local, VERIFIED):** `ruff`, `ruff format`, `mypy` (275 files), no-float over `backtest/src`: clean. `backtest/tests`: **333 passed**, 2 skipped (database tests, CI); coverage **96.86%** (gate 95%); `regime.py` and `g1.py` 100%. New tests: shared constants and test; boundaries at exactly 20% and at the net-move threshold; unknown windows; the prefix (no look-ahead) property on 300 generated series.
- **Security findings:** none.
- **Known limitations:** the trend/range split (net move above the band) is a stated research definition, not an owner-approved one; the sideways constants remain OWNER DECISION REQUIRED (#223). Part B (storage, API, gate) waits for S4-06.
- **Outstanding dependencies:** the owner's "merge N" (non-critical); #236 first (stacked).
- **Next recommended task:** B3, TD-29.

## 2026-12-11 Docs: backlog sync before batch 10 (#231) (Claude Code)
- **Objective:** batch 10 step 0 (prompt refreshed by Claude Web on 10 Dec 2026). Bring BACKLOG.md up to date with the batch 9 merges, close what is finished, record Claude Web's refinements, publish the new specs, and set the batch 10 Now table.
- **Implementation completed:**
  - DONE with commits: #224 (`92f49d5`), S3-12 (#226 `bb18a53`), TD-18 to TD-20 (#225 `8a66874`; #214 stays open for the owner's wording decision), S3-08 (#227 `61ca09e`), TD-27 (#229 `5a302cc`), S3-06 (#213 `41c58aa`, row corrected). #219 and #228 stay IN REVIEW.
  - Refinements, each with every standard field (EXECUTION_PROTOCOL section 6): S4-04 Part A/B (with no owner-approved cap values every entry is refused with `exposure_caps_not_configured`), S4-12 Part A/B (room for batch 12's Part C), S5-09 Part A, S6-10 Part A. New specs: S4-16 (orders and fills view), TD-28 (deterministic lockout tests), TD-29 (daily-archive candles). None changes a risk limit, a gate or a scope decision.
  - Published: TD-28 #232, TD-29 #233, S4-16 #234. S4-07b created by hand as #235 (the script makes one issue per file; #65 closed with S4-07a).
  - Closes #220. Every other open issue that a merged PR references was checked: none else has every acceptance criterion met on main. #223's criteria are met, but it stays open as the place for the owner's sideways-period decision.
- **Tests executed (VERIFIED):** dry runs for Phases 2 to 6 listed exactly TD-28, TD-29 and S4-16 (S2-16 is not on main: #206 is unmerged). After `--apply`, every dry run printed "0 to create; nothing created". Governance check: 0 problem(s).
- **Known limitations:** S3-11 Part A (batch 10 B1) has no Part A section in its spec; the batch prompt defines it, and the backlog row records it.
- **Outstanding dependencies:** the owner's "merge N" (docs only, not a governance document).
- **Next recommended task:** A1, S4-04 Part A (#225 has merged; Track A has one critical PR open, #219).

## 2026-12-11 PD-2 approved: ADR-014 single order-submission authority recorded as A60 (Claude Web)
- **Objective:** record the owner's "approve PD-2" (11 Dec 2026, 09:45 UTC) so that ADR-014 and P17 stop being Provisional.
- **Implementation completed:** decision register row A60; P17 marked Approved; the owner-decision-queue row resolved; ADR-014 status Approved and its decision no longer marked "proposed"; ADR index updated. Docs only, no code.
- **Files changed:** `docs/decision-register.md`, `docs/adr/ADR-014-single-order-submission-authority.md`, `docs/adr/README.md`, this file.
- **Tests executed:** `python .github/scripts/governance_check.py` locally (0 problems, 613 files); CI on the PR.
- **Security findings:** none.
- **Known limitations:** the A0 boundary (import-boundary test fencing `place` and `amend`; `cancel` refuses protective stops) is not in this PR; it goes into PR #219 (S4-10). A59 is still in unmerged PR #205, so this row is A60.
- **Outstanding dependencies:** the owner's "merge N" (critical: governance document). PR #219 still needs A0, a fresh review and the owner's "merge 219".
- **Next recommended task:** A0 in PR #219 (batch 11 prompt, step C0).

## 2026-12-11 S4-14 Part A (#72): adversarial tests for the merged risk service (Claude Code)
- **Objective:** batch 11 step B2. Show, from an attacker's point of view, that abuse of the merged risk service fails: forged or replayed signatures, oversized and malformed bodies, cross-account request-id reuse, sizing smuggled into the request, halt races, and floor and daily-loss boundaries at full precision. Tests only.
- **Implementation completed:** `risk/tests/test_adversarial_auth.py` (31 tests, no database; the decision step is a spy whose call count must stay 0) and `risk/tests/test_adversarial_db.py` (42 tests against PostgreSQL as `risk_login`, reusing the S4-02..S4-05 fixtures). Spec Part A recorded in `S4-14-adversarial-suite.md`; TESTING_STRATEGY row updated. No production code, workflow or migration changed.
- **Tests executed (local, VERIFIED, throwaway TimescaleDB 2.32.2-pg16 as in CI):** `pytest risk/tests --cov=risk/src --cov-branch --cov-fail-under=80`: **256 passed** (183 before + 73 new), coverage **99.31%** (unchanged). The database module ran 3 more times: 42 passed each time. `ruff check`, `ruff format --check` and `mypy` (276 files) are clean.
- **Mutation evidence (VERIFIED, each control broken in turn, then restored):** signature check off: 11 failed; `compare_digest` replaced by `==`: 1; skew check off: 4; `Content-Length` bound off: 6; request-id reuse check off: 1; extra fields ignored: 8; floor `<` for `<=`: 2; daily loss `>` for `>=`: 1; halt check skipped: 3; refusal carries `approval_id`: 38; last step approves: 8. Every control is caught.
- **Security findings:** one input-validation gap in the approval contract (class only, public repository). It fails closed today: such a request is refused and never approved, and a test pins that. The stricter check is a separate critical fix (risk-engine logic) for the owner's "merge N".
- **Known limitations:** Part A only. Goals 1, 2, 3 (order side), 6, 7, 8 and 9 need S4-09 to S4-13 (Part B). The separate required CI job is Part B (a workflow change, critical). THREAT_MODEL links to these tests come with S2-12 Part A (C3).
- **Outstanding dependencies:** the owner's "merge N" (A47). Non-critical: tests and docs only.
- **Next recommended task:** the contract fix above (critical, its own PR); then C3 S2-12 Part A and B0 S3-11 Part A.

## 2026-12-11 TD-25 follow-up (PR #228): price-tile label on one line (Claude Code)
- **Objective:** the owner's review fix R-228 (batch 10): keep "LIVE MARKET DATA", put the badge on its own line under the symbol, never wrap it.
- **Implementation completed:** `.tile header` stacks the symbol and the badge; `.tile .source` has `white-space: nowrap`, `font-size: 0.65rem` and no letter spacing. At 390 px a three-column tile is about 95 px wide inside, too narrow for "LIVE MARKET DATA" (and "MARKET DATA UNAVAILABLE") on one line, so the badge spilled over the border. `.tiles` therefore uses `repeat(auto-fit, minmax(12rem, 1fr))`: one tile per row on phones, three side by side on wide screens. Label text unchanged.
- **Tests executed (local, VERIFIED):** web lint (0 warnings), `tsc --noEmit`, `vitest run`: 14 files, 196 tests passed. The new test checks the stacked header, `white-space: nowrap`, the 0.65rem size, the 12rem tile minimum and the rendered order (symbol, then badge). Screenshots at 390 and 1440 px retaken (fixture data).
- **Security findings:** none. No inline style; CSP unchanged.
- **Known limitations:** on phones the three price tiles now stack, so the Overview is taller; the bid/ask line stays hidden at 420 px and below as before. This tile reflow goes beyond the literal review instruction and needs the owner's screenshot review.
- **Outstanding dependencies:** the owner's screenshot review and "merge 228" (non-critical).
- **Next recommended task:** batch 10 step 0.

## 2026-12-10 TD-23 (#208), TD-24 (#209), TD-25 (#210), TD-26 (#211): Overview follow-ups (Claude Code)
- **Objective:** the owner's four follow-ups from the #170 screenshot review, in one grouped PR (batch 9, Track C1).
- **Implementation completed:**
  - **TD-23:** key metrics in two columns on phones, four from 600 px. Values and badges break only between words (`overflow-wrap: normal`, `word-break: normal` or `keep-all`, `hyphens: none`; `overflow-wrap: anywhere` is removed).
  - **TD-24:** content up to 88rem (about 1400 px) from 1200 px; the chart is 520 px tall there; the phone layout is unchanged.
  - **TD-25:** market data (price tiles and the chart) shows `LIVE MARKET DATA` or `MARKET DATA UNAVAILABLE` (`MarketDataBadge`), never the bare `LIVE`. Account data keeps TESTNET, SIMULATED or UNAVAILABLE; HALTED stays separate.
  - **TD-26:** the rule "unavailable means no value; never substitute a value; HALTED is always visible" is written in SYSTEM_ARCHITECTURE, with regression tests.
- **Tests executed (local, VERIFIED):** web lint (0 warnings), `tsc --noEmit`, `vitest run`: 14 files, 195 tests passed; `next build` OK. New tests:
  - each missing metric shows "unavailable"; a portfolio with no total, or with an unknown source, shows no number;
  - both halts render as an alert; no CSS rule at any width hides `.halt`; the page has exactly 4 buttons and 1 select, and no form or input;
  - the chart and tiles show `LIVE MARKET DATA`, never a bare `LIVE`; account data keeps TESTNET;
  - the CSS rules for two and four columns, no mid-word breaks, and the wide content.
  - Screenshots at 390 and 1440 px, fixture data, running and halted states.
- **Security findings:** none. No new package; no inline style; the CSP is unchanged.
- **Known limitations:** at 390 px, `LIVE MARKET DATA` wraps onto three lines inside the narrow price tiles (between words only). A shorter label for tiles would need the owner's agreement (TD-25 allows "an equally precise label agreed in review").
- **Outstanding dependencies:** the owner's screenshot review and "merge N" (non-critical, UI).
- **Next recommended task:** C2, TD-27.
- **Update, 24 Dec 2026 (owner: refresh #228 for review; Claude Web, cloud session):** `main` (`5f3eab6`) merged in. Conflicts in this register and `globals.css` resolved keeping both sides. The merge exposed one failing test: "no value or badge may break inside a word" searched the whole stylesheet, and the orders and backtest pages merged since then use `overflow-wrap: anywhere` in `.facts dd` for long ids. The test now checks the Overview's own rules and requires `overflow-wrap: normal` on `.metrics dd` and `.source`; no style changed. VERIFIED locally: 17 files, 242 tests passed; lint and typecheck clean. Mutations: `.metrics dd` set to `anywhere` (1 fails), `.source` set to `break-all` (1 fails).
- **Update, 25 Dec 2026:** `main` (`a1e4459`) merged in. #342 added the 15m and 4h buttons, so the test that lists every control on the page now expects six timeframe buttons instead of four; nothing else changed.

## 2026-12-10 TD-27 (#222): Bandit scans all of the platform's Python code (Claude Code)
- **Objective:** extend CI's Bandit step to `engine`, `risk/src` and `backtest/src` (tests excluded) and fix every finding (batch 9, Track C2).
- **Implementation completed:**
  - CI: `bandit -r libs api .github/scripts engine risk/src backtest/src -x '*/tests/*,*/container_tests/*'`.
  - 13 findings. **Fixed in code (4, B101):** the asserts in `report._trade`, `report.account` and `report._mark`, and in `walkforward._window`, became explicit checks that raise `ValueError`, so they hold under `python -O`.
  - **`# nosec` with a reason (9):** B404 ×2 (subprocess for Docker and git, fixed argument lists); B603 ×3 (the same calls, no shell, absolute git path); B105 ×2 (an empty Freqtrade key placeholder; an environment-variable name); B310 ×2 (the downloader and recorder `urlopen`, which refuse anything but https just before the call).
  - Docs: CI_CD_STRATEGY.
- **Tests executed (local, VERIFIED):** the widened Bandit run printed "No issues identified" (exit 0, 14,103 lines; 20 nosec skips, 9 of them new). `ruff`, `mypy` (268 files) and no-float are clean. `backtest/tests` and `engine/tests`: 593 passed, 2 skipped; backtest coverage 96%.
- **Security findings:** the 13 above, each fixed or justified; none suppressed to get green.
- **Known limitations:** `db/` is not in the Bandit paths (migrations and test helpers); it can be added in a later ticket if wanted.
- **Outstanding dependencies:** the owner's own "merge N" (critical: security workflow).
- **Next recommended task:** none in batch 9; the final report follows.

## 2026-12-10 S3-08 (#54): range mean-reversion candidate (Claude Code)
- **Objective:** a range mean-reversion strategy on `TradeSignalStrategy`, one entry and one exit at a time, active only in a detected range (FR-10; the grid replacement, ADR-006). Batch 9, Track B2.
- **Implementation completed:** `engine/user_data/strategies/range_mean_reversion.py` (`RangeMeanReversion`, 5m):
  - a Donchian channel over `range_period` candles, counted as a range when its width is at most `width_atr` × ATR;
  - a breakout (a close beyond the previous window's channel) locks entries out for one window;
  - entry in the lowest fifth of a valid range; exit at the midline;
  - stop at the range low minus `atr_mult` × ATR on every signal;
  - long only, no position adjustment, causal rolling and recursive indicators; three tuned parameters, defaults only.
- **Tests executed (VERIFIED):** in the pinned Freqtrade image, `test_range_mean_reversion` ran 11 tests, OK: entries inside the range; none in the warm-up; **no entry after a breakout**; entries in the lowest fifth; stops positive, below the range and equal to `low - 1 × ATR`; no stop on quiet rows; a too-narrow width allows no entry; **look-ahead (4 prefixes, including just before and after the breakout)**; exactly 3 parameters with their defaults; long only; a parameter file sets the values. Local: the strategy import and guard tests (133 passed), `ruff` and `mypy` (268 files) are clean.
- **Security findings:** none. The strategy imports nothing banned and overrides no forbidden callback (the guard ran at import in the image).
- **Known limitations:** no G1/G2 verdict: real data is being backfilled (B3), and the owner's calibration file and the S3-12 sideways definition are pending. The walk-forward command (`backtest.walkforward_run`) is in #213, not yet on main. #54 stays open.
- **Outstanding dependencies:** the owner's individual "merge N" (critical: strategy code that feeds orders).
- **Next recommended task:** C1, TD-23 to TD-26.

## 2026-12-10 TD-18 (#214), TD-19 (#215), TD-20 (#216): risk-service hardening (Claude Code)
- **Objective:** batch 9 step A2, one grouped PR. Refuse an oversized body before reading it; no refusal carries an approval id; a tested rotation for `RISK_SERVICE_KEY`.
- **Implementation completed:**
  - **TD-18:** `_bounded_body` refuses a `Content-Length` over `MAX_BODY_BYTES` (or one that is unreadable) without reading. Otherwise it reads the stream in chunks and abandons it once past the limit. The answer is 413 (`invalid_request`, `body_too_large`), before the signature check; it is counted and logged without the body or the signature.
  - **TD-19:** the response carries `approval_id` only for `approve`; every refusal answers null (`request_id_reuse` included). The log line keeps the row id.
  - **TD-20:** `RISK_SERVICE_KEY_PREVIOUS` is accepted only as a bounded overlap (`auth.authenticate`, counted as `approval_previous_key`). A previous key that is too short or equals the current one stops the service. The window, replay and reuse rules apply to both keys. The procedure is in SECRETS_MANAGEMENT section 6.1 and RUNBOOK 6.0, with the compose variable and `.env.example`.
  - The caller contract (RISK_ENGINE_ARCHITECTURE section 5) states that a refusal never carries an `approval_id`. No migration.
- **Tests executed (local, VERIFIED):** `ruff`, `ruff format`, `mypy` (269 files) and the no-float check are clean.
  - `risk/tests` with a throwaway TimescaleDB: 183 passed; `riskengine` coverage **99.31%** (gate 80%), `app.py` 99%, `auth.py` 100%.
  - New `test_risk_hardening.py`, 16 tests: exactly the limit is decided; one byte over is 413; a correct `Content-Length` over the limit is refused with 0 bytes consumed; a false `Content-Length` and a chunked 1 MiB body stop at the limit plus one 4 KiB chunk; the limit applies before the signature; every refusal path without a database has a null `approval_id`; current, previous and unknown keys; freshness for the previous key; start-up refusals with no key in the message.
  - The database refusal tests were updated for TD-19.
  - **End to end in the local stack** (`risk/e2e/key_rotation.py`, two throwaway keys, never printed): step 1 A `[200 x5]`; step 2 (B current, A previous) A callers `[200 x5]`, B callers `[200 x5]`, 5 `previous_key` lines; step 3 (B only) B `[200 x5]`, A `[401 x5]`. **Refused signed requests during the rotation: 0. PASS.**
- **Security findings:** none open.
- **Known limitations:** TD-18: the service never keeps more than `MAX_BODY_BYTES`, but it receives at most one more transport chunk (h11 reads up to 64 KiB at a time) before dropping it. The criterion's "read" is met at the application level; the uvicorn or proxy-level cap (TD-18 requirement 4, optional) is not added. Hence "Refs #214" until the owner or Claude Web decides.
- **Outstanding dependencies:** the owner's individual "merge N" (critical: risk service and authentication).
- **Next recommended task:** B1, S3-12.

## 2026-12-10 S3-12 (#223): G1 evaluator (Claude Code)
- **Objective:** a recorded G1 verdict from an S3-04 backtest report, the criteria of ACCEPTANCE_CRITERIA section 3 unchanged (batch 9, Track B1).
- **Implementation completed:** `backtest/src/backtest/g1.py`, with one reason per criterion:
  - data coverage from the period and the reference pair's daily closes (3 years, the whole of 2022, a sideways period, no missing day);
  - at `x1`: a profit factor above 1.2, a drawdown below 10%, and at least 100 trades;
  - at `x2`: a net PnL above 0;
  - the full metric set at both levels;
  - plus `summary()` (redacted) and a `daily_closes()` helper.
- **Design decisions for review:** (1) Each criterion is checked at the cost level G1 names (profit factor, drawdown and trades at ADR-005 costs; profitability at doubled costs). The spec's sentence "every criterion at both cost levels" would tighten G1, so the criteria are kept unchanged. (2) **Sideways period: OWNER DECISION REQUIRED.** The proposal: at least 60 consecutive days in which the daily closes stay within a 20% band (max over min, minus one). (3) "The whole of 2022" means the period starts on or before 1 Jan 2022 and ends on or after 1 Jan 2023. (4) A profit factor that cannot be computed (no losing trade) fails, never passes by default.
- **Tests executed (local, VERIFIED):** `ruff`, `ruff format`, `mypy` (270 files) and the no-float check are clean. `test_g1.py`: 26 passed, `g1.py` 100%. `backtest/tests` with the gate: 299 passed, 2 skipped (database tests, which run in CI), 96.89% (gate 95%).
- **Security findings:** none. The reasons carry no value (tested).
- **Known limitations:** no real verdict yet; it needs the backfilled candles, the owner's calibration file and the sideways decision. The runner does not call `g1` yet; wiring it into `backtest.run` is a small follow-up, once the definition is decided.
- **Outstanding dependencies:** the owner's "merge N" (non-critical, research tooling).
- **Next recommended task:** B2, S3-08.

## 2026-12-10 Docs: backlog sync before batch 9 (#220) (Claude Code)
- **Objective:** batch 9 step 0. Bring BACKLOG.md up to date with the merges since batch 8, file the S3-12 and TD-27 specs, publish the unpublished specs, and set the batch 9 Now table (A59: three tracks).
- **Implementation completed:**
  - DONE with commits: S4-03 (#200 `14058f8`), S4-05 (#203 `c9a1e39`), S3-05 (#207 `dd3e5dc`), S3-09a (#197 `ac77dd7`; S3-09b open, so #55 stays open), S2-10 (#170 `6a69693`), TD-22 (#202 `8b16a88`).
  - TD-23 to TD-26 rows (specs merged with #212 `bc0f145`), READY in batch 9. TD-18 to TD-21 have issues #214 to #217.
  - S3-11 BLOCKED by S2-11 (#181); S4-07b BLOCKED until #219 merges.
  - New specs, with every standard field: `phase-03/S3-12-g1-evaluator.md` and `phase-02/TD-27-bandit-full-coverage.md`.
  - Published: S2-05b #221, TD-27 #222, S3-12 #223.
  - Issue #43: `status:ready` removed; it keeps `status:blocked` and stays open for the owner's local login check.
- **Tests executed (VERIFIED):** the dry runs for Phases 2 and 3 listed exactly S2-05b, TD-27 and S3-12 (S2-16 is not on main: #206 is unmerged). After `--apply`, both dry runs printed "0 to create; nothing created". Governance check: 0 problem(s).
- **Known limitations:** the Phase 2 dry run reports six older issues whose titles differ from their specs (TD-03 #127, TD-06 #139, TD-07 #140, TD-14 #183, TD-15 #184, TD-16 #188); none was changed. This PR closes no issue (#41, #43 and #127 wait for the owner's checks; #52 and #68 for evidence).
- **Outstanding dependencies:** the owner's "merge N" (docs only, not a governance document).
- **Next recommended task:** A1, the #219 changes R1 to R4.

## 2026-12-10 AfrikaFX assessment and master specification (Claude Web, docs only)
- **Objective:** the owner's AfrikaFX master directive (10 Dec 2026): an evidence-based assessment of the repository and deliverables 1 to 10.
- **Implementation completed:** `docs/product/afrikafx/` (assessment, PRD, functional architecture, technical assessment, capability matrix, accounting and profit-allocation spec, risk and failure register, testing strategy, roadmap, Claude Code batch 12 prompt, investor description); ADR-014 (Provisional, one order-submission authority) with its P17 rows in the decision register and the ADR index; a docs index line.
- **Files changed:** the files above, `docs/adr/README.md`, `docs/decision-register.md` (P17 row and one queue row only), `docs/README.md`, this register.
- **Tests executed:** governance check (link and leak check). No code changed.
- **Results:** see the PR. VERIFIED facts are cited by file, migration, PR or CI run; INFERRED items are labelled.
- **Security findings:** none new. Finding C-1 (two order-submission paths once PR #219 merges) is an architecture risk, addressed by ADR-014 (OWNER DECISION REQUIRED, PD-2).
- **Known limitations:** proposal only. No decision recorded, no ticket marked READY, no issue created or closed. The 50 / 30 / 20 allocation is unapproved (PD-1); no percentage exists in code or config.
- **Outstanding dependencies:** PD-1 to PD-9 (assessment section 12) and the existing owner queue.
- **Next recommended task:** owner decides PD-2 before PR #219 merges; then batch 12 step 0 after batch 11 step 0.

## 2026-12-10 S3-06 (#52): EMA/RSI trend candidate and the Freqtrade walk-forward (Claude Code)
- **Objective:** an EMA-crossover trend strategy with an RSI filter on the `TradeSignalStrategy` base, taken through G1 and G2 (FR-10).
- **Implementation completed:**
  - `engine/user_data/strategies/trend_ema_rsi.py` (`TrendEmaRsi`, 5m): enters when the fast EMA is above the slow EMA and the RSI is in 50 to 70, on closed candles, never in the 400-candle warm-up. The stop is `close - atr_mult * ATR` on every signal row, and a row without a valid stop never signals. It exits on the cross back, or at the `minimal_roi` target of 4%. Long only, no position adjustment. Three tuned parameters (`ema_fast`, `ema_slow`, `atr_mult`); the file holds defaults only. Recursive indicators (`ewm(adjust=False)`), so no look-ahead.
  - `backtest.freqtrade_source` (one Freqtrade backtest per window and variant, the variant as Freqtrade's parameter file, written from its Decimal or int text) and `backtest.walkforward_run` (the command: candles, costs at 1x and 2x, the walk-forward, the G2 verdict, a private report and catalog row, a redacted standard output).
- **Design decisions for review:** (1) The strategy tests are container tests (`engine/strategy/container_tests/test_trend_ema_rsi.py`, which CI's stack step already discovers), not `engine/tests`: pandas and Freqtrade exist only in the pinned image. (2) The command is `python -m backtest.walkforward_run` rather than the ticket's `backtest.walkforward`, which stays the S3-05 library. (3) The target is a fixed `minimal_roi` (4%), not tuned: `custom_exit` belongs to the base (TD-04), and the ticket allows at most 3 tuned parameters. (4) The RSI band (50 to 70) and the periods (RSI 14, ATR 14) are fixed defaults, not tuned.
- **Tests executed (VERIFIED):** in the pinned Freqtrade image: `test_trend_ema_rsi` 11 tests OK. Local: `engine/tests` 301 passed. `backtest/tests` with the gate: 293 passed, 2 skipped (database tests; CI runs them), 96.83% (gate 95%); `freqtrade_source` 100%, `walkforward_run` 98% before the gap test was added, its last missing branch. `ruff`, `ruff format`, `mypy` (265 files) and the no-float check are clean. Local evidence against the pinned image: `FreqtradeSource` with the real `run_in_docker` on synthetic candles gave 19 intents per variant, all inside the period and every stop below its entry. The parameter file took effect: `atr_mult` 2.0 against 3.0 changed the stops.
- **Results:** CI: see the PR. **No G1 or G2 verdict yet** (BLOCKED, below).
- **Security findings:** none. No dependency added. Parameter files and exports live only in temporary directories; standard output carries only the verdict and its reasons.
- **Known limitations:** the G1/G2 evaluation on real data is **BLOCKED**. The local `candles` table holds 0 rows: it needs at least 3 years of BTC/USDT, ETH/USDT and BNB/USDT 5m public candles, including 2022. And there is no private slippage and spread calibration file on this machine (`backtest/.private/`, git-ignored, A32). No G1 evaluator exists yet beyond the S3-04 runner's non-gate verdict (G1 criteria: 3 years, PF > 1.2, profitable at 2x costs, drawdown below 10%, 100+ trades). The `docs/reports/` summary waits for the verdict. The issue stays open until then.
- **Outstanding dependencies:** the owner's "merge N" (critical: strategy code that will feed orders, #125). S3-05 merged as #207 (`dd3e5dc`). For the evaluation: public candles loaded locally and the private calibration file, which are owner inputs.
- **Next recommended task:** S4-10 (#68), code and tests only; its testnet smoke run is not authorised.

## 2026-12-10 Docs: TD-18 to TD-21 published (#214 to #217) (Claude Code)
- **Objective:** after TD-22 (#202) merged, publish the four filed specs and record their issue numbers (owner, batch 8b step 2).
- **Implementation completed:** a Phase 4 dry run listed exactly 4 to create (S4-01 to S4-15 and TD-17 skipped as existing; no S4-08 duplicate). `--apply` created TD-18 #214, TD-19 #215, TD-20 #216, TD-21 #217. Each spec's GitHub row now names its issue.
- **Tests executed (VERIFIED):** a second dry run printed "0 to create; nothing created". TD-21's title is the #198 wording ("any entry order"). Governance check: see the PR.
- **Known limitations:** #66's title still differs from its spec ("[S4-08] L3 kill switch exit ladder (ADR-007, O4)" against "[S4-08] L3 kill switch: hold behind exchange stops and alert (ADR-007 amended, O4 = B)"); left unchanged until the owner says to rename it. On this machine the wrapper's default `python3` is the Store alias, so it ran with `PYTHON=python`.
- **Outstanding dependencies:** the owner's "merge N" (docs only, not a governance document; A47).
- **Next recommended task:** S4-10 (#68), code and tests only.

## 2026-12-10 Docs: frontend follow-ups TD-23 to TD-26 from the #170 screenshot review (Claude Web)
- **Objective:** record the owner's four frontend follow-ups (10 Dec 2026, 15:04 UTC) as separate tickets, outside PR #170.
- **Implementation completed:** specs TD-23 (mobile key metrics, #208), TD-24 (desktop width, #209), TD-25 ("LIVE" chart label to "LIVE MARKET DATA", #210), TD-26 (unavailable-data and HALTED visibility guard, #211) in `docs/roadmap/issues/phase-02/`; issue bodies equal the spec files.
- **Tests executed:** `governance_check.py` 0 problems; `publish_issues.py 2` dry run skips all four (VERIFIED).
- **Security findings:** none. No halt, permission or CSP change is in scope of any of the four.
- **Known limitations:** none are READY; Claude Web marks READY.
- **Outstanding dependencies:** #170 is merged (6a69693, 10 Dec 2026); this docs PR waits for the owner's "merge N".
- **Next recommended task:** TD-26 first (guard), then TD-25, TD-23, TD-24.

## 2026-12-10 S4-05 (#63): daily loss limit, L1 pause and the start-of-day rule (Claude Code)
- **Objective:** pause new entries for the rest of the UTC day when the loss since the start-of-day snapshot reaches 2% (FR-22, A5, A44, ADR-007 L1), and refuse every entry while the day's start of day is missing or late (owner's acceptance criterion, batch 8b). Stacked on #200 (S4-03).
- **Implementation completed:** migration 0016 (revises 0015; one head): `daily_loss_pauses` (one row per account and UTC day, forced RLS, no direct writes, `limit_fraction` at most 0.02 by check), `daily_loss_pause_set` (session account only; critical risk event and audit row) and `daily_loss_pause_expire` (earlier days only, by the database clock; info event and audit row), and `equity_snapshots.lateness` (start-of-day rows). `riskengine.daily_loss` (Decimal; `DAILY_LOSS_LIMIT` 0.02 tested equal to the approved ceiling; `START_OF_DAY_TOLERANCE` 5 minutes, Provisional). The pipeline checks, right after the halt: unreadable day (`daily_loss_unknown`); a recorded pause (`daily_loss_limit`); a missing, late or non-positive start of day (`start_of_day_unknown`, no loss computed, no pause); known-missing equity (pauses, ticket decision 2); loss >= 2% (pauses). The service records the pause, records the end of earlier days' pauses before each decision, and has an injectable clock for tests. The acceptance criterion was added to the ticket file and to issue #63's body.
- **Design decisions for review:** (1) L1 is a per-day table, not `halt_state`: a persistent halt is cleared only by the owner's incident procedure, and L1 must end by itself at 00:00 UTC. (2) Enforcement reads the pause for the service's UTC day; expiry is only a record, by the database clock, so `risk_app` can never end today's pause. (3) Unreadable capital refuses (`capital_unknown`) without a pause; only equity known to be missing pauses.
- **Tests executed (local, VERIFIED, fresh throwaway TimescaleDB):** `ruff`, `ruff format`, `mypy` (258 files) clean; `alembic upgrade head` / `downgrade 0015` / `upgrade head` and one head `0016`; `db/tests/test_daily_loss.py` 20 passed; full risk suite with the DB tests 166 passed, coverage 98.76% (gate 95%; `daily_loss.py` 100%), plus 2 tests added after it for the two uncovered paths (32 passed); full `db/tests`: see the PR.
- **Results:** CI: see the PR.
- **Security findings:** none open.
- **Known limitations:** OWNER DECISION REQUIRED: unknown equity pauses for the rest of the day, as ticket decision 2 says; a short snapshot gap would stop entries until 00:00 UTC (alternative: refuse without pausing). The 5-minute tolerance is Provisional; a reader down over midnight stops entries for the day. No balance reader yet, so every request is still refused. Intraday gaps can exceed 2% before the check. Alerts are S6-04.
- **Outstanding dependencies:** #200 merges first (this PR is stacked on it), then the owner's "merge N" (critical).
- **Next recommended task:** S4-10 (#68). Track B is blocked: S3-05 needs a decision on NumPy/pandas (not locked).

## 2026-12-10 S3-05 (#51): walk-forward, deflated Sharpe ratio and Monte Carlo (Claude Code)
- **Objective:** evaluate a strategy over at least 5 rolling in-sample and out-of-sample windows, with parameter stability, the deflated Sharpe ratio, a Monte Carlo drawdown and the G2 verdict (FR-17, G2).
- **Implementation completed:** `backtest.walkforward` (windows, grid of at most 3 parameters, every variant counted, in-sample selection at 1x, out-of-sample at 1x and 2x through `fills.simulate`, look-ahead check, stability, a private report and a redacted summary); `backtest.dsr` (Bailey and López de Prado, Decimal normal CDF and inverse); `backtest.montecarlo` (10,000 bootstrap resamples, seeded, 95th percentile by nearest rank); `backtest.verdict` (G2 criteria unchanged, at both cost levels). Docs: TESTING_STRATEGY section 4.
- **Design decisions for review:** (1) No NumPy or pandas: the standard library and Decimal (owner, 10 Dec 2026). (2) A strategy is an intent source `(candles, params, start, end) -> intents`; a Freqtrade source (one backtest per window and variant) comes with S3-06. (3) Leakage is prevented by construction: a source is never handed a candle at or after its period's end. A look-ahead check re-runs each out-of-sample period cut short; a window whose entries change is void (unprofitable, left out of the statistics), so the future-peeking dummy scores badly. The last candle before a cut is left out of the comparison, because an honest entry there fills on the next candle. (4) "Profitable" means the equity change over the window, open positions marked at the last close (stricter than closed-trade PnL). (5) The deflated Sharpe ratio uses per-period returns. The trials are every in-sample variant of every window; a variant with no variation counts as Sharpe 0. G2 sets no threshold, so "reported" means it could be computed. (6) The Monte Carlo limit is "below 10%": exactly 10% fails. (7) "Most windows" means more than half: 3 of 6 fails.
- **Tests executed (local, VERIFIED):** `ruff check`, `ruff format --check`, `mypy` (262 files), no-float check on `backtest/src` clean. New tests: 98 passed (`test_dsr`, `test_montecarlo`, `test_walkforward`, `test_verdict`). Coverage: `dsr` 100%, `walkforward` 100%, `verdict` 100%, `montecarlo` 98%. The full `backtest/tests` run with the gate: 273 passed, 2 skipped (the database catalog tests, which run in CI), 96.65% (gate 95%). Known answers: SR0 0.113172 a day and DSR 0.900397, the paper's 0.1132 and 0.9004.
- **Results:** CI: see the PR.
- **Security findings:** none. No dependency added. Results and tuned parameters go to the private store only (A32). The redacted summary carries no parameter, balance or metric, and a test checks that.
- **Known limitations:** no command-line runner and no Freqtrade source yet; S3-06 brings the first real strategy through it. A deflated Sharpe threshold is not part of G2: OWNER DECISION REQUIRED if one is wanted. A real run has not been made, so no gate is assessed.
- **Outstanding dependencies:** the owner's "merge N" (A47; not critical under A34: research code that places no order).
- **Owner decision (10 Dec 2026, merge approval for #207):** the deflated Sharpe ratio stays a reported metric with no pass/fail threshold until validated on real data; the G2 row in docs/project/ACCEPTANCE_CRITERIA.md now says "95th-percentile Monte Carlo drawdown", matching the code.
- **Next recommended task:** S3-06 (#52), stacked on this PR while it is unmerged.

## 2026-12-10 TD-22 (#201): idempotent issue publishing (Claude Code)
- **Objective:** publish S and TD specs without duplicates (owner's option A, batch 8b step 2). In batch 8 the old script read only `S*.md` and matched exact titles, so it offered a duplicate of #66 (S4-08) and could not publish TD-18 to TD-21.
- **Implementation completed:** spec `docs/roadmap/issues/phase-02/TD-22-idempotent-issue-publishing.md` and issue #201 (created by hand, after checking that no such issue existed; #108 was the closed one-off publication task). New `.github/scripts/publish_issues.py` (standard library only): reads `S*.md` and `TD-*.md`, with the first `# [ID]` heading as the title (TD-03, TD-04 and TD-05 have a status note above it); treats a spec as published when any issue, open or closed, has a title starting with the same `[ID]` (whole-ID match, so `[S4-07a]` does not publish S4-07); pages through `gh api repos/{owner}/{repo}/issues?state=all&per_page=100&page=N` until an empty page, skipping pull requests; dry run by default, `--apply` to create, `--not-authorised` to add that label (no longer automatic, A37); reports title mismatches without editing anything; stops before any creation on a malformed spec, a duplicate ID or a bad GitHub answer. `publish_phase_issues.sh` is now a thin wrapper with the same command line.
- **Tests executed (local, VERIFIED):** `engine/tests/test_publish_issues.py` 20 passed (fake `gh`: existing skipped, missing created, changed title with the same ID skipped and reported, closed issue counts, two runs create nothing the second time, dry run by default, the label only with the flag, paging until an empty page and pull requests ignored, whole-ID match, malformed specs and bad answers create nothing, every committed spec folder parses); `ruff`, `ruff format`, `mypy` (230 files) clean; Bandit on CI's paths clean. Real read-only dry run for Phase 4: skips S4-01 to S4-15 and TD-17 (#191), reports `title differs: S4-08 ... issue #66 '[S4-08] L3 kill switch exit ladder (ADR-007, O4)'`, and would create exactly TD-18, TD-19, TD-20 and TD-21.
- **Security findings:** Bandit B404, B603 and B607 (Low) on the `gh` call, handled as in `governance_check.py`: a `nosec` naming the three checks, with the reason in a comment (a fixed program, an argument list, no shell, only repository spec data).
- **Known limitations:** #66's title differs from its refined spec; left unchanged (the owner decides whether to rename it).
- **Outstanding dependencies:** the owner's "merge N" (A47). After the merge: Phase 4 dry run, then `--apply` for TD-18 to TD-21, with the numbers recorded in a docs PR.
- **Next recommended task:** S4-05 (#63), stacked on #200.

## 2026-12-10 S2-15 and S2-16 updated with the owner's 18:47 UTC decisions (Claude Code, docs only)
- **Objective:** record the owner's decisions on C1 (provisional internal name; KIPI, WIPO, class, company-name, domain and legal checks before launch; no clearance claims), C9 (local assets with source, version, licence and attribution recorded), C10 (Inter and Space Grotesk approved) and C5 refined (ENVIRONMENT UNVERIFIED blocks exposure-increasing actions only; no automatic cancel of confirmed stops; backend-enforced and audited).
- **Implementation completed:** S2-15 section 4, sub-tickets, file structure (`docs/brand/ASSET_REGISTER.md`), acceptance criteria 2a and 2b, sequence and risks; S2-16 objective, requirement 4, tests, acceptance criteria 4, 4a, 4b and risks.
- **Conflict (OWNER DECISION REQUIRED, recorded):** C9 assumes a private repository; the repository is public (A24; GitHub API `visibility: public`, 10 Dec 2026). The owner answered "not right now" to making it private (18:48 UTC), so logo and font files are deferred until it is private or public assets are separately approved.
- **Tests executed:** governance check (see the PR). **Results:** docs only, no code, no orders (VERIFIED). **Security findings:** none.
- **Outstanding dependencies:** implementation authorisation; recording the 10 Dec brand decisions in the decision register (governance document, separate critical PR); optional C12 and C13.
- **Next recommended task:** on authorisation, S2-16a, then S2-15b without font files.

## 2026-12-10 S2-15 finalised with the owner's C2 to C5 decisions; S2-16 environment ticket (Claude Code, docs only)
- **Objective:** apply the owner's decisions of 10 Dec 2026, 14:50 UTC (C2 contrast, C3 amber warning, C4 no PROTECTED label, C5 backend-authoritative environment) to the S2-15 spec, and specify the backend environment ticket first.
- **Implementation completed:** S2-15 section 4 marks each conflict Decided, Resolved or Owner; colour tokens with text, UI-boundary, amber and tint variants (brand hex values unchanged); seven status labels (STOPS CONFIRMED, UNVERIFIED, STALE DATA, WARNING, HALTED, REQUIRES OWNER ACTION, ENVIRONMENT UNVERIFIED); environment indicator moved to S2-15d after S2-16a; acceptance criteria 4, 6, 6a, 6b, tests, screenshots, sequence and risks updated. New `docs/roadmap/issues/phase-02/S2-16-trading-environment-source.md` (S2-16a read endpoint, S2-16b risk-service refusal, critical).
- **Files changed:** S2-15 and S2-16 specs, `docs/roadmap/issues/README.md`, this file.
- **Tests executed:** governance check (see the PR); contrast ratios recomputed with the WCAG formula (VERIFIED by script).
- **Results:** no code changed, no order placed (VERIFIED: docs-only diff).
- **Security findings:** none.
- **Known limitations:** S2-16 file paths are hypotheses; S2-16b's "exits stay possible" follows the constitution and should be confirmed by the owner against "fail closed for trading actions".
- **Outstanding dependencies:** OWNER DECISION REQUIRED: implementation authorisation; C1 (legal view and trademark search), C9 (assets in the public repo), C10 (font assets); optional C12 and C13.
- **Next recommended task:** on the owner's authorisation, S2-16a (backend) with S2-15a and S2-15b (frontend).

## 2026-12-10 M19 authorisation package (CO-8a, #12) and AfrikaFX brand spec (S2-15) (Claude Code, docs only)
- **Objective:** A59 item 4 and the owner's two follow-up instructions of 10 Dec 2026: the 11-point M19 Binance Spot Testnet authorisation package, and the AfrikaFX branding specification from the owner's brand direction.
- **Implementation completed:** `docs/sprint-1/closeout/CO-8a-m19-probe-proposal.md` (objective and AC1 to AC9; BTCUSDT, MARKET and STOP_LOSS_LIMIT; 20 USDT; testnet-only host, key and redirect controls; expected responses and lifecycle per case T1 to T9; cancellation and open-order proof; cleanup and reconciliation R1 to R5; exposure cap; failure handling; no-withdrawal evidence; 11 required script fixes; exact PowerShell procedure; authorisation wording). `docs/roadmap/issues/phase-02/S2-15-afrikafx-branding.md` (frontend assessment, 14 conflicts C1 to C14, logo construction, colour tokens with measured contrast, typography, components, risk-state design, chart theming, sub-tickets S2-15a to S2-15g, file structure, acceptance criteria, test plan, sequence, risks). Link from CO-8; row in the issues README.
- **Files changed:** the two files above, `docs/sprint-1/closeout/CO-8-m19-probe.md`, `docs/roadmap/issues/README.md`, this file.
- **Tests executed:** `python3 .github/scripts/governance_check.py` (see the PR); contrast ratios computed with the WCAG relative-luminance formula (VERIFIED by script).
- **Results:** no order placed, no key used, no code changed (VERIFIED: docs-only diff).
- **Security findings:** the current `spikes/m19/stop_orders.py probe` has fixed client IDs, sells back `executedQty`, has no cleanup on failure (CO-8 says it does) and follows HTTP redirects with a signed request. Recorded as required fixes in CO-8a section 12; the probe must not run before they merge (INFERRED from the code, not run). The proposed brand colours fail WCAG AA as text (S2-15 C2); text variants proposed.
- **Known limitations:** the T4, T6 and T8 error codes and `cancelReplace` behaviour come from Binance's public documentation, not a testnet run (NOT VERIFIED). The logo is not drawn yet (S2-15a). S2-15 is not published as a GitHub issue.
- **Outstanding dependencies:** OWNER DECISION REQUIRED: which M19 cases to authorise; answers to S2-15 C1 to C14 (at least C2, C3, C4, C5, C10, C12).
- **Next recommended task:** the M19 script-hardening PR (critical, owner merges); S2-15a and S2-15b after the spec is approved.
- **Update, 24 Dec 2026 (owner: refresh #206 for review; Claude Web, cloud session):** `main` (`5f3eab6`) merged in; the only conflict was this register, resolved keeping every entry. The two specifications and the M19 package are unchanged; the probe script `spikes/m19/` has not changed since they were written, so the package's section 12 still applies. Nothing here authorises a testnet order.
- **Update, 25 Dec 2026:** two wording faults in CO-8a corrected, found by the review of #343: AC1 now says P0 to P2 (there is no P3) and points to section 13; hardening fix 4 now names the documented T4, T6 and T8 refusals. The cases, figures and section 14 authorisation wording are unchanged, and the probe is still not authorised.

## 2026-12-10 S4-03 (#61): equity, start-of-day snapshot and capital floor (Claude Code)
- **Objective:** compute equity in Decimal, snapshot it at the 00:00 UTC reset (A44), and derive the capital floor from C0 with the upward-only ratchet (A45, off by default).
- **Implementation completed:**
  - **Migration 0015** (revises 0014 since #197 merged as `ac77dd7`; first written against 0013): `equity_snapshots` (start of day, one per UTC day, and periodic; testnet or simulated label) and `capital_floor_state` (C0 set once; the floor starts at C0 x 0.90 and never decreases, by trigger; no DELETE), forced RLS on both; `capital_set_starting` and `capital_set_ratchet` (`api_app`, platform owner, audited), `capital_observe` (`risk_app`, session account only; raises high water and the ratcheted floor, `floor_raised` risk event).
  - **Risk service:** `riskengine.equity` (best-bid marks, 30 s staleness, naive times refused), `riskengine.capital` (base, ratchet and effective floor), `riskengine.snapshots` (`take_snapshot`, `latest_equity`, `start_of_day_equity` for S4-05). After the halt, the pipeline refuses `capital_unknown`, `no_starting_capital`, `equity_unknown` or `capital_floor_breached`; everything else is still `not_implemented` (S4-04).
  - **API:** `POST /api/v1/capital/starting` and `POST /api/v1/capital/ratchet` (platform owner, step-up `capital.starting.set` / `capital.ratchet.set`; refusals audited as `admin.capital.refused`).
  - CI's no-float check covers `api/src/tradeapi/capital`. Docs: RISK_ENGINE_ARCHITECTURE, DATABASE_ARCHITECTURE.
- **Design decisions for review:** (1) The spec's `config/capital.toml` is replaced by `capital_floor_state` (ticket decision 2). (2) The drawdown ceiling is a constant in `riskengine.capital`, tested equal to `tradecore.config.APPROVED_CEILINGS`, so the service gains no library dependency. (3) Equity for the pipeline is the newest periodic snapshot no older than 90 s (Provisional). (4) The start-of-day snapshot is the first observation at or after 00:00 UTC. (5) An asset outside the approved pairs is valued at zero (conservative). (6) The decision register is not changed: O10 and O12 are already decided (A44, A45).
- **Tests executed (local, VERIFIED, throwaway TimescaleDB and Redis):** `ruff`, `ruff format`, `mypy` (240 files) clean; risk unit tests (equity known answers, stale marks, UTC boundary, floor arithmetic, ratchet property test over random paths, pipeline refusals) and the contract and inventory tests 119 passed; `db/tests/test_equity_capital.py` and `test_isolation.py` (new probes) 172 passed; `api/tests/capital` 6 passed; full risk suite with the DB tests (`REQUIRE_DB=1`) 125 passed, coverage 99.24% (branch).
- **Results:** CI: see the PR.
- **Security findings:** none open.
- **Known limitations:** the testnet balance reader (read-only key, keycheck first, owner's machine only) is not built: nothing writes periodic snapshots outside tests, so equity is unknown and every entry is refused (fail closed). No GET endpoint for capital yet (dashboard). Acting on a breach is S4-05 and S4-08.
- **Outstanding dependencies:** Claude Web's verification and merge on the owner's conditional approval (critical: capital, risk engine, migration with RLS and grants, CI workflow). Repointed after #197 merged (batch 8b, step 3): 0015's `down_revision` is "0014"; main merged in; 0014 frozen in the migration tests; the round trip includes 0014; the 0015 downgrade test compares with the 0014 shape; the CI no-float list keeps `api/src/tradeapi/capital` beside main's `strategies` and `config_loader.py`.
- **Next recommended task:** S4-05 (#63), stacked on this branch.

## 2026-12-10 S3-09a (#55, PR #197): an older pending increase can never become active after a newer change (Claude Code)
- **Objective:** Claude Web's second review of #197 (batch 8b, step 1): a risk increase approved earlier still took effect when its 24 hours ended ("latest effective_at wins") and replaced a cut approved in the meantime.
- **Implementation completed (migration 0014 changed in place; revision "0014", down_revision "0013"; one head):**
  1. **Supersede at write time.** `strategy_config_approve`, under the same advisory lock, supersedes every other approval of the account and strategy that is still pending (not cancelled, `effective_at` > now): `superseded_at`, `superseded_by`, a `risk_events` row (`strategy_config_superseded`, warning) each, and the API writes an `account.strategy_config.superseded` audit row each, before the approval's own row. Superseding on any newer approval (not only a reduction), as the ticket allows: at most one approval is ever pending. A superseded configuration cannot be approved again (`superseded`, 409 `config_superseded`) or cancelled (`already_superseded`); a new proposal is needed.
  2. **Revalidate when the delay expires.** One definition of the configuration in force, `strategy_config_in_force(account, strategy, at)` (security invoker, so row-level security applies to the caller): approvals in the order they take effect; each takes over only if it is not cancelled or superseded, its `baseline_config_id` (stored at approval) is still the configuration in force, and, for a delayed approval, it still passes `strategy_config_valid` (today's rules, kept equal to `classify.content` by a parity test). Otherwise it is void and the previous configuration stays. Used by `store.effective` (and so the `GET /strategies` listing and the proposal comparison), the approval baseline and `engine/config_loader.py`. The API and the loader also run today's Python validation on the result and fail closed (cash; state `invalid`; the loader skips and reports it) without falling back to an older configuration.
  3. **No automatic restore of higher risk:** nothing brings back an older proposal or approval; returning to 0.5 needs a fresh proposal, approval and the full 24 hours (tested).
  4. `GET /strategies` states: `proposed`, `pending`, `effective`, `superseded`, `cancelled`, `inactive` (replaced, or void at expiry), `invalid`; `superseded_at` and `superseded_by` are returned. `api/openapi.json` and `web/src/api/schema.ts` regenerated.
- **Tests (the review's sequence, database and API):** v1 0.05 in force; v2 0.5 approved (pending); v3 0.04 approved (at once) -> v2 superseded by v3 with one risk event; the configuration in force is v3 at 0, 23.99, 24, 24.01, 48 hours and 30 days, with the stored times moved a day back too; v2 is never in force; approving v2 again is refused and audited; the loader returns v3 before, at and after v2's effective_at. Also: a baseline changed by another path (the table owner inserts an approval) voids the pending approval at expiry; a delayed approval that no longer validates is void and the previous one stays; a cancelled approval stays out; a newer increase supersedes a pending one; another account's session sees nothing; GET shows `superseded`, `inactive` and `invalid`; the readers' grants and invoker mode. Two loader tests relied on "latest wins" with a still-pending first approval; they now put the first in force first (their point is unchanged).
- **Tests executed (local, VERIFIED, fresh throwaway TimescaleDB and Redis):** `ruff`, `ruff format`, `mypy` (242 files) clean; Bandit on the changed packages no issues; `db/tests` 571 passed (fresh database, includes the migration round trip); `api/tests/strategies` 13 passed; `engine/tests/test_config_loader.py` 7 passed; OpenAPI contract 1 passed; `governance_check.py` 0 problems. Semgrep runs in CI only (OneDrive uv cache).
- **Results:** CI: see the PR.
- **Security findings:** none open. This resolves the design question recorded in the previous entry (a decrease approved while an increase was pending).
- **Known limitations:** `strategy_config_valid` mirrors today's Python rules; if those rules change, the SQL mirror changes only with a migration (the parity test fails until it does). A configuration already in force that later fails validation is treated as cash (fail closed), never replaced by an older one.
- **Outstanding dependencies:** Claude Web's verification, then the merge on the owner's conditional approval (critical). #200 repoints 0015 to 0014 after this merges.
- **Next recommended task:** TD-22 (idempotent issue publishing), then the #200 repoint, S4-05 and S3-05.

## 2026-12-10 S3-09a (#55, PR #197): corrections from the review (Claude Code)
- **Objective:** the batch 8 corrections to #197 before Claude Web's second review.
- **Implementation completed:**
  1. The three `assert account is not None` in `strategies/routes.py` (Bandit B101; removed under `python -O`) became `_account_of`, which refuses with 403 `no_active_account`.
  2. Approval is revalidated: the stored configuration passes today's `content()` rules again (else 409 `config_invalid`, audited), and `strategy_config_approve` decides `risk_increasing` again under the propose lock against the configuration in force at approval (`strategy_config_increases`, the same rule as `classify.risk_increasing`), keeping the stricter of that and the proposal's flag. A risk increase is refused (409 `halted`, audited) while the account or the platform is halted or the halt row is missing; a decrease stays possible.
  3. A stale proposal cannot skip the 24-hour delay (the review's case: 0.5 proposed while 0.5 was in force, active cut to 0.05, then approved: an increase with the full 24 hours). Other stale cases tested: nothing in force (always an increase), a cancelled approval is never the baseline, a pending larger configuration is not the baseline, an increase flagged at proposal keeps its delay after the value in force rose, and the halt changing after proposal.
  4. 0014 revises 0013; one head. 0013 is frozen in the migration tests; the round trip includes 0013.
  5. Latest `main` merged in (S4-07a and S3-04).
- **Tests executed (local, VERIFIED, throwaway TimescaleDB and Redis):** `ruff`, `ruff format`, `mypy` (242 files) clean; Bandit `No issues identified`; `db/tests/test_strategy_config.py` and `test_config_loader_db.py` 54 passed; `db/tests/test_migrations.py` 45 passed; `api/tests/strategies` and `api/tests/halt` 22 passed; new unit tests and the inventories 86 passed; OpenAPI contract 1 passed.
- **Results:** CI: see the PR.
- **Security findings:** none open. Design question for review: a decrease approved while an earlier increase is still pending is overridden when that increase takes effect (unchanged behaviour; owner may want a decrease to cancel pending increases).
- **Known limitations:** every account and the platform start halted (0001, 0002), so the first configuration of a new account (always an increase) can be approved only after the platform owner clears both halts.
- **Outstanding dependencies:** Claude Web's second review, then the owner's "merge 197" (critical).
- **Next recommended task:** S3-05 (#51).

## 2026-12-10 Docs: backlog sync before batch 8 (Claude Code)
- **Objective:** bring BACKLOG.md and this register in line with the merges since batch 7 (owner's prompt, step 0).
- **Implementation completed:** BACKLOG rows set to DONE with PR and commit, each checked against `git log origin/main` (VERIFIED, all twelve matched the owner's list): S3-10 #189 `5e38cdb`, S4-02 #190 `86096c5`, TD-17 #194 `e20f186`, S4-07a #193 `732f5f0` (S4-07b open), S3-04 #195 `defdfbc`, TD-03 #169 `226ad02`, TD-10 #168 `8c83918`, TD-07 #173 `41c510d`, S2-13a #171 `b9026cb`, S2-14a #180 `8e40faf`, TD-02 #157 `8852eaf`, TD-12 #179 `2ba0107`. The "Now" section is one table (READY batch 8, IN REVIEW / ON HOLD, HELD, WAITING, BLOCKED, owner actions). S4-05's "Dependencies" section now matches its header (S4-04 is not a prerequisite). Status table above refreshed.
- **Not done (BLOCKED, owner's stop rule):** the TD-18, TD-19, TD-20 issues are not published. The dry run of `publish_phase_issues.sh 4` lists no TD spec (the script globs `S*.md` only) and would create `[S4-08] L3 kill switch: hold behind exchange stops and alert (ADR-007 amended, O4 = B)`, a duplicate of #66 under its refined title. TD-21 also waits for "merge 198". The specs' "GitHub" rows are unchanged.
- **Tests executed:** governance check (see the PR). No code.
- **Known limitations:** issue #65 is already CLOSED on GitHub, although S4-07b is open (owner to decide: reopen, or file S4-07b as its own issue). #50 and #191 were already closed by their merges.
- **Outstanding dependencies:** the owner's "merge N" (docs-only, not a governance document).
- **Next recommended task:** batch 8, Track A S4-03 and Track B the #197 corrections.

## 2026-12-09 #190 merged (S4-02); owner conditions A57 and A58 recorded (Claude Web)

- On the owner's conditional approval (A57) I verified in the code before merging: the `risk` compose service has no `ports` (reachable only on the internal compose network, to the containers on it), the service exposes only /health, /ready and POST /v1/approvals and contains no halt code, and `risk_app` can set but never clear a halt (database test). #190 merged as `86096c5`. TD-17 (#191) is a prerequisite of S4-03.
- #189 waits for its renumbering to 0012 and a green rerun (A58).

## 2026-12-09 Review of #189 (S3-10) and #190 (S4-02); TD-17 filed (Claude Web)

- #189 and #190: RECOMMEND, CI 11/11, both current with main 8df51d2, both add migration 0011. Merge #190 first; #189 is then renumbered to 0012 by Claude Code.
- Finding: the risk service takes `account_id` from the request body and has no caller authentication; harmless while it refuses everything, required before S4-03 can approve: TD-17 (#191), a prerequisite of S4-03. Note for later: the same `request_id` with a different body returns the first decision (TD-17 requirement 5).
- S3-10: the four Checkov skips are accepted for a never-applied module; revisit access logging and KMS before any `terraform apply`. `api_app` can SELECT the research catalog, so S3-11 pages must stay owner-only.
- Compose now requires `RISK_DB_PASSWORD` in `infra/compose/.env` (any compose command fails without it once #190 is merged).

## 2026-12-09 Merges of #179, #186, #180, #178, #187; TD-14 decision; TD-16 filed (Claude Web)

- Merged on the owner's "merge N": #179 `2ba0107` (TD-12), #186 `0dd5f6d` (TD-13), #180 `8e40faf` (S2-14a, migration 0010), #178 `3d842c4` (TD-11), #187 `f66c7f9` (TD-14, npm removal only). Each had main merged in and CI 11/11 on the head before merge. After TD-13 merged, #178's display-only guard (which fails on any new file naming the price stream) flagged `market/sources.py`, which names the endpoints in a docstring only; the guard's allow-list got that one entry and CI went green.
- Owner decisions: websockets 17.4 in the API package (A54); TD-13 and TD-14 as separate PRs from main (A55); the 12 Debian image findings wait for rebuilt official images (A56): no `.trivyignore`, no apt pins, findings stay visible, a follow-up PR (TD-16, #188) bumps the digests and re-runs Trivy; S2-11 stays incomplete until they are resolved.
- Verified: pinned `python:3.12.16-slim-trixie` (`5b5fe805`) and `node:22.23.5-trixie-slim` (`f0960f8d`) are still the registry's newest official builds on 9 Dec.
- Held: #170 (owner's screenshots), #181 (after #170, TD-16).

## 2026-12-08 Review of PRs #178 to #181; TD-13, TD-14, TD-15 filed (Claude Web)

- PRs: #178 TD-11 (recommend, after the dependency decision), #179 TD-12 (recommend), #180 S2-14a (recommend, one small fix: no HTTP redirects on the key check), #181 S2-11 (CI design sound; blocked: needs TD-13, TD-14 and S2-10 #170 merged first). Record: /mnt/project-files/reviews/2026-12-08-pr178-pr181-review.md.
- Finding: the price relay writes `source: "public"`, which the API's label set and the dashboard do not know, and `GET /api/v1/prices` labels everything `live` (TD-13, #182). Trivy findings become TD-14 (#183). LOW follow-ups: TD-15 (#184).
- Tests executed: governance_check (see PR). Nothing merged by this entry.

## 2026-12-08 TD-11 (#175): live-price WebSocket through the web server (Claude Code)
- **Objective:** let `WS /api/v1/ws/prices` work from the browser through the dashboard's web server (option A, no new package).
- **Implementation completed:** `web/ws-proxy.mjs`: the TD-03 preload hands every upgrade to it instead of Next.js. Exactly one path is proxied to `API_ORIGIN`; other upgrades get 404. Allow-listed headers, a 10 s upgrade timeout, no half-open sockets, nothing logged. `web/Dockerfile` ships the module and sets the runtime `API_ORIGIN`. The CI check of the built server now opens a WebSocket through it.
- **Files changed:** `web/ws-proxy.mjs`, `web/ws-proxy.d.mts`, `web/forwarded-for.mjs`, `web/forwarded-for.d.mts`, `web/src/server/ws-proxy.test.ts`, `web/scripts/check-forwarded-headers.mjs`, `web/Dockerfile`, `docs/security/THREAT_MODEL.md`, this register.
- **Tests executed:** `pnpm --dir web lint`, `typecheck`, `test`; `pnpm --filter web build`; `node web/scripts/check-forwarded-headers.mjs`.
- **Results:** VERIFIED: lint clean; typecheck clean; 107 web tests passed (23 new for the proxy); the built-server check passed (101 and an echoed frame through the preload, the real peer as `X-Forwarded-For`, the cookie and Origin unchanged; another path 404, never reaching the upstream).
- **Security findings:** VERIFIED on the built server: Next.js 16.5.1 as shipped **does** forward WebSocket upgrades, for every `/api/*` path. The proxy narrows this to the one path.
- **Known limitations:** BLOCKED, OWNER DECISION REQUIRED. The 404 seen with S2-10 does not come from Next.js. The API image has no WebSocket library (VERIFIED: `websockets` and `wsproto` are missing in `tradeplat-api:local`; `uv export --package tradeapi` lists only `uvicorn`), so uvicorn treats the upgrade as plain HTTP and Starlette answers 404. `websockets` 17.4 is in `uv.lock` and the tooling inventory for S1-09 only. Pushed prices in compose need it added to `api/pyproject.toml`, a dependency change for `tradeapi` that the ticket does not cover ("New dependencies: None"). The Overview check also needs S2-10 (#170).
- **Outstanding dependencies:** the owner's decision on adding `websockets` to `tradeapi`; S2-10 for the end-to-end Overview check.
- **Next recommended task:** TD-12 (#176).
- **Review fixes, 9 Dec 2026 (owner, 8 Dec 20:47 and 20:48 UTC):** `websockets>=17.4` added to `tradeapi` (owner-approved; lock metadata only, 17.4 unchanged; `pip-audit` on the API requirements: "No known vulnerabilities found"). CI `stack` step: the built API image answers an upgrade of `/api/v1/ws/prices` without a session with 403, not 404. Proxy tests: API restart (502 while down, piped again once back) and 40 reconnects without leaked sockets (30 proxy tests). `api/tests/test_price_stream_display_only.py`: only the relay and the two market endpoints touch the price stream; strategy, guard, `tradecore` and backtest code cannot import it. Comments that said Next.js answers upgrades with 404 corrected. The Overview's stale and unavailable labels are S2-10's (#170, `view.test.ts`, `data.test.ts`); the browser check is S2-11's e2e.

## 2026-12-08 S2-14a (#111): per-account exchange keys, testnet only (Claude Code)
- **Objective:** let each account owner store their own Binance Spot Testnet key, checked for permissions, sealed for that account only and never shown again (A46, A48).
- **Implementation completed:** migration 0010 (`exchange_keys`, `exchange_key_submissions`, owner-only functions, erasure extension); `api/src/tradeapi/keys/` (`seal`, `check`, `store`, `routes`, `execution`); `GET`, `PUT` and `DELETE /api/v1/accounts/{account_id}/exchange-key`; step-up actions `account.exchange_key.put` and `.delete`; four `account.exchange_key.*` audit actions; OpenAPI and web types regenerated.
- **Files changed:** the above, `api/src/tradeapi/app.py`, `owner/stepup.py`, `admin/store.py`, `api/openapi.json`, `web/src/api/schema.ts`; tests `api/tests/keys/`, `db/tests/test_exchange_keys.py`, `db/tests/test_isolation.py`, `db/tests/test_migrations.py`, `api/tests/rbac/test_startup_check.py`; `docs/security/SECRETS_MANAGEMENT.md`, `THREAT_MODEL.md`, this register.
- **Tests executed:** ruff, mypy; `pytest api/tests`, `pytest db/tests` with TimescaleDB and Redis (throwaway local containers).
- **Results:** see the PR (local and CI).
- **Security findings:** step-up payload hashes are stored and audited, so the PUT's step-up binds the account and the API key's last 4 characters, never the secret or a digest of the key (a first version bound the key's SHA-256; CodeQL flagged it as weak hashing of sensitive data, and the design was changed rather than the alert dismissed). The testnet's account endpoint cannot report transfer, futures or options; the checker refuses any permission-list entry other than `SPOT`.
- **Known limitations:** NOT VERIFIED against the real testnet (no key; CO-3 is blocked): whether a real testnet key reports `canWithdraw: false`. If it reports true, every testnet key is refused (fail closed) and the rule needs the owner's decision. The screen is S2-14b.
- **Outstanding dependencies:** the owner's merge; a real testnet key on the owner's machine for the live check (CO-3).
- **Next recommended task:** S2-11 (#45), stacked on S2-10 (#170).
- **Review fix, 9 Dec 2026 (owner, 8 Dec 20:48 UTC):** the key check no longer follows HTTP redirects (`NO_REDIRECTS` opener; `urlopen` followed them and, VERIFIED with a one-off script, sent the `X-MBX-APIKEY` header to the redirect target). `api/tests/test_keys_redirects.py`: 301, 302, 303, 307 and 308 to an external host, the production Binance host and a plain-http testnet URL each make no second request, report the key unreachable, and leave the key, secret, signature and redirect URL out of the result and the logs (16 passed). The step-up payload and the submission-count order are unchanged (the latter is TD-15).

## 2026-12-08 TD-12 (#176): login hardening follow-ups (Claude Code)
- **Objective:** close the three LOW findings from the TD-03 and S2-13a review without weakening A49 or A50.
- **Implementation completed:** (1) IPv6 clients count as their /64 for the per-address limit and the pair (`client_ip.bucket`); IPv4 exact. (2) The fifth wrong TOTP code from the session's own pair ends a `pending_totp` session; the next request answers as an expired session. Counted from `login_attempts`, no migration. (3) `auth.login.throttled` and `auth.invitation.refused` rows capped at one per (scope, subject) per 15 minutes, with a `suppressed` count in the next row (`auth/audit_cap.py`, Redis, per-process subject tags).
- **Files changed:** `api/src/tradeapi/client_ip.py`, `auth/routes.py`, `auth/throttle.py`, `auth/audit_cap.py` (new), `admin/routes.py`, `owner/routes.py`; tests `auth/test_login_hardening.py` (new), `auth/test_audit_cap.py` (new), `test_client_ip.py`, and two existing tests (`auth/test_flow.py`, `admin/test_invitations.py`); `docs/security/SECURITY_CONTROLS.md`, this register.
- **Tests executed:** `uv run ruff check .`, `ruff format --check .`, `mypy`; `pytest api/tests --cov=tradeapi` and `pytest db/tests` with TimescaleDB 2.32.2-pg16 and Redis 8.12.0 (throwaway local containers).
- **Results:** see the PR (local and CI).
- **Security findings:** a cap keyed by refusal reason would let the timing of the audit write reveal the reason (A50), so invitation refusals share one scope per address.
- **Known limitations:** OWNER DECISION REQUIRED. The ticket asks for the existing suites to pass unchanged, but item 3 by definition writes one throttled row where `test_flow.py` expected two. That assertion and two invitation tests (several refusal rows from one address in one window) are changed, each with a comment saying why; their intent is kept.
- **Outstanding dependencies:** none.
- **Next recommended task:** TD-02 (#113).

## 2026-12-09 TD-14 (#183): image vulnerabilities found by Trivy (Claude Code)
- **Objective:** remove the fixable CRITICAL and HIGH findings S2-11's `images` job reported (api 7, web 40) without suppression (A43).
- **Implementation completed:** the web image's runtime stage removes npm, npx and corepack and their bundled dependencies (the build stage keeps them for pnpm). The CI `stack` job builds the dashboard image, fails if npm, npx or corepack is present, and checks `/login` answers 200.
- **Files changed:** `web/Dockerfile`, `.github/workflows/ci.yml`, `docs/tooling-inventory.md`, `docs/security/SECURITY_CONTROLS.md`, this register.
- **Tests executed:** the removal on the pinned base image (`node v22.23.5 runs without npm`); digests of the official images on the registry (`docker buildx imagetools inspect`).
- **Results:** VERIFIED: the pinned base digests are already the newest builds (`python:3.12-slim-trixie` and `node:22-trixie-slim` resolve to them). So the digest move cannot clear the Debian findings.
- **Security findings:** BLOCKED, OWNER DECISION REQUIRED. 12 Debian findings remain (`openssl`, `libssl3t64` and `openssl-provider-legacy` 3.5.9-1~deb13u1, fixed in 3.5.10-1~deb13u1; `libzstd1` 1.5.7+dfsg-1, fixed in +deb13u1): 7 in the api image, 5 in the web image. Choices: wait for the official images to be rebuilt; install those exact fixed versions by pin in both Dockerfiles (not `apt-get upgrade`); or a dated `.trivyignore` exception.
- **Known limitations:** the before/after Trivy count needs S2-11's `images` job (#181) or a local scan; the web image is not built on this machine (memory).
- **Outstanding dependencies:** the owner's decision on the Debian findings; "merge N".
- **Next recommended task:** the owner's decisions, then #181.

## 2026-12-09 TD-13 (#182): price endpoints keep the stored source label (Claude Code)
- **Objective:** A40: a price shown on the dashboard carries the label of the message it came from, on `GET /api/v1/prices` and `WS /api/v1/ws/prices` alike.
- **Implementation completed:** `api/src/tradeapi/market/sources.py`: one table, `public` (the relay) to `live`; `live`, `testnet`, `simulated` pass through; anything else or missing to `unavailable` with the fixed reason "price source not recognised". `annotate` (the socket) applies it and sends an unknown source as that pair's `unavailable` status; the endpoint uses the message's label instead of the hard-coded `live`. The relay is unchanged.
- **Files changed:** `api/src/tradeapi/market/{sources,ws,routes}.py`, `api/tests/test_price_source_labels.py` (new), `api/tests/test_market_ws_unit.py` (one assertion that expected `public` to pass through), this register.
- **Tests executed:** ruff, mypy; `pytest` (default suite, no services).
- **Results:** VERIFIED: the new tests could not even be collected on `main` (no mapping module), and #181's e2e run showed the endpoint answering LIVE for a simulated price; with the change, 2,012 passed, 22 skipped. `api/openapi.json` unchanged.
- **Security findings:** none. No limit or risk code touched.
- **Known limitations:** the Overview's browser check is S2-11's e2e job (#181), after #170, TD-13 and TD-14 merge.
- **Outstanding dependencies:** the owner's "merge N".
- **Next recommended task:** TD-14 (#183).

## 2026-12-09 S3-10 (#56): research store, local and S3 backends, PostgreSQL catalog (Claude Code)
- **Objective:** a private, integrity-checked home for research output outside the public repository (A42, A32).
- **Implementation completed:** `backtest.store`: `put(kind, data)` returns a manifest (SHA-256 address, kind, size, UTC time, inputs hash, code commit) and `get(sha)` verifies the hash on every read. Local backend (atomic writes) and S3 backend (`ChecksumSHA256`, SSE-S3; no fallback). `RESEARCH_STORE` has no default, and a path inside the repository is refused. Catalog: migration **0012** (renumbered from 0011 after S4-02 merged) (`research_artifacts`, `research_runs`, append-only trigger, NOLOGIN `research_app` with INSERT and SELECT, `api_app` SELECT; platform-level data, so no RLS); `store_and_record` reports an orphan object if the catalog insert fails. Terraform module `infra/terraform/modules/research-store` (Block Public Access, ownership enforced, versioning, SSE-S3, TLS-only policy, abort-incomplete-uploads lifecycle), validated and scanned in CI, never applied. Governance rule: no tracked `results/`, `models/` or `*.params.json`.
- **Files changed:** `backtest/src/backtest/store/`, `backtest/tests/test_store*.py`, `backtest/pyproject.toml`, `uv.lock`, `pyproject.toml` (mypy override for boto3 and botocore), `db/migrations/versions/0012_research_store.py`, `db/tests/test_migrations.py`, `infra/terraform/modules/research-store/`, `.github/workflows/ci.yml`, `.github/scripts/governance_check.py`, `engine/tests/test_governance_check.py`, `.gitignore`, `docs/security/SECRETS_MANAGEMENT.md`, `docs/development/DEVELOPMENT_SETUP.md`, `docs/tooling-inventory.md`, this register.
- **Tests executed:** ruff, mypy, nofloat, bandit, `pip-audit --strict` (backtest requirements), the default test suite; database, Terraform and Checkov in CI only.
- **Results:** see the PR. Local Docker did not respond (`docker info` hung), so no local database, Terraform or Checkov run; those are NOT VERIFIED locally and rely on CI.
- **Security findings:** none. Four Checkov checks are skipped inline with written reasons (access logging, cross-region replication, KMS instead of SSE-S3, event notifications): owner review items.
- **Known limitations:** the bucket does not exist (spend approval needed); the local store is a single copy the owner backs up.
- **Outstanding dependencies:** the owner's "merge N".
- **Next recommended task:** S4-02 (#60).

## 2026-12-09 S4-02 (#60): risk service skeleton, refuse-all, risk_app and risk_approvals (Claude Code)
- **Objective:** a separate risk service (ADR-003) with a versioned approval contract, persisted decisions and a fail-closed path everywhere, before any real check exists.
- **Implementation completed:** workspace member `risk` (package `riskengine`, the approved API stack only). Contract v1 (`account_id`, Decimal strings; floats, unknown symbols, sell side and naive times refused). `POST /v1/approvals` refuses everything (`not_implemented`); invalid bodies and pipeline errors are refusals; an unrecordable decision answers 503 with a refusal body. Decisions are recorded in `risk_approvals`, and a repeated request returns its first decision. `/health`, `/ready`, a latency histogram. Migration **0011** (`risk_app`, `risk_approvals` with FORCE RLS). `db.roles provision-risk-login` (`risk_login`). Dockerfile and compose service (internal network, no port). CI: a `riskengine` coverage gate of 80% with the database, nofloat over `risk/src`, and a stack step that provisions the role, starts the service and checks one recorded refusal.
- **Files changed:** `risk/`, `pyproject.toml`, `uv.lock`, `db/migrations/versions/0011_risk_service.py`, `db/roles.py`, `db/tests/{test_risk_service,test_roles,test_isolation,test_migrations}.py`, `api/Dockerfile` (copies the new workspace member), `infra/compose/{compose.yaml,.env.example}`, `.github/workflows/ci.yml`, `docs/architecture/{RISK_ENGINE_ARCHITECTURE,DATABASE_ARCHITECTURE}.md`, `docs/operations/RUNBOOK.md`, `docs/development/DEVELOPMENT_SETUP.md`, this register.
- **Tests executed:** ruff, mypy, `pytest risk/tests` and `db/tests/test_roles.py` without a database; database tests, images and the stack in CI only (local Docker did not respond).
- **Results:** see the PR.
- **Security findings:** none. `risk_app` has no grant on money, people or keys and cannot clear a halt (tested).
- **Known limitations:** migration 0011 is also used by S3-10 (#189); whichever merges second is renumbered to 0012. A local `infra/compose/.env` now needs `RISK_DB_PASSWORD`.
- **Outstanding dependencies:** the owner's "merge N".
- **Next recommended task:** S3-04 (#50), stacked on S3-10.

## 2026-12-08 O4 resolved (A53); S4-08 and S4-15 refined (Claude Web)

- Owner chose option B (hold behind exchange stops and alert; no automatic forced market sell) with ten requirements; recorded as A53.
- S4-08 rewritten: no automatic sell of any kind (the ADR-007 ladder cancels the stop first, so it is dropped from the automatic path); owner Flatten with step-up is the only forced exit, testnet only. ADR-007 amendment is Provisional until the owner approves it. S4-15 pass criteria updated.
- Tests executed: governance_check (see PR). Still held: S4-04, S4-06, S4-09 (exposure-cap card open), S4-12 to S4-14.

## 2026-12-08 Fifth batch refined: TD-11, TD-12, TD-02, S2-14a, S2-13b (Claude Web)

- Objective: refine every ticket whose decisions are settled (docs only, no code).
- Completed: TD-11 (#175) option A; TD-12 (#176, new: IPv6 /64, pending-TOTP revoke, audit-row rate limit); TD-02 (#113) ready for the batch; S2-14 split into S2-14a (API, database, sealing under the TD-07 data key, testnet only, A46) and S2-14b (screen); S2-13b (screens, with the erase-user action) specified. Issue bodies synced.
- Files changed: the five ticket files under docs/roadmap/issues/phase-02/, docs/roadmap/BACKLOG.md, this register.
- Tests executed: `python .github/scripts/governance_check.py`: 0 problems (VERIFIED).
- Security findings: none new. Limitations: S4-04 and S4-08 still wait for the owner's cards.
- Next: the owner names the batch in the Claude Code prompt; every PR waits for "merge N" (A47).

## 2026-12-07 Ticket states after the second batch's merges; review of PRs #148 and #149 (Claude Web)
- **Objective:** Record the merged tickets as DONE and review the two open tests-only PRs.
- **Implementation completed:** S2-05 (#145, `399f644`), S4-01 (#151, `399e6ef`), TD-05 (#150, `6785d4b`) and TD-09 (#147, `59ec1a5`) marked DONE in BACKLOG and their ticket files; S2-06's stale READY state corrected to DONE; TD-08 and TD-01 shown IN REVIEW. ADR-011 and A41 stay **Provisional** (VERIFIED: decision register row A41 and ADR-011 status line unchanged).
- **Files changed:** `docs/roadmap/BACKLOG.md`, five ticket files, this register.
- **Tests executed:** documentation only; CI `governance-checks`.
- **Results:** see the PR checks.
- **Security findings:** none new.
- **Known limitations:** none.
- **Outstanding dependencies:** PRs #148 (TD-08) and #149 (TD-01): review verdicts are in the project thread; S2-07 (#41) and S3-02 (#48) need READY before S2-08, S2-09 and S3-03 can start (OWNER DECISION REQUIRED or Claude Web).
- **Next recommended task:** merge #148, fix and merge #149, then the owner's choice on S2-07 and S3-02.

## 2026-12-07 Second batch refined: TD-09, TD-08, S2-08, S2-09, TD-01, TD-05, S3-03, S4-01 (Claude Web)
- **Objective:** Prepare the next A38 batch while the first one (S2-05, TD-06, S2-07, TD-02, TD-04, S3-02) runs, choosing tickets that do not depend on unmerged PRs where possible.
- **Implementation completed:** Ticket control sections for S2-08 (#42), S2-09 (#43; the owner approved the web packages on 7 Dec 2026, 17:37 UTC), TD-01 (#58), TD-05 (#135), S3-03 (#49), S4-01 (#59); new ticket files TD-08 (#141) and TD-09 (#142). Corrections found against the code: S2-08's `source:"dry-run"` replaced by `simulated` (A40 labels); the single dry-run bot is bound to at most one account by a setting, every other account gets `unavailable` with numbers `null`; Freqtrade JSON parsed with `parse_float=Decimal`; the stale-`openapi.json` check runs as a pytest test so S2-08 needs no workflow change. TD-08: `api_app` has no SELECT on `capital_ledger`, so the probes assert permission denied and a `trading_app` database test proves per-account isolation. TD-05 reuses `coverage==7.18.0` from `uv.lock`, installed hash-pinned only in the test container. S3-03 commits only the public fee table; calibration output stays in a git-ignored `backtest/.private/` until S3-10 (A32). S4-01 takes the next free decision number after A39/A40.
- **Files changed:** the ticket files above, `docs/roadmap/BACKLOG.md`, this register.
- **Tests executed:** documentation only; `python .github/scripts/governance_check.py`.
- **Results:** eight tickets REFINED; none marked READY here (the owner names them in the Claude Code prompt).
- **Security findings:** none new.
- **Known limitations:** The owner approved next, react, react-dom, typescript, eslint, eslint-config-next, vitest and openapi-typescript for S2-09 (7 Dec 2026, 17:37 UTC); exact versions go to the owner at merge. S2-08 and S3-03 depend on S2-07 and S3-02 from the running batch (stack if unmerged). TD-03, TD-07 (O22), S2-13 and S3-10 (storage decision) are not in this batch.
- **Outstanding dependencies:** none beyond the running batch.
- **Next recommended task:** finish the first batch, then this one in BACKLOG order.

## 2026-12-07 Next batch refined: S2-07, TD-02, TD-06, TD-04, S3-02; owner's real-data rule in dashboard tickets (Claude Web)
- **Objective:** Bring the next A38 batch candidates to the full ticket standard, and carry the owner's rule of 7 Dec 2026, 15:22 UTC (dashboard metrics come from actual backend interfaces; no fabricated or demo values shown as live account data) into every dashboard ticket.
- **Implementation completed:** Ticket control sections for S2-07 (#41), TD-02 (#113), TD-04 (#134), S3-02 (#48); new ticket file TD-06 (#139). S2-07 corrected to serve BNB/USDT (A30, ADR-013; the spec still said BTC and ETH only). S3-04 prerequisite: refuse S3-02's `NoCost` placeholder. Real-data rule added to the acceptance criteria and security text of S2-05b, S2-08, S2-09, S2-10, S2-11, S2-13 and S3-11.
- **Files changed:** the ticket files above, `docs/roadmap/BACKLOG.md`, this register.
- **Tests executed:** documentation only; `python .github/scripts/governance_check.py`.
- **Results:** five tickets REFINED; none marked READY (Claude Web does that).
- **Security findings:** none new. Noted: Binance spot `@bookTicker` has no event time, so S2-07 staleness uses the miniTicker time (to verify against a fixture).
- **Known limitations:** the owner's real-data rule and the S2-05 decision (A39) still need decision-register rows (governance; proposed for the S2-05 implementation PR, which the owner merges). S4-01 (ADR-011) not refined here.
- **Outstanding dependencies:** Claude Web marks READY.
- **Next recommended task:** S2-05 (#39), then the batch in the order in BACKLOG.

## 2026-12-07 S2-05 refined after the owner's decision; S2-05b split out (Claude Web)
- **Objective:** Bring S2-05 (#39) to the full ticket standard after the owner's decision of 7 Dec 2026, 15:15 UTC (`py_webauthn` approved; two physical keys not a blocker; several keys per user; simulated credentials in tests; physical-key verification before production deployment; no private key material on the server).
- **Implementation completed:** Ticket control section in the S2-05 file (owner decision, split, migration `0006_webauthn_stepup`, dependency, decisions, contracts, failure modes, increments, tests, commands, evidence, physical-key item, rollback). New S2-05b SPEC for the `web/` screens and the Playwright virtual-authenticator test. `webauthn` 3.0.1 recorded as approved in the tooling inventory. Physical-key verification added to the S6-02 prerequisites. S2-04 and S2-06 marked DONE (PRs #137, #138).
- **Files changed:** `docs/roadmap/issues/phase-02/S2-05-owner-step-up.md`, new `docs/roadmap/issues/phase-02/S2-05b-step-up-web-ui.md`, `docs/roadmap/issues/phase-06/S6-02-platform-deployment.md`, `docs/tooling-inventory.md`, `docs/roadmap/BACKLOG.md`, this register.
- **Tests executed:** documentation only; `python .github/scripts/governance_check.py` (0 problems). Code facts VERIFIED against `main` at `813c498`; the `webauthn` version and licence VERIFIED on PyPI on 7 Dec 2026.
- **Results:** S2-05 REFINED (not READY; Claude Web marks it).
- **Security findings:** `webauthn_credentials` has no row-level security and `api_app` can read every user's rows (since 0003); S2-05 adds forced RLS (in scope). Attestation `none` is a documented limit.
- **Known limitations:** the decision-register entry for the owner's decision (A39) goes in a separate governance PR that the owner merges.
- **Outstanding dependencies:** the owner's merge of the A39 PR (not a blocker for READY: the owner's written decision stands).
- **Next recommended task:** S2-05 once READY.

## 2026-12-07 S2-04 and S2-06 refined; follow-ups TD-04 (#134) and TD-05 (#135) filed (Claude Web)
- **Objective:** Bring S2-04 (#38) and S2-06 (#40) to the full ticket standard (EXECUTION_PROTOCOL section 6) so Claude Web can mark them READY after the A38 PR (#132) merges, and record the two follow-ups from the independent review of PR #133 (#122).
- **Implementation completed:** Ticket control sections added to both ticket files (branch, owner approvals, files as hypotheses, facts from the code, decisions, contracts, failure modes, increments, compatibility, test commands, evidence, rollback). S2-04: six principals x own/other account replace the four-role list; the `users` lookup review note is in scope as migration `0004_users_lookup` (revoke `SELECT ON users FROM api_app`; `auth_user_by_email`, `auth_user_by_id` SECURITY DEFINER). S2-06: migration renumbered from the taken 0003 to `0005_audit_hash_chain` (planned; next free at implementation), chain sequence and head table, backfill of existing rows plus a genesis row, FK and session-match rule for `actor_user_id` (review note on #40). New ticket files TD-04 (exit-path overrides, before the first concrete strategy) and TD-05 (CI coverage for `base.py`). S2-05 untouched.
- **Files changed:** `docs/roadmap/issues/phase-02/S2-04-rbac.md`, `docs/roadmap/issues/phase-02/S2-06-audit-hash-chain.md`, `docs/roadmap/issues/phase-03/TD-04-strategy-exit-overrides.md`, `docs/roadmap/issues/phase-03/TD-05-strategy-base-ci-coverage.md`, `docs/roadmap/BACKLOG.md`, this register.
- **Tests executed:** documentation only; `python .github/scripts/governance_check.py` (see the PR). Facts in the tickets VERIFIED against `main` at `64f48d5` and the Freqtrade 2026.11 wheel source.
- **Results:** both tickets REFINED, then marked READY by Claude Web as an A38 batch after PR #132 merged (`15a9818`). Issue bodies #38 and #40 synced; #134 and #135 created (no duplicates found by search).
- **Security findings:** none new; TD-04 records a MEDIUM pre-existing exit-path gap (not exploitable while no concrete strategy exists).
- **Known limitations:** S2-05 (#39) still needs owner input (py_webauthn approval, hardware keys, split because `web/` does not exist). Migration numbers may shift if tickets merge in another order.
- **Outstanding dependencies:** none for READY; each implementation PR is critical and needs the owner's merge.
- **Next recommended task:** S2-04 once READY.

## 2026-12-07 A38 recorded: READY batches; tracker restructured (issue #131)
- **Objective:** Record the owner's A38 and restructure this register's status into Overall, Backend, Frontend, Security and infrastructure, and Blockers (the owner's Step 3).
- **Implementation completed:** A38 in the decision register. The replaced "stop after each ticket" rule is the one recorded in A34 (Decision 2); the owner's message calls it A35's, and the PR names this. The same A38 text is added to CLAUDE.md (start-of-session READY rule; merging rule, including the docs-only alternative in gate 1), GIT_WORKFLOW section 3 and EXECUTION_PROTOCOL (track rule, review step 5). BACKLOG records the owner's batch and that S2-04, S2-05 and S2-06 are SPECs. This register's status is now in five sections.
- **Files:** docs/decision-register.md, CLAUDE.md, docs/development/GIT_WORKFLOW.md, docs/EXECUTION_PROTOCOL.md, docs/roadmap/BACKLOG.md, this register.
- **Tests executed:** `python .github/scripts/governance_check.py`: 0 problems (VERIFIED, local). Documentation only.
- **Results:** CI on this PR: recorded in the PR.
- **Security findings:** none.
- **Known limitations:** the docs-only alternative in gate 1 never covers governance documents, which stay critical (#125). Built through the GitHub API (git transport broken locally).
- **Outstanding dependencies:** the owner's merge (governance).
- **Next recommended task:** #122 (first ticket of the batch).

## 2026-12-07 S2-03 close-out and review follow-ups (#37, #115; TD-03 #127; notes on #38 and #40)
- **Objective:** Close S2-03 with evidence and record the review follow-ups as tickets or issue notes.
- **Implementation completed:**
  - **#37 and #115:** confirmed on `main` (PR #120, `f6b8ec2`). Both had closed automatically on merge. Before adding the closing comments with evidence, I checked that every acceptance criterion in the S2-03 ticket has evidence: 10 criteria, 13 named tests, all present in the merged code; CI run 47809743337 on `054d769` passed; the owner's local verification passed on 7 Dec.
  - **TD-03 (#127, MEDIUM, Phase 2 milestone):** trusted-proxy client IP and a per-email rate limit for `/api/v1/auth`. Full ticket file `docs/roadmap/issues/phase-02/TD-03-trusted-proxy-client-ip.md`; BACKLOG row added; ordered before S6-02. No duplicate existed.
  - **#40 (S2-06), LOW, comment:** `record_auth_event` accepts any `actor_user_id`; the hash chain plus a check must cover it. Confirmed in migration 0003.
  - **#38 (S2-04), LOW, comment:** `users` has no RLS and `api_app` keeps `SELECT`, so it can list users and read every password hash; proposed narrow SECURITY DEFINER lookups or RLS. Confirmed in migrations 0002 and 0003 and in `test_trading_app_is_scoped_by_rls`.
  - **S2-03 ticket:** the "No secret appears in captured logs" row is now VERIFIED with the CI run; close-out and follow-up notes added.
- **Files:** docs/roadmap/issues/phase-02/TD-03-trusted-proxy-client-ip.md (new), docs/roadmap/issues/phase-02/S2-03-password-totp-login.md, docs/roadmap/BACKLOG.md, this register.
- **Tests executed:** `python .github/scripts/governance_check.py`: 0 problems (VERIFIED, local, on a copy of `main` at `054d769`). Documentation and issues only.
- **Results:** CI on this PR: recorded in the PR.
- **Security findings:** TD-03 (MEDIUM, open; not exploitable while the API is local-only with no proxy). The two LOW notes are open on #40 and #38. No new code.
- **Known limitations:** built through the GitHub Git Data API, because git's HTTPS transport fails on this machine (see the #125 entry). PR #126 also adds an entry at the top of this register, so whichever PR merges second needs a small rebase.
- **Outstanding dependencies:** Claude Web's review (gate 1 under #125, applied here already as the stricter reading); the merge.
- **Next recommended task:** #122 when Claude Web marks it READY.

## 2026-12-07 A34 critical-change list widened; gate 1 needs Claude Web's recommendation (issue #125)
- **Objective:** The owner's governance follow-up to A34: widen the critical-change list and add Claude Web's merge recommendation to gate 1, with identical wording in all five places.
- **Implementation completed:**
  - Wording, identical in the decision register (as a note on A34), CLAUDE.md, GIT_WORKFLOW section 3, EXECUTION_PROTOCOL (review step 4) and the PR template:
    - **Gate 1** adds: "and Claude Web's review recommends the merge".
    - **Also critical:** governance documents (CLAUDE.md, decision register, constitution, EXECUTION_PROTOCOL, merge rules, PR template, ruleset files); position sizing, capital, ledger or any financial calculation; exchange integration, and strategy or ML code that feeds orders; any migration that changes RLS policies, grants or roles; new or upgraded dependencies.
  - Recorded as a note on A34, not a new decision: it only makes A34 stricter.
  - Stale lines tidied in the same paragraphs: A34's status is now "in effect since 7 Dec 2026, PR #124"; A23 is "amended by A34"; the "until the PR recording A34 is merged, A23 applies" clauses are removed.
- **Files:** docs/decision-register.md, CLAUDE.md, docs/development/GIT_WORKFLOW.md, docs/EXECUTION_PROTOCOL.md, .github/pull_request_template.md, this register.
- **Tests executed:** `python .github/scripts/governance_check.py`: 0 problems (VERIFIED, local, on a copy of `main` at `054d769`). Documentation only.
- **Results:** CI on this PR: recorded in the PR.
- **Security findings:** none. No workflow, permission or ruleset change.
- **Known limitations:** git's HTTPS transport failed on the owner's machine this session (ref listing works, pack download exits 128; a fresh clone fails too), so the branch was built through the GitHub API (Git Data API) from `main` at `054d769`.
- **Outstanding dependencies:** this edits governance documents, so it is critical under the new list. The owner merges ("merge N").
- **Next recommended task:** #122 when Claude Web marks it READY.

## 2026-12-07 A36 (real name, supersedes A31) and A37 (Phases 3 to 9 development authorised) recorded (issue #128)
- **Objective:** Record the owner's message of 7 Dec 2026, 11:43 UTC ("real name also I approve all phases of development since the project should be fully developed") as decisions, with the limits that phase approval does not lift.
- **Implementation completed:**
  - Decision register: A36 (owner's real name allowed in public documents; supersedes A31, which is marked superseded); A37 (development of Phases 3 to 9 authorised; READY still one per track by Claude Web; ticket prerequisites, gates and every live, money, spend, credential, testnet-order, risk-limit and scope approval unchanged); numbering note.
  - CLAUDE.md: owner naming now cites A36; "Current authorisation" rewritten for A37 with the full not-authorised list.
  - BACKLOG, COMPLETE_DEVELOPMENT_ROADMAP (status table, decisions table), phase files 3 to 9 (status lines), PHASE_01 and PHASE_03 (O15 no longer Open), THREAT_MODEL, PROJECT_MASTER_SPECIFICATION.
- **Files:** docs/decision-register.md, CLAUDE.md, docs/roadmap/BACKLOG.md, docs/roadmap/COMPLETE_DEVELOPMENT_ROADMAP.md, docs/roadmap/phases/PHASE_01, 03 to 09, docs/security/THREAT_MODEL.md, docs/project/PROJECT_MASTER_SPECIFICATION.md, this register.
- **Tests executed:** `python .github/scripts/governance_check.py`: checked 309 tracked files, 0 problems (VERIFIED, local, on `main` at `054d769` plus this change). Documentation only.
- **Results:** CI on this PR: recorded in the PR.
- **Security findings:** none. No workflow, permission or ruleset change. The owner's real name is not newly added to any file; A36 only allows it.
- **Known limitations:** `status:not-authorised` is still on the Phase 3 to 9 issues; it is removed after the owner merges this PR (removal does not make a ticket READY). Historical reports that call O15 Open are left unchanged as records. Phase 8 ticket rows keep "owner approval of Phase 8" as a dependency for their live steps (OWNER DECISION REQUIRED to confirm). PR #126 also edits CLAUDE.md, the decision register and this register; whichever merges second needs a rebase.
- **Outstanding dependencies:** critical (governance documents): the owner merges ("merge N").
- **Next recommended task:** #122 when Claude Web marks it READY.

## 2026-12-06 A34 (conditional self-merge) and A35 (#122 authorised) recorded; S3-01 DONE (issue #123)
- **Objective:** Record the owner's decisions of 6 Dec 2026 in writing (A34, A35, stop and report after each ticket) and bring BACKLOG and this register up to date with S3-01's merge.
- **Implementation completed:**
  - Decision register: A34 (amends A23) and A35 added; A23 marked as amended once A34's PR merges; numbering note for A33 (recorded by PR #120, merged 7 Dec as `f6b8ec2`).
  - CLAUDE.md: the merging rule now states A34's merge gate and the critical-change list; A23 applies until this PR merges.
  - The same rule restated consistently in GIT_WORKFLOW (section 3), EXECUTION_PROTOCOL (roles; review steps 4 and 5), the PR template ("Merge gate (A34)"), DEFINITION_OF_DONE, and a header note in MERGE_POLICY (the A22 draft stays a record).
  - BACKLOG: S3-01 DONE (#121); research track READY none (S3-02 next, set by Claude Web); #122 added to the Phase 2 table after S2-03, ordered before any entry or order path.
  - GitHub (6 Dec): `status:not-authorised` removed from #122, Phase 2 milestone set, its status line updated. Not READY.
- **Files:** docs/decision-register.md, CLAUDE.md, docs/development/GIT_WORKFLOW.md, docs/EXECUTION_PROTOCOL.md, .github/pull_request_template.md, docs/quality/DEFINITION_OF_DONE.md, docs/governance/MERGE_POLICY.md, docs/roadmap/BACKLOG.md, this register.
- **Tests executed:** `python .github/scripts/governance_check.py`: 0 problems (VERIFIED, local). Documentation only; no code changed.
- **Results:** CI on this PR: recorded in the PR.
- **Security findings:** none. No workflow, permission or branch-protection change.
- **Known limitations:** PR #120 merged first (7 Dec, `f6b8ec2`); main was merged into this branch and the decision register, BACKLOG and this register were reconciled (S2-03 DONE). The constitution's Amendment 1 (A22) is left as a historical record.
- **Outstanding dependencies:** the owner's merge (governance change; A23 applies to this PR).
- **Next recommended task:** the owner's review and "merge 120" for S2-03; then #122 when Claude Web marks it READY.

## 2026-12-05 S2-03 Password and TOTP login, lockout, rate limits, sessions (issue #37, resolves #115)
- **Objective:** Implement email, password (Argon2id) and TOTP login with lockout, per-IP rate limits, server-side sessions in `__Host-` cookies, CSRF, the owner bootstrap CLI, and migration 0003 (session lookup by hash, auth audit function, least-privilege grants).
- **Owner decisions this session:** carry the uncommitted dependency pins from `main` onto the branch; **A33**: TimescaleDB and Redis services for the `quality` job's API coverage step.
- **Implementation completed:**
  - `db/migrations/versions/0003_auth_hardening.py`: `session_by_hash` and `revoke_by_hash` policies (#115, no SECURITY DEFINER read path); `role_context` CHECK; `totp_secrets.last_used_step`; `record_auth_event` (SECURITY DEFINER, `auth.*` only, platform rows, fixed `search_path`, EXECUTE for `api_app` only); `api_app` narrowed to what S2-03 uses. Exact downgrade to 0002.
  - `api/src/tradeapi/auth/`: `passwords` (RFC 9106 low-memory Argon2id, dummy-hash verification for unknown emails), `totp` (RFC 6238, +/-1 step, replay refusal), `crypto` (AES-256-GCM with the user id as associated data; HMAC-SHA-256 for emails and IPs; token hashing), `lockout` (pure rule over the append-only log), `ratelimit` (Redis fixed window, fail closed), `csrf`, `audit`, `sessions`, `routes` (`/csrf`, `/login`, `/totp`, `/account`, `/context`, `/logout`).
  - `api/src/tradeapi/bootstrap_owner.py`: create, `--reset` (revokes sessions, clears failed logins), exit codes 2, 3, 4, 10 s connect timeout.
  - Settings `TOTP_KEK` and `AUTH_HMAC_KEY` (required, validated, never echoed); compose and `.env.example`; CI: `quality` services (A33), stack secrets and a bootstrap-and-login step (`.github/scripts/stack_auth_smoke.py`).
  - Coverage configuration: `concurrency = ["greenlet", "thread"]`, so lines after awaited SQLAlchemy queries are measured (without it they were all reported missed). No threshold changed.
- **Files:** the migration; `api/src/tradeapi/{app,errors,settings,bootstrap_owner}.py`; `api/src/tradeapi/auth/*`; `api/tests/conftest.py`, `api/tests/test_api_settings.py`, `api/tests/auth/*`; `db/tests/test_isolation.py`, `db/tests/test_migrations.py`; `api/pyproject.toml`, `uv.lock`, `pyproject.toml`; `infra/compose/compose.yaml`, `infra/compose/.env.example`; `.github/workflows/ci.yml`, `.github/scripts/stack_auth_smoke.py`; docs: SECURITY_CONTROLS (5.1), DEVELOPMENT_SETUP (3.2, 3.3), RUNBOOK (6.2), DATABASE_ARCHITECTURE, tooling inventory, TRACEABILITY (FR-01), BACKLOG, decision register (A33), the ticket, this register.
- **Tests executed (local, VERIFIED; TimescaleDB 2.32.2-pg16 and Redis 8.12.0-alpine, the CI images):**
  - `ruff check .`: all checks passed. `ruff format --check .`: 254 files already formatted. `mypy`: no issues in 82 source files.
  - `pytest --cov` without services: 1,362 passed, 5 skipped (the service-backed modules); tradecore coverage 99.09%.
  - `REQUIRE_DB=1 pytest api/tests --cov=tradeapi --cov-fail-under=90` with services: 210 passed; coverage 98.94%.
  - `REQUIRE_DB=1 pytest db/tests`: 154 passed (102 before this ticket). Also passes after the API suite in the same database (160 passed), after a fix to one helper.
  - `governance_check.py`: 0 problems. Bandit: 0 issues. pip-audit `--strict` on the locked requirements: no known vulnerabilities.
  - `pre-commit run --all-files`: every hook passed except `governance-check`, which could not start `python3` on this Windows machine (the Microsoft Store alias, exit 9009); the same script run directly reports 0 problems. Semgrep could not be installed locally (uv hardlinks fail in the OneDrive-synced profile); CI runs it.
  - CI, PR #120, first run (47522246092): `quality`, `database`, `stack`, `terraform` and CodeQL passed; `security` failed on Semgrep (below), so `governance-checks` failed. The rerun is recorded in the PR.
  - Stack rehearsal: bootstrap 0; csrf, login, totp, account, logout 200; the old cookie 401; no secret or email in the API log.
- **Results:** every acceptance criterion has a passing test (mapped in the ticket's evidence section). CI run [47690833540](https://github.com/Nicky123-sud/automated-crypto-trading-platform/actions/runs/47690833540) on `403922f` (after the rebase onto `d41dd48`, S3-01): all 9 checks green (VERIFIED). Semgrep ran in CI: passed.
- **Owner local verification (7 Dec 2026, VERIFIED):** bootstrap exit 0; login sets `__Host-session` (`Secure`, `HttpOnly`, `SameSite=Strict`, `Path=/`); `POST /auth/account` 200 (no `/me` exists in S2-03; nearest signed-in call); TOTP replay 401 with a fresh-code control 200; logout 200 and the old cookie 401; all six expected `auth.*` events written; no secret or email in the API log. Two earlier failed attempts were environmental (client timeout on a low-memory host; a mistyped hidden email), recorded in the ticket. The local volume was then reset and the local auth keys regenerated; the owner re-bootstraps with a fresh TOTP secret before further local use.
- **Security findings:** none open. Found and fixed during the work: (1) Semgrep `avoid-sqlalchemy-text`, 2 blocking, in `auth/sessions.py`: `text()` built by concatenating two constants. Not exploitable (constant text, bound parameters), fixed by using single literals, not suppressed. (2) The bootstrap CLI had no database connect timeout (a refused connection took 130 s on Windows).
- **Known limitations:**
  - Lockout is per email, so a distributed attacker can keep the owner locked; recovery is `bootstrap_owner --reset` (RUNBOOK 6.2).
  - Argon2 parameters are not upgraded on login (no UPDATE on `users`, by design).
  - `api_app` could set `sessions.revoked_at` back to NULL on a row it can see by hash; the API never does. A trigger forbidding it would be a small follow-up.
  - Async psycopg cannot run on Windows' default event loop, so the API must run in the Linux container (documented); the tests use a selector loop on Windows.
  - One Hypothesis property test (`test_arbitrary_input_never_raises`) has its per-example deadline disabled after a timing overrun on this memory-starved machine; all its assertions still run.
  - External security review (A7, O7) is still pending before any real capital.
- **Outstanding dependencies:** the detailed review (security) and the owner's explicit merge (critical change: auth). The owner's local bootstrap and login is done (7 Dec).
- **Next recommended task:** S2-04 (RBAC), after this merges and Claude Web marks it READY.

## 2026-12-05 S3-01 Strategy base class: signals only, ADR-009 guards (issue #47, research track)
- **Objective:** Provide the base every strategy inherits: strategies only emit signals and a stop; sizing and the risk callback are final and fail closed; forbidden overrides and imports are refused (ADR-003, ADR-009).
- **Implementation completed (the ticket's five increments, in order):**
  1. `engine/strategy/risk_client.py`: `EntryRequest`, `RiskDecision`, `RiskClient`, `RefuseAllRiskClient` (default outside backtesting), `BacktestRiskClient` (tradecore sizing at the `config/risk.toml` ceiling; approves only up to the sized quantity), `is_approved` (exact `RiskDecision` with `approved is True` only). Decimal only; no Freqtrade or pandas import.
  2. `engine/strategy/guards.py`: `check_strategy_class` (the ticket's eight callbacks, the base's internal helpers and cached state; the three flags; every class before the base in the MRO, mixins included) and `banned_imports` (AST; the ticket's modules and Freqtrade areas, plus `__import__` and `import_module`; `Trade` allowed only under `TYPE_CHECKING`).
  3. `engine/strategy/base.py` (`TradeSignalStrategy`): final `custom_stake_amount` (0 on any error), `confirm_trade_entry` (False on any error or non-approved result), `order_filled` (stores the approved stop), `custom_stoploss` (enforces it; -10% backstop). `NoSignalStrategy` moved onto the base. Compose: read-only mounts of `engine/strategy`, `tradecore` and `config/risk.toml`, `PYTHONPATH=/opt:/opt/tradecore`.
  4. `engine/strategy/container_tests/` (standard-library `unittest` in the pinned image): 28 tests, including real Freqtrade backtests on generated synthetic candles; one new CI `stack` step runs them.
  5. Docs: ADR-009 (two mitigations Done, with test names), RISK_ENGINE_ARCHITECTURE section 1, SYSTEM_ARCHITECTURE (engine component row), TRACEABILITY (FR-10), BACKLOG (IN REVIEW), the ticket, this register.
- **Files:** the above, plus `pyproject.toml` (mypy file list; coverage `omit` for the two image-only parts), `.pre-commit-config.yaml` and the CI `quality` no-float step (the two pure modules added), `infra/compose/compose.yaml`, `.github/workflows/ci.yml`.
- **Tests executed (local, VERIFIED):**
  - `uv sync --frozen`: checked 81 packages. `ruff check .`: all checks passed. `ruff format --check .`: 243 files already formatted. `mypy`: no issues in 65 source files.
  - `pytest -q engine/tests --cov=engine.strategy --cov-fail-under=95`: 172 passed; coverage 99.47% (`risk_client.py` 100%, `guards.py` 99%).
  - `python -m tradecore.nofloat libs/tradecore/src engine/strategy/risk_client.py engine/strategy/guards.py`: exit 0.
  - Container `unittest` in the pinned Freqtrade 2026.11 image: Ran 28 tests, OK. The main backtest: 11 trades, 8 closed at the approved 2% stop (none at the 10% backstop), worst risk at the stop including fees 0.495% of equity (ceiling 0.5%). No-stop, stop-above-entry, NaN-stop, raising-client and refuse-all backtests: 0 trades.
  - The dry-run bot started with the migrated `NoSignalStrategy` (strategy resolved, API server up, heartbeat, no errors).
  - Full suite `pytest --cov`: 1,399 passed, 3 skipped; tradecore coverage 99.09%.
  - `governance_check.py`: 0 problems. `pre-commit run --all-files`: every hook passed except `governance-check`, which cannot start `python3` on this Windows machine (Microsoft Store alias, exit 9009); the script run directly reports 0 problems.
- **Results:** every acceptance criterion has a passing test (mapped in the ticket's evidence section). CI (PR #121): run 47531060510 failed in `stack`: the six container backtests loaded markets from api.binance.com, which answers HTTP 451 to GitHub runners. Fixed in `4caf86b` (the tests take `ccxt_config` from the dry-run config, data-api.binance.vision); reproduced locally by blocking api.binance.com (6 errors before, 28 OK after). Run 47533120280 on `4caf86b`: all 9 checks pass; container step `Ran 28 tests`, OK.
- **Security findings:** none open. Found and fixed during the work, by tests written for them: a mixin listed before the base could have shadowed a final callback; a bare `import_module(...)` call escaped the import guard; a class attribute named like the base's cached client could have pre-empted client selection.
- **Known limitations:**
  - In-process guards are compensating controls: code that monkeypatches the class after import, or a deliberately malicious strategy, is not stopped by them. The independent control is the watchdog's approval-record check (S6-06), as ADR-003 states.
  - `BacktestRiskClient` uses generic 1e-8 precision and no exchange minimum until the realism layer (S3-02) supplies per-symbol rules; the fee assumption is the larger of 0.1% and any configured fee until the cost model (S3-03).
  - The stake requested is 0.9999 of the approved quantity, so Freqtrade's float round trip never exceeds it; positions are about 0.01% smaller than the ceiling allows.
  - Freqtrade's backtester sets `stoploss_on_exchange` to False by mutating the strategy's `order_types` in place; harmless (one mode per process), and the container test reads the declared value first.
  - The ticket's container test command used `/engine/strategy/...`; with the ticket's own `PYTHONPATH=/opt:/opt/tradecore`, the package must be mounted at `/opt/engine/strategy`, so the working command is `-s /opt/engine/strategy/container_tests -t /opt`. The verbatim command fails with "Start directory is not importable" (run and recorded).
  - External review (O7) is still pending for this code before any real capital.
- **Outstanding dependencies:** detailed review (trading engine) and the owner's merge.
- **Next recommended task:** S3-02 (realism layer) in the research track, after this merges and Claude Web marks it READY.

## 2026-12-05 A31, A32 recorded; S3-01 refined and READY in the research track (issue #47)
- **Objective:** Record the owner's answers to O15 and O16 (decision cards, 13:48 UTC) and open the A29 research track with its first ticket.
- **Implementation completed:** A31 (pseudonymise from now on): the owner's name removed from the four documents this PR edits (CLAUDE.md, EXECUTION_PROTOCOL.md, decision register A10, master specification); history not rewritten. A32 (framework public, strategies private; licence settled in the legal review O5). S3-01 refined to the full standard against `main` at `c641966` and the Freqtrade 2026.11 source (downloaded from PyPI and read, not run): pure Decimal risk-client and guard modules tested by `uv run pytest`, a thin Freqtrade adapter tested with standard-library `unittest` inside the pinned image (no new dependency), fail-closed `custom_stake_amount` (0) and `confirm_trade_entry` (False), a mandatory `stop_price` per entry enforced through `custom_stoploss`, and `RefuseAllRiskClient` as the default outside backtests. CLAUDE.md, EXECUTION_PROTOCOL and BACKLOG: one READY ticket per track; a session takes the one the owner names, else the Phase 2 track.
- **Files:** docs/roadmap/issues/phase-03/S3-01-strategy-base.md, docs/roadmap/BACKLOG.md, docs/decision-register.md, CLAUDE.md, docs/EXECUTION_PROTOCOL.md, docs/project/PROJECT_MASTER_SPECIFICATION.md, docs/reports/PROJECT_ALIGNMENT_REPORT_2026-12-05.md, this register.
- **Tests executed:** `governance_check.py`: see the PR. Documentation only.
- **Security findings:** None.
- **Known limitations:** Freqtrade facts in the ticket come from reading the 2026.11 source, not from running it; increment 4 (container tests) verifies them. GitHub issue #47 keeps its `status:not-authorised` label until this PR merges.
- **Outstanding dependencies:** The owner's merge makes S3-01 READY on `main`.
- **Next recommended task:** S3-01 (research track) or S2-03 (Phase 2 track), whichever the owner names.

## 2026-12-05 BNB/USDT added as a third pair (A30, ADR-013)
- **Objective:** Apply the owner's approval "Add also BNB" (5 Dec 2026, 12:20 UTC), which answers O23.
- **Implementation completed:** A30 recorded (amends A13); ADR-013 added. The guard now exports `APPROVED_PAIRS` (BTC/USDT, ETH/USDT, BNB/USDT); the downloader and recorder lists and the dry-run Freqtrade whitelist match it. CLAUDE.md, the master specification, the financial safety spec and the system architecture name three pairs.
- **Files:** engine/guard/validate_config.py, engine/downloader/__main__.py, engine/recorder/session.py, engine/config/config.dry-run.json, engine/tests/test_guard.py, engine/tests/test_recorder.py, docs/adr/ADR-013-bnb-usdt-third-pair.md (new), docs/adr/README.md, docs/decision-register.md, CLAUDE.md, docs/project/PROJECT_MASTER_SPECIFICATION.md, docs/architecture/FINANCIAL_SAFETY_SPEC.md, docs/architecture/SYSTEM_ARCHITECTURE.md, this register.
- **Tests executed (VERIFIED):** `uv run pytest -q`: 1,289 passed, 3 skipped (no database). New: BNB/USDT accepted; the four pair lists are identical; BNB/USDC, BNB/BTC, BNBUSDT and bnb/usdt refused; BNBUSDT maps to BNB/USDT. `ruff check .` and `ruff format --check .` clean; `mypy`: no issues in 59 files; the guard accepts the repository config; `governance_check.py`: 0 problems.
- **Security findings:** None. Dry-run stays enforced; no credentials; risk limits unchanged.
- **Known limitations:** No BNB data has been downloaded or recorded yet. An allowed pair is not a validated pair: BNB/USDT must pass G1/G2 on its own before it is traded.
- **Outstanding dependencies:** The owner's merge (risk-control-adjacent change: detailed review).
- **Next recommended task:** S2-03 (#37).

## 2026-12-05 Project alignment audit (owner's alignment directive, 5 Dec 2026)
- **Objective:** Audit the repository against the owner's final product (a fully autonomous spot-trading bot), classify every component, and name the continuation point. Documentation only; no code or decision changed.
- **Implementation completed:** [reports/PROJECT_ALIGNMENT_REPORT_2026-12-05.md](reports/PROJECT_ALIGNMENT_REPORT_2026-12-05.md) (11 sections). Owner decisions O23 (BNB/USDT) and O24 (Phase 3 research in parallel with Phase 2) added to the decision register and its queue as Open. docs/README.md points to the new report.
- **Files:** docs/reports/PROJECT_ALIGNMENT_REPORT_2026-12-05.md (new), docs/decision-register.md, docs/README.md, this register.
- **Tests executed (VERIFIED, audit environment, `main` at `c641966`):** `uv run pytest -q`: 1,282 passed, 3 skipped (no database). `tradecore` coverage 99% (`money.py`, `sizing.py` 100%). `ruff check .`: all passed. `mypy`: no issues in 59 files. CI on `c641966`: 8 of 8 checks success. Database tests NOT VERIFIED here (no Docker); CI `database` job is the evidence. `governance_check.py` on this branch: see the PR.
- **Results:** The groundwork is real and tested; no trading-lifecycle code exists yet (no strategy, decision, risk service, execution, positions or ML). Direction aligned; sequence puts 12 Phase 2 tickets before any strategy research.
- **Security findings:** None new.
- **Known limitations:** The owner's local clone was not inspected (no folder shared with this session); local unpushed work, if any, is not covered.
- **Outstanding dependencies:** O23 decided on 5 Dec 2026, 12:20 UTC (A30, add BNB/USDT). O24 decided on 5 Dec 2026, 12:19 UTC ("Yes, run research in parallel"), recorded as A29; O15 and O16 must be decided before S3-01 can be READY.
- **Next recommended task:** S2-03 (#37), the READY ticket.

## 2026-12-04 Claude Web: S2-02 review and merge, A28, S2-03 refined and READY (issues #36, #37, #115)
- **Objective:** Review PR #116 in detail, record the user-scoped sessions decision, merge on the owner's instruction, and refine S2-03 so Claude Code can start it.
- **Implementation completed:**
  - Detailed review of PR #116 (VERIFIED in the code and CI): RLS forced and fail-closed on six tables; per-table cross-account tests and the meta-test; `api_app` and `trading_app` NOBYPASSRLS and own no tables; halt clearing allowed only to the table owner; exact downgrade. No blocker or high finding. MEDIUM: `api_app` had table-wide UPDATE on `users` and `login_attempts` (fixed by S2-03's migration 0003).
  - PR #116 merged as `84010b4` and PR #117 (A28, S1-09 and CO-5 DONE) merged, both on the owner's message "merge 116 , merge 117" (4 Dec 2026, 20:38 UTC).
  - S2-03 refined to the full standard: #115 resolved with a hash-scoped session policy (no SECURITY DEFINER read path); auth audit through one narrow `record_auth_event` function so the API never sets platform scope before S2-04; grants narrowed; AES-256-GCM TOTP secrets with the user id as associated data; HMAC for email and IP; replay protection; three libraries proposed.
- **Files:** S2-03 ticket, S2-02 ticket, BACKLOG, tooling inventory, this register.
- **Tests executed:** `python .github/scripts/governance_check.py` : 0 problem(s). Documentation only.
- **Security findings:** none new; the MEDIUM finding above is scheduled in S2-03.
- **Known limitations:** the owner's local login (S2-03 definition of done) needs the owner at their machine.
- **Outstanding dependencies:** the owner's merge of this PR approves argon2-cffi, pyotp and cryptography.
- **Next recommended task:** S2-03 in Claude Code.

## 2026-12-04 S2-02 Accounts, auth schema, row-level security and `api_app` role (issue #36)
- **Objective:** Add migration 0002 with the account and auth tables, scope every per-account table to `account_id` under forced RLS (ADR-012), and create the least-privilege `api_app` role and `api_login` login role.
- **Owner decisions taken before coding (4 Dec 2026):**
  - (1) CI `stack` job edits approved: a random `API_DB_PASSWORD`, a provisioning step, and the halt drill now uses `WHERE account_id IS NULL`. No check was added or removed.
  - (2) `sessions` and `account_memberships` use a new `app.user_id` scope instead of the ticket's account-only policy. Login must read them before an account is chosen.
- **Implementation completed:**
  - `db/migrations/versions/0002_accounts_auth.py`:
    - eight new tables and one `owner` account;
    - `account_id` on `capital_ledger` and `risk_events` (NOT NULL, backfilled) and on `audit_log` (nullable), plus `actor_user_id`;
    - `halt_state` reshaped to one row per account plus the platform row, with the new-account halted-row trigger;
    - the halt guard rewritten as an allow-list (table owner only);
    - FORCE RLS on six tables through the helpers `app_account_id()`, `app_user_id()` and `app_platform_scope()`, all failing closed;
    - `api_app` (NOBYPASSRLS) grants; `trading_app` set to NOBYPASSRLS explicitly.
    - The downgrade rebuilds the exact 0001 shape. Migration 0001 is unchanged.
  - `db/roles.py provision-api-login`: idempotent. The password comes from the environment only, is never printed, and reaches the server only as a SCRAM-SHA-256 verifier.
  - Compose: the API connects as `api_login`; `.env.example` documents `API_DB_PASSWORD`.
- **Files:** `db/migrations/versions/0002_accounts_auth.py`, `db/roles.py`, `db/tests/test_isolation.py` (new), `db/tests/test_roles.py` (new), `db/tests/test_migrations.py`, `infra/compose/compose.yaml`, `infra/compose/.env.example`, `.github/workflows/ci.yml` (stack job, as approved), docs/architecture/DATABASE_ARCHITECTURE.md, docs/architecture/SYSTEM_ARCHITECTURE.md, docs/operations/RUNBOOK.md (6.1), docs/operations/LOCAL_STACK_RUNBOOK.md, docs/development/DEVELOPMENT_SETUP.md, docs/project/GLOSSARY.md, docs/roadmap/BACKLOG.md, docs/roadmap/TRACEABILITY_MATRIX.md, the S2-02 ticket file, this register.
- **Tests executed (local, VERIFIED):**
  - `REQUIRE_DB=1 pytest db/tests` against a disposable TimescaleDB 2.32.2-pg16 (the same pinned image as CI): 102 passed.
  - `ruff check .`: all passed. `ruff format --check .`: 225 files. `mypy`: no issues in 53 files.
  - Full `pytest --cov`: 1,271 passed, 3 skipped (no `DATABASE_URL`).
  - `governance_check.py`: 0 problems.
- **Results:** Every acceptance criterion has a database test. The `/ready` 200 as `api_login` criterion is evidenced by the CI `stack` job. The local compose run was stopped by Claude Code because the machine was critically low on memory, so it is NOT VERIFIED locally.
- **Security findings:**
  - Local tests caught two downgrade defects before commit, both fixed: a comment set on a dropped column, and a constraint-name collision that the exact-shape test detected.
  - Opened #115: with user-scoped RLS on `sessions`, a request holding only a cookie cannot find its session. This fails closed (no one is logged in); S2-03 must choose a lookup path first.
- **Known limitations:**
  - Any role can set `app.scope = 'platform'`, so authorising that scope is the API's job (S2-04), as the ticket states.
  - After a downgrade below 0002, `provision-api-login` must be re-run (tested; RUNBOOK 6.1).
  - `invitations` has no `account_id` yet; S2-13 defines how an invitation names its account.
- **Outstanding dependencies:** The owner's detailed review and merge (CRITICAL). #115 must be decided before S2-03 is READY.
- **Next recommended task:** S2-03 after #115 is decided; TD-02 (#113) before S2-14.

## 2026-12-04 S1-09 recorder: 24-hour evidence (CO-5, issue #10)
- **Objective:** Meet the S1-09 acceptance criteria ("24 hours unattended; reconnects logged; snapshots stored with exchange timestamps") with evidence, using GitHub Actions run 47004145959 (branch `evidence/s1-09-recorder`, workflow `evidence-recorder.yml`). Runners cap a job at 6 hours, so the run uses five chained segments.
- **Implementation completed:** No code change in this entry. Main was merged into `feat/10-orderbook-recorder` (one `pyproject.toml` conflict in the mypy file list, resolved by keeping both `api/` and `engine/recorder`).
- **Evidence (VERIFIED from the jobs API and job logs):**

  | Segment | Recorder started (UTC) | Finished (UTC) | Elapsed | Snapshots | Trades | Reconnects | Book resyncs |
  |---|---|---|---|---|---|---|---|
  | 1 | 3 Dec 00:33:24 | 05:23:31 | 4:50:07 | 6,960 | 356,408 | 0 | 0 |
  | 2 | 05:24:15 | 10:14:21 | 4:50:06 | 6,960 | 1,978,559 | 0 | 0 |
  | 3 | 10:15:09 | 15:05:19 | 4:50:10 | 6,960 | 2,195,270 | 0 | 0 |
  | 4 | 15:05:57 | 19:56:07 | 4:50:10 | 6,960 | 1,307,616 | 0 | 0 |
  | 5 | 19:56:51 | 4 Dec 00:47:00 | 4:50:09 | 6,960 | 1,170,836 | 0 | 0 |
  | **Total** | 3 Dec 00:33:24 | 4 Dec 00:47:00 | 24:13:36 wall clock; 24:10:42 recording | **34,800** | **7,008,689** | **0** | **0** |

  - Handover gaps between segments (no recording): 44 s, 48 s, 38 s and 44 s, 2 min 54 s in total.
  - All five jobs concluded `success`. The recorder logged no WARNING or ERROR line in any segment.
  - The only `ERROR` lines in the logs come from the TimescaleDB container's background worker at start-up ("trying to connect to template database"). They are benign and unrelated to the recorder.
  - Snapshots: 6,960 per segment (2 symbols × one every 5 s × 4 h 50 min). Each is stored with the exchange timestamp and `last_update_id` (schema S1-05).
- **Tests executed:** On the merged branch: `uv run pytest -q`: 1,269 passed, 2 skipped; mypy (55 files), ruff and format clean.
- **Results:** The criteria are met if the owner accepts segmented evidence (O19). Reconnect logging was exercised by unit tests only, because no reconnect happened during the run (INFERRED from the 0 count; the code path is tested in `engine/tests/test_recorder.py`).
- **Security findings:** None. Public market data only; no key.
- **Known limitations:**
  - Not one continuous process: there are four handovers of under 50 s each, and each segment starts with a fresh database (a runner limit).
  - The row counts come from each segment's own report; the databases were discarded with the runners.
- **Outstanding dependencies:** O19 decided: accepted by the owner (4 Dec 2026, 01:54 UTC). The owner merges PR #26, which closes S1-09 (#10).
- **Next recommended task:** S2-02 (READY).

## 2026-12-04 Review of S2-01, S2-02 refined and READY, TD-02 added (issue #36)
- **Objective:** Review PR #112 (S2-01), merged on the owner's instruction "merge 112" (01:08 UTC); refine S2-02 to the full ticket standard against the code; record the review finding.
- **Implementation completed:**
  - PR #112 reviewed before the merge:
    - CI: 9 of 9 checks green on `827a05a` (VERIFIED). 88 API tests pass locally (VERIFIED).
    - `errors.py`: no traceback or input echo; request ID on every response; the access log records the route template only.
    - Compose: binds to 127.0.0.1; non-root UID 10001; pinned image digest; read-only filesystem.
    - One MEDIUM finding: `name=value` secrets inside free text, and `signature`, are not redacted. Reproduced (VERIFIED); filed as TD-02 (#113), required before S2-14. One LOW: `HTTPException.detail` strings pass through to clients, so later handlers must not put internal data in `detail`.
  - Squash-merged as `644b923`.
  - S2-02 refined to the 19-item standard against `main`:
    - accounts and auth tables;
    - `account_id` on `capital_ledger`, `risk_events`, `audit_log` and `halt_state`;
    - `halt_state` reshaped to one row per account plus a platform row;
    - the halt guard changed from a deny-list to an owner-only allow-list;
    - forced RLS with a fail-closed setting;
    - `api_app` (`NOBYPASSRLS`) and an `api_login` role provisioned from the environment;
    - a meta-test for forgotten tables.
  - S2-02 set READY; S2-01 set DONE.
- **Files:** docs/roadmap/issues/phase-02/S2-02-auth-schema.md, docs/roadmap/issues/phase-02/TD-02-free-text-log-redaction.md (new), docs/roadmap/issues/phase-02/S2-14-user-exchange-key-storage.md, docs/roadmap/issues/phase-02/S2-01-api-service-skeleton.md, docs/roadmap/BACKLOG.md, docs/roadmap/issues/README.md, docs/progress-register.md
- **Tests executed:** the redaction probe (7 cases; 3 leaked); `uv run pytest -q api/tests`: 88 passed; `governance_check.py`.
- **Results:** As above.
- **Security findings:** TD-02 (MEDIUM, open). The LOW finding is noted here.
- **Known limitations:** The S2-02 file list is a hypothesis until Claude Code verifies it.
- **Outstanding dependencies:** The owner merges this PR so that S2-02 is READY on `main`.
- **Next recommended task:** S2-02 (Claude Code).

## 2026-12-04 S2-01 API service skeleton (issue #35)
- **Objective:** Create the `api/` service that later endpoints build on: typed settings, JSON logging with secret redaction, one error model, and health and readiness endpoints, running in the local stack. There is no user model: per-account work starts at S2-02 (ADR-012).
- **Implementation completed:**
  - `api/` uv workspace member, package `tradeapi`: `settings.py`, `logging.py`, `errors.py`, `health.py`, `app.py` (see SYSTEM_ARCHITECTURE section 4.1).
  - `GET /api/v1/health` (no dependencies) and `GET /api/v1/ready` (database, Redis, Alembic head; 2 s per-check timeout; returns only `ok` or `fail` per check).
  - Error body `{code, message, request_id}` for every error. `X-Request-ID` on every response.
  - `api/Dockerfile`: multi-stage, digest-pinned base, non-root. Compose `api` on 127.0.0.1:8000, read-only, `cap_drop: ALL`. `.dockerignore` keeps `.env` files and keys out of build contexts.
  - CI: `quality` runs the `tradeapi` tests with a 90% coverage gate; `security` adds `api` to Bandit; `stack` checks api health, `/ready` 200 → 503 (database stopped) → 200, and that a bearer token never reaches the API log. No required check was added or removed.
- **Files:** `.dockerignore`, `.github/workflows/ci.yml`, `api/` (Dockerfile, pyproject, 6 modules, 4 test files and conftest), `infra/compose/compose.yaml`, `infra/compose/.env.example` (optional API settings, commented placeholders), `pyproject.toml`, `uv.lock`, docs/architecture/SYSTEM_ARCHITECTURE.md, docs/development/DEVELOPMENT_SETUP.md, docs/tooling-inventory.md, docs/roadmap/BACKLOG.md, docs/roadmap/TRACEABILITY_MATRIX.md, the S2-01 ticket file, this register.
- **Tests executed (local, Windows 10, VERIFIED):** `uv sync --frozen`; `ruff check .`: all passed; `ruff format --check .`: 220 files formatted; `mypy`: no issues in 49 files; `pytest api/tests --cov=tradeapi --cov-fail-under=90`: 88 passed, coverage 100%; `pytest --cov` (full): 1,258 passed, 2 skipped (database tests need `DATABASE_URL`), 99.09% against the 95% gate; `governance_check.py`: 0 problems on 262 files; Bandit on `libs api .github/scripts`: no issues; pip-audit on the locked export: no known vulnerabilities; pre-commit: gitleaks, ruff, ruff format, mypy and no-float passed.
- **Results:** Every acceptance criterion has a unit test. The compose and database-stop criteria are evidenced by the CI `stack` job (link in the PR). Docker is not available on this machine (NOT VERIFIED locally).
- **Security findings:** Found and fixed on this branch: the first CI `stack` run (47234333332) showed that a token placed in a URL path reached the API log through uvicorn's access logger, which `configure_logging` had re-enabled. `uvicorn.access` is now silenced; regression test `test_uvicorn_access_log_with_raw_path_is_never_written`. Settings errors name the variable, never its value. Readiness never returns connection strings or error text. The access log records the route template, not the raw path.
- **Known limitations:**
  - Locally, the pre-commit `governance-check` hook could not start: `python3` resolves to the Windows Store alias (exit 9009). This is an environment issue. The script passes when run directly, and CI runs it on Linux.
  - In the local stack the API connects as `trading_owner` until S2-02 adds the `api_app` login role.
  - Starlette warns that `httpx` with its TestClient is deprecated in favour of `httpx2`. No dependency was changed; it is a candidate for a later tooling-inventory entry.
- **Outstanding dependencies:** The owner reviews and merges the PR (A23).
- **Next recommended task:** S2-02 (auth schema, multi-user), once the owner merges S2-01 and Claude Web marks it READY.

## 2026-12-03 GOV: multi-user, non-custodial platform (A27, ADR-012; issue #108)
- **Objective:** Record the owner's choice of "Many users from Sprint 2" (decision card, 22:17 UTC), restated in the project chat: "The system should allow multiusers as other users will use the system in their trading". Rework Phase 2 for it.
- **Implementation completed:**
  - ADR-012: non-custodial accounts; tenancy by `account_id` with PostgreSQL row-level security; scoped roles; per-account risk limits capped at the approved maximums; per-account halt plus a platform-wide halt; per-user encrypted exchange keys checked by `engine.keycheck`; invite-only onboarding; extra conditions before other users trade real money.
  - Decision register: A27 added (A10's single-user scope superseded); O21 decided; O22 opened (legal and data protection for other users).
  - Updated CLAUDE.md (description, a new Never rule, constraints, limits as platform maximums), the master specification, SYSTEM_ARCHITECTURE principle 7, the glossary, requirements mapping and traceability (NEW-8), and the threat model (assets, I5, I6, E7, D4).
  - Phase 2 specs: S2-02 rewritten (accounts, memberships, invitations, `account_id` backfill, RLS, `NOBYPASSRLS` role). S2-03 to S2-12 each gained a multi-user section.
  - New tickets: S2-13 (invitations and user administration, #110) and S2-14 (per-user exchange key storage, #111, high risk).
  - Phase 2 issue bodies on GitHub updated to match.
- **Files:** docs/adr/ADR-012-multi-user-non-custodial.md (new), docs/adr/README.md, docs/decision-register.md, CLAUDE.md, docs/project/PROJECT_MASTER_SPECIFICATION.md, docs/project/GLOSSARY.md, docs/architecture/SYSTEM_ARCHITECTURE.md, docs/requirements-mapping.md, docs/roadmap/TRACEABILITY_MATRIX.md, docs/security/THREAT_MODEL.md, docs/roadmap/BACKLOG.md, docs/roadmap/issues/README.md, docs/roadmap/phases/PHASE_02_BACKEND_DASHBOARD.md, docs/roadmap/phases/PHASE_08_SMALL_LIVE_READINESS.md, the Phase 2 specs, docs/progress-register.md
- **Tests executed:** `governance_check.py`: 0 problems on 246 files (VERIFIED); CI on the PR.
- **Results:** Documentation only; no code changed.
- **Security findings:** None. New risks are recorded in the threat model (cross-account access, key exposure, shared rate limits).
- **Known limitations:**
  - S2-01 is unchanged; the skeleton has no user model.
  - Later phases (3 to 9) are refined for multi-user when each is approved, per the impact list in ADR-012.
  - The SDLC source document still lists "a public multi-user product" as out of scope. ADR-012 narrows that: invite-only and non-custodial is in scope; public and custodial are not.
  - Data-protection and licensing questions are not answered here (O22).
- **Outstanding dependencies:** The owner merges PR #109; O22 before any other user trades real money.
- **Next recommended task:** S2-01 (READY).

## 2026-12-03 GOV: Phase 2 approved, S2-01 READY (issue #108)
- **Objective:** Record the owner's approval of Phase 2 and the O20 outcome, and make the first Phase 2 ticket READY.
- **Implementation completed:** A26 (Phase 2 approved; Phase 1 closeout continues in parallel; Phases 3 to 9 still not authorised). O20 set to Decided (fix-forward, PR #34 merged). CLAUDE.md current authorisation updated. S2-01 refined to the full ticket standard (EXECUTION_PROTOCOL.md section 6) and set READY; CO-3 set to BLOCKED until the owner is at their machine, so only one ticket is READY. S2-01's libraries added to the tooling inventory as Proposed; the owner's merge of this PR approves them. Phase 2 issues #35 to #46 had the `status:not-authorised` label removed.
- **Files:** CLAUDE.md, docs/decision-register.md, docs/progress-register.md, docs/roadmap/BACKLOG.md, docs/roadmap/COMPLETE_DEVELOPMENT_ROADMAP.md, docs/roadmap/issues/phase-02/S2-01-api-service-skeleton.md, docs/sprint-1/closeout/CO-3-keycheck-testnet-run.md, docs/sprint-1/closeout/CO-7-codeql-29.md, docs/tooling-inventory.md
- **Tests executed:** `governance_check.py`; CI on the PR.
- **Results:** See the PR checks.
- **Security findings:** None.
- **Known limitations:** Phase 1 exit criteria are not yet all met (CO-1, CO-3, CO-4, CO-5, CO-9); the owner approved running Phase 2 alongside. S2-02 to S2-04 wait on O21 (user model). Library versions are pinned in `uv.lock` when S2-01 is implemented.
- **Outstanding dependencies:** Owner merges this PR (it also approves the S2-01 tooling entries); O21 before S2-02.
- **Next recommended task:** S2-01 (READY), in Claude Code.

## 2026-12-03 GOV: publish Phase 2 to 9 issues (issue #108)
- **Objective:** On the owner's instruction (06:30 UTC), put every remaining ticket on GitHub so Claude Code can pick up work as phases are approved.
- **Implementation completed:** 73 specifications published as issues #35 to #107 through the REST API, each with its spec's labels, its phase milestone, the new label `status:not-authorised` and a status banner. Each spec's GitHub row and BACKLOG.md now name the issue. A25 records the rule change; O21 records the open user-model question. CLAUDE.md rule 8, the issues README and the publish script updated. BACKLOG: CO-2, CO-6, S1-13 and #30 DONE (PRs #31 and #33 merged); CO-7 IN REVIEW (PR #34).
- **Files:** 73 specs under docs/roadmap/issues/, docs/roadmap/BACKLOG.md, docs/roadmap/issues/README.md, docs/decision-register.md, docs/progress-register.md, docs/sprint-1/closeout/CO-2-merge-governance-prs.md, CLAUDE.md, .github/scripts/publish_phase_issues.sh
- **Tests executed:** duplicate-title check before publishing (no match); `governance_check.py`; CI on the PR.
- **Results:** 73 of 73 issues created (VERIFIED, API responses). Governance check 0 problems (VERIFIED).
- **Security findings:** None. Issue bodies are the committed specs; no secrets or account data.
- **Known limitations:** Issue bodies are copies; when a spec is refined, its issue body must be updated too. Relative links in issue bodies do not resolve on GitHub. Phase 2 specs may change after O21.
- **Outstanding dependencies:** Owner: O21 (user model). Phase 2 approval and O20 followed at 21:56 UTC (next entry).
- **Next recommended task:** S2-01.

## 2026-12-03 CO-7: CodeQL clear-text-logging alerts, fix-forward (issue #29)
- **Objective:** Resolve the two `py/clear-text-logging-sensitive-data` alerts by changing the code so the scanner no longer infers taint, with printed output unchanged (option 2, recommended; the owner decides O20).
- **Implementation completed:** `engine/keycheck/__main__.py` prints a fixed literal `_MISSING_ENV_MESSAGE` instead of an f-string built from `_SECRET_VAR`. In `.github/scripts/governance_check.py`, `SECRET_PATTERNS` was renamed `LEAK_DETECTORS`. No behaviour change.
- **Files:** engine/keycheck/__main__.py, .github/scripts/governance_check.py, engine/tests/test_keycheck_cli.py, engine/tests/test_governance_check.py, docs/progress-register.md
- **Tests executed:** New tests: exact missing-variable message; no value echoed; governance check reports only label and path for a planted fake key (built at run time) and passes on a clean repository. `uv run pytest -q`: 1170 passed, 2 skipped. ruff, format, mypy, bandit (CI command), pre-commit and governance check all clean.
- **Results:** Pass locally (VERIFIED). Alert closure: NOT VERIFIED until CodeQL analyses `main` after the merge; this token cannot read the alerts API (HTTP 403).
- **Security findings:** None new. No suppression was added. Bandit B105 still flags the detector regexes by their key names, and the existing `nosec B105` remains, with its reason.
- **Known limitations:** If CodeQL still flags the governance-check label after the merge, option 1 (dismiss with the written reason in #29) is the remaining path. That is the owner's decision.
- **Outstanding dependencies:** Owner decision O20 and merge; the owner confirms the alerts closed.
- **Next recommended task:** CO-3 (owner's machine).
- **Outcome:** The owner chose fix-forward (O20) and asked for the merge at 21:56 UTC; squash-merged as `c490963`.

## 2026-12-03 S1-13 Project execution system (issue #32)
- **Objective:** Install the repository-resident execution system from the owner's master instructions: baseline audit, reconciled register and decision queue, execution protocol, backlog with one READY ticket, closeout tickets, traceability, financial safety spec, runbook, environment policy and definition of done. No feature work.
- **Implementation completed:**
  - New documents:
    - docs/reports/BASELINE_AUDIT_2026-12-03.md;
    - docs/EXECUTION_PROTOCOL.md;
    - docs/roadmap/BACKLOG.md;
    - docs/roadmap/TRACEABILITY_MATRIX.md;
    - docs/architecture/FINANCIAL_SAFETY_SPEC.md;
    - docs/operations/RUNBOOK.md;
    - docs/quality/DEFINITION_OF_DONE.md;
    - docs/sprint-1/closeout/ (CO-1 to CO-9);
    - TD-01.
  - Updated:
    - decision register: O17 to O20, C6, numbering note and owner decision queue;
    - roadmap: status, gates and approval checkpoints, with G4 pending (O17);
    - ACCEPTANCE_CRITERIA.md: G4 marked pending (O17); the definition of done moved to docs/quality/;
    - ADR index;
    - SECRETS_MANAGEMENT.md: environment separation;
    - CLAUDE.md: session start, READY-only rule and claim labels;
    - the docs index and its requested-path map;
    - every Phase 2 to 9 specification, with a State row.
  - Contains PR #28 and PR #31.
- **Files:** As listed above.
- **Tests executed:** `governance_check.py` (link check included) locally; CI on the PR. Baseline: see the audit, section 3.
- **Results:** Pass locally.
- **Security findings:** None new. The audit lists the unverifiable security settings.
- **Known limitations:**
  - Phase 2 to 9 tickets stay in the 16-field SPEC form until their phase is approved (the refinement rule).
  - Code paths in the traceability matrix exist only for Phase 1.
  - CodeQL and secret-scanning state were not verified.
- **Outstanding dependencies:** Owner merges PR #31, then this PR (closing PR #28 as superseded); the owner decision queue.
- **Next recommended task:** CO-3 (READY).

## 2026-12-03 Governance: owner merge authority and repository visibility (issue #30)
- **Objective:** Record the owner's rule that only the owner merges pull requests (A23, supersedes A20), and the repository visibility after the private interval on 3 Dec (A24).
- **Implementation completed:** A20 marked superseded and A23 added (numbered after PR #28's A21 constitution and A22 draft policy, which A23 supersedes); A24 records that the repository is public with the ruleset enforced, and the 04:31 to 05:00 UTC private interval. CLAUDE.md merging rule replaced. A11, A12 and S1-01 unchanged.
- **Files:** docs/decision-register.md, CLAUDE.md, docs/progress-register.md
- **Tests executed:** `governance_check.py` locally; CI on the PR. GitHub API at 05:33 UTC: `visibility: public`, ruleset 28615675 `enforcement: active`, `main` protected at `ea723b6`.
- **Results:** Pass locally.
- **Security findings:** During the private interval GitHub did not enforce the ruleset; no commit reached `main` then. CodeQL and secret-scanning settings are not readable by Claude's token (HTTP 403); the owner confirms they are on.
- **Known limitations:** None.
- **Outstanding dependencies:** The owner merges this PR and confirms CodeQL and secret scanning are on.
- **Next recommended task:** S1-09 evidence, then the Phase 1 completion report.

## 2026-12-03 S1-13 addendum: merge authority policy A22 (pending the owner's approval); repository found private
- **Objective:** Record the owner's new merge authority policy consistently in the constitution, CLAUDE.md and the decision register, keeping A20 and A21 as historical records. Do not merge PR #28 until the owner approves.
- **Implementation completed:**
  - `docs/governance/MERGE_POLICY.md`: the owner's policy, plus a restricted-path mapping, the merge procedure and interpretation notes I1–I4.
  - `docs/governance/MERGE_LOG.md`.
  - Constitution Amendment 1, with a marker in section 5.
  - CLAUDE.md merging rule replaced; A20 applies until A22 is approved.
  - Decision register: A22 added as pending; A20 marked to be superseded.
  - PR template "Merge eligibility" section; Git workflow merge table; the governance check requires the policy and log files.
- **Files:** docs/governance/{MERGE_POLICY.md,MERGE_LOG.md,CLAUDE_CODE_CONSTITUTION.md}, CLAUDE.md, docs/decision-register.md, docs/development/GIT_WORKFLOW.md, docs/README.md, .github/pull_request_template.md, .github/scripts/governance_check.py, docs/progress-register.md
- **Tests executed:** Governance and link check, ruff, mypy, pytest (see the PR #28 update).
- **Security findings:** **The repository was found PRIVATE (3 Dec 2026, verified via the API).** On GitHub Free:
  - the "Protect main" ruleset is not enforced (API: "Upgrade to GitHub Pro or make this repository public");
  - `main` reports `protected: false`;
  - secret scanning, push protection, CodeQL and private vulnerability reporting are unavailable.
  
  Claude did not make this change. A11, A12 and the CLAUDE.md public-repository section are left unchanged pending the owner's confirmation. Under A22 condition 8, no automatic merge is possible while this lasts.
- **Known limitations:** The open CodeQL alerts in #29 cannot be re-read while code scanning is unavailable. Under the literal reading of condition 3 (I1) they block automatic merges until resolved.
- **Outstanding dependencies:**
  - Owner approves or amends A22 and notes I1–I4.
  - Owner confirms the repository visibility and chooses one: public again; GitHub Pro (enforces the ruleset; CodeQL and secret scanning on private repos need GitHub Advanced Security, a separate cost); or private without enforcement (no automatic merges).
- **Next recommended task:** Wait for the owner's confirmation.

## 2026-12-03 S1-13 addendum: owner's Engineering Operating Constitution adopted (issue #27, A21)
- **Objective:** Make the owner's permanent role definition apply to every Claude Code session, by recording it in the repository.
- **Implementation completed:**
  - Constitution stored unchanged in `docs/governance/CLAUDE_CODE_CONSTITUTION.md`, with reconciliation notes.
  - CLAUDE.md points to it and adds the rules it lacked:
    - explicit owner authorisation for any order-generating testnet experiment;
    - live/testnet/simulated/unavailable data labels;
    - no force-push of shared branches, and no deleting branches with required unmerged work;
    - ADRs, implementation and tests added to the session-start reading, with a branch and working-tree check;
    - report fields for completed and blocked tasks.
  - Decision register A21.
  - Data labels updated in the system architecture and S2-08/S2-10.
  - S4-08, S4-10, S4-11 and S4-15 now depend on explicit authorisation for their testnet order runs.
  - The governance check requires the constitution file.
- **Files:** docs/governance/CLAUDE_CODE_CONSTITUTION.md, CLAUDE.md, docs/decision-register.md, docs/README.md, docs/architecture/SYSTEM_ARCHITECTURE.md, docs/roadmap/issues/phase-02/S2-08*, S2-10*, docs/roadmap/issues/phase-04/S4-08*, S4-10*, S4-11*, S4-15*, .github/scripts/governance_check.py, docs/progress-register.md
- **Tests executed:** governance and link check, ruff, mypy, pytest (results in the PR #28 update).
- **Security findings:** None.
- **Known limitations:** The constitution says "G1–G3"; the SDLC document and the acceptance criteria also define G4 (small live → scale, owner signs). G4 is kept pending the owner's confirmation.
- **Outstanding dependencies:** Owner merges PR #28 (it changes CLAUDE.md).
- **Next recommended task:** Unchanged: S1-09 evidence once the recorder run ends; owner testnet runs for #11 and #12.

## 2026-12-03 S1-13 Knowledge base, roadmap and backlog (issue #27)
- **Objective:** Owner's Master Project Execution Directive, Tasks A–I. Audit the repository and GitHub; complete the knowledge base; write the complete roadmap and issue specifications for every phase; update CLAUDE.md; validate links; report readiness.
- **Implementation completed:**
  - Audit: the local checkout was 11 commits behind origin and was fast-forwarded.
  - Owner-approved housekeeping: PR #20 closed; 13 merged or closed branches deleted; five GitHub security settings enabled and verified.
  - Documentation: master specification, acceptance criteria, glossary; roadmap with the directive-phase mapping; 9 phase plans; 72 issue specs (Phases 2–9); architecture (system, risk, database, exchange, ML); security (threat model, controls, secrets, incident response); development (setup, standards, Git workflow and review, testing, CI/CD); operations index and local-stack runbook; docs index; development readiness report.
  - Process: README rewritten (it was stale); Sprint 1 README updated; 16-field issue template; CLAUDE.md session-start and workflow sections.
  - Tooling: `governance_check.py` link check plus new required docs; `publish_phase_issues.sh`.
- **Files:** CLAUDE.md, README.md, .github/ISSUE_TEMPLATE/implementation-task.md, .github/scripts/{governance_check.py,publish_phase_issues.sh}, docs/README.md, docs/project/, docs/roadmap/, docs/architecture/, docs/security/, docs/development/, docs/operations/, docs/reports/2026-12-03-development-readiness.md, docs/sprint-1/README.md, docs/progress-register.md
- **Tests executed:**
  - `governance_check.py`: pass, 0 problems.
  - Negative test (a planted broken link is flagged; inline code, anchors and URLs are ignored).
  - The publish script in dry run for Phases 2 and 8 (correct titles, labels and milestones; nothing created).
  - A script check that all 72 specs have the 16 fields and appear in the index.
  - Full suite, ruff and mypy : 0 problem(s).
- **Results:** All pass. The new link check found 12 broken links already on `main` (`docs/sprint-1/README.md`), fixed here.
- **Security findings:** Before this task, secret scanning, push protection, Dependabot security updates, private vulnerability reporting (which `SECURITY.md` told reporters to use) and CodeQL were all disabled. All are now enabled (owner-approved). No secrets in any new file.
- **Known limitations:**
  - Later-phase specs are plans, to be re-baselined after Phase 1.
  - `LICENSE` is not added because O16 is Open.
  - CodeQL's first run (47030380371) succeeded and raised 2 alerts, filed as #29 (assessed as false positives, left open for the owner).
  - Issue specs are not published to GitHub, by owner decision.
- **Outstanding dependencies:** Owner actions for #2, #11 and #12; the recorder run for #10; owner review of this PR (it changes CLAUDE.md, so the owner merges).
- **Next recommended task:** S1-09 evidence and the PR #26 merge once the 24-hour run completes; then the Phase 1 completion report.

## 2026-12-03 S1-11 Spikes M18 and M19 (issue #12), M19 testnet probe outstanding
- **Objective:** Show with evidence whether every Freqtrade entry path reaches the risk callback (M18), and how exchange-side stops work on the Binance spot testnet (M19).
- **Implementation completed:** ADR-009 and ADR-010. `spikes/m18/trace_entry_paths.py` traces Freqtrade's source with `ast` and runs in CI inside the pinned image. Three entry paths skip `confirm_trade_entry` (position adjustment, force entry on an open trade, entry order replacement), and a callback exception lets the trade through (default True). Each has a mitigation; the guard now refuses `position_adjustment_enable` unless it is exactly false. `spikes/m19/stop_orders.py` has a public `info` mode and a testnet `probe` mode.
- **Files:** docs/adr/ADR-009-freqtrade-entry-paths.md, docs/adr/ADR-010-testnet-stop-orders.md, docs/adr/README.md, spikes/m18/, spikes/m19/, engine/guard/validate_config.py, engine/config/config.dry-run.json, engine/tests/test_guard.py, .github/workflows/ci.yml (M18 step), pyproject.toml (mypy now also covers engine/keycheck and spikes)
- **Tests executed:** M18 trace against Freqtrade 2026.11 (wheel from PyPI, SHA-256 checked) locally: matches ADR-009. Guard tests for the new rule. Full suite, ruff, mypy strict.
- **Results:** Trace matches; 1,166 tests pass locally. CI runs the trace in the pinned image on this PR.
- **Security findings:** Freqtrade fails open when `confirm_trade_entry` raises. Recorded in ADR-009 with a mitigation for Sprint 4; no strategy exists yet, so nothing is exposed today.
- **Known limitations:** Two mitigations (fail-closed callback, no order-price overrides) are Sprint 4 strategy-base work. M19 behaviour on the testnet is not yet evidenced.
- **Outstanding dependencies:** Both M19 commands must run on the owner's machine: Binance's spot testnet answers HTTP 451 to GitHub-hosted runners (evidence run 47005494689), and `probe` needs the owner's testnet key. Issue #12 stays open until then.
- **Next recommended task:** S1-01 close-out.

## 2026-12-03 S1-12 Terraform skeleton (issue #13)
- **Objective:** Model the platform and watchdog AWS accounts as code without applying anything.
- **Implementation completed:** `infra/terraform/modules/platform-account` (KMS key with rotation, encrypted engine log group kept 365 days, one role the watchdog may assume that can only update or describe the engine ECS service) and `modules/watchdog-account` (KMS key, encrypted SNS alert topic and log group, a watchdog role that can only publish alerts and assume that stop role). One root per account in `envs/`, local state only, no backend. Account IDs, role ARNs and region are variables supplied at plan time and never committed.
- **Files:** infra/terraform/, .github/workflows/ci.yml (`terraform` job, required by `governance-checks`), .gitignore (`*.tfvars`, `*.tfplan`), docs/tooling-inventory.md
- **Tests executed:** Checkov 3.4.14 locally: 38 passed, 0 failed, 0 skipped. CI `terraform` job: `fmt -check`, `init -backend=false`, `validate` in the pinned `hashicorp/terraform:1.17.2` image, and Checkov.
- **Results:** CI (PR #24): `terraform validate` succeeded for both roots; Checkov 38 passed, 0 failed, 0 skipped. `terraform validate` cannot run in this session because the Terraform download is blocked here.
- **Security findings:** None. No AWS credentials anywhere; nothing applied; no AWS resources exist.
- **Known limitations:** Provider lock files (`.terraform.lock.hcl`, linux_amd64 hashes from the first CI run) are committed and CI initialises with `-lockfile=readonly`. No S3, network or compute modelled yet. Region is an owner decision.
- **Outstanding dependencies:** `terraform apply`, a remote backend and AWS account creation all need the owner's written approval (cloud cost).
- **Next recommended task:** S1-11 spikes.

## 2026-12-03 S1-08 Public candle downloader (issue #9)
- **Objective:** Download public spot candles for BTC/USDT and ETH/USDT with a gap report; a rerun inserts nothing.
- **Implementation completed:** `engine/downloader/`: monthly kline archives from data.binance.vision (no key), each SHA-256 checked against Binance's published checksum before parsing; retries with exponential backoff on 429 and 5xx; 404 means a month is not published yet. Rows are keyed on exchange, pair, timeframe and exchange open time and inserted with `ON CONFLICT DO NOTHING`. Gaps are found with `generate_series`.
- **Files:** engine/downloader/, engine/tests/test_binance_vision.py, db/tests/test_candle_store.py, .github/workflows/evidence-candles.yml
- **Tests executed:** Unit tests with recorded archive rows (URLs, checksum match and mismatch, retries, 404, millisecond and microsecond timestamps); database tests for idempotent insert and gap detection in the CI `database` job; one real public run of 3 years (Dec 2023 to Nov 2026) in GitHub Actions (evidence-candles run 47004143076, 3 Dec 2026), then a second run.
- **Results:** First run inserted 3,737,396 rows. Per pair (BTC/USDT and ETH/USDT identical): 1m 1,535,040; 5m 307,008; 1h 25,584; 1d 1,066. 35 of 36 monthly archives were present for every series. Gap report: one gap per series, all of November 2026 (43,200 1m / 8,640 5m / 720 1h / 30 1d candles), because Binance had not yet published the November monthly archive on 3 Dec 2026. No other gaps. Second run: "Total rows inserted: 0" (the workflow asserts it).
- **Security findings:** None. Public data only, no key.
- **Known limitations:** The current and most recent month come from monthly archives only after Binance publishes them; filling recent days from daily archives or the REST klines endpoint is a follow-up.
- **Outstanding dependencies:** None.
- **Next recommended task:** S1-09 recorder.

## 2026-12-03 S1-10 Exchange key permission checker (issue #11), testnet step outstanding
- **Objective:** Refuse any exchange key that can do more than read and trade spot; fail closed when permissions cannot be read.
- **Implementation completed:** `tradecore.keycheck`: `check_key` accepts only read plus spot trade; refuses withdrawal, internal or universal transfer, margin, futures, options and portfolio margin; any missing or non-boolean field is refused; production keys must also be IP-restricted. Adapters for Binance `/sapi/v1/account/apiRestrictions` (production shape) and `/api/v3/account` (spot testnet). `python -m engine.keycheck` checks a spot testnet key read from the environment; the host is fixed to the testnet and only the verdict is printed.
- **Files:** libs/tradecore/src/tradecore/keycheck.py, libs/tradecore/tests/test_keycheck.py, engine/keycheck/, engine/tests/test_keycheck_cli.py, pyproject.toml
- **Tests executed:** All 1,024 combinations of the ten permission flags, plus unknown and malformed values; runner tests with mocked HTTP (signature, testnet host, key never printed, network errors fail closed).
- **Results:** All pass locally; CI on this PR.
- **Security findings:** None. No key exists in the repository, CI or logs.
- **Known limitations:** The spot testnet cannot report transfer, futures, options or IP restriction, so the testnet check treats those as unknown by design; production keys go through the full `apiRestrictions` check, which is not run until a live phase is approved.
- **Outstanding dependencies:** Acceptance criterion "Testnet run passes" needs the owner to create a spot testnet key (read and spot trade only) and run `python -m engine.keycheck` on their own machine. Exchange keys never go into Actions secrets, so this cannot run in CI. Issue #11 stays open until then.
- **Next recommended task:** S1-08 candle downloader.

## 2026-12-03 S1-05 Database schema and migrations (issue #6)
- **Objective:** Versioned schema for market data, audit, risk events, capital ledger and the persistent halt, created only through migrations.
- **Implementation completed:** Alembic (`db/alembic.ini`, `db/migrations/`), one transaction per migration, URL from `DATABASE_URL` only. Baseline `0001`: TimescaleDB extension; hypertables `candles`, `orderbook_snapshots` (with the exchange `last_update_id`) and `public_trades`; append-only `audit_log`, `risk_events` and `capital_ledger` (money columns `NUMERIC`; the application role `trading_app` gets INSERT and SELECT only); singleton `halt_state`, seeded halted, with a trigger that stops `trading_app` from clearing a halt.
- **Files:** db/alembic.ini, db/migrations/{env.py,script.py.mako,versions/0001_baseline.py}, db/tests/{conftest.py,test_migrations.py}, .github/workflows/ci.yml (database job; stack job halt-restart step), pyproject.toml
- **Tests executed:** CI `database` job against the pinned TimescaleDB image: upgrade, downgrade, upgrade round trip; hypertables exist; UPDATE and DELETE on audit, risk and ledger tables are denied to `trading_app`; `trading_app` cannot clear the halt; NUMERIC values round-trip exactly; duplicate candles are rejected. CI `stack` job: halt state survives a database restart.
- **Results:** Database tests skip locally (no TimescaleDB in this session) and are forced on in CI with `REQUIRE_DB=1`; evidence is the CI run on this PR.
- **Security findings:** None. CI database credentials are throwaway values for a service container that exists only for the job.
- **Known limitations:** Only the owner role can clear a halt; the owner-only clear procedure and its audit entry come with the Sprint 4 risk service. Retention and compression policies are deferred until data volumes are known.
- **Outstanding dependencies:** None.
- **Next recommended task:** S1-10 key permission checker.

## 2026-12-03 S1-04 Local stack, dry-run only (issue #5)
- **Objective:** One command brings up Postgres with TimescaleDB, Redis and pinned Freqtrade; the stack refuses to start in live mode.
- **Implementation completed:** `infra/compose/compose.yaml` (TimescaleDB 2.32.2-pg16, Redis 8.12.0, Freqtrade 2026.11, each pinned by digest; ports bound to 127.0.0.1; secrets from a gitignored `.env`). `engine/guard/validate_config.py` runs before the bot and refuses non-dry-run, force-entry, non-spot, margin, credentials in config, and pairs outside BTC/USDT and ETH/USDT. `--dry-run` is also forced on the command line. Placeholder `NoSignalStrategy` never trades.
- **Files:** infra/compose/compose.yaml, infra/compose/.env.example, engine/guard/, engine/config/config.dry-run.json, engine/user_data/strategies/no_signal_strategy.py, engine/tests/test_guard.py, .github/workflows/ci.yml (stack job), .github/scripts/governance_check.py (test fixtures exempt from the live-mode scan), .gitignore, pyproject.toml
- **Tests executed:** Guard unit tests (every refusal reason). CI `stack` job: compose up with health checks, then a live config run through the real container entrypoint must be refused.
- **Results:** Unit tests pass locally. Compose could not run in this session (no Docker daemon); evidence is the CI `stack` job on this PR.
- **Security findings:** None. No exchange credentials anywhere; API credentials for Freqtrade's local web API are random per environment.
- **Known limitations:** Freqtrade reads public Binance data; GitHub's US-hosted runners may be geo-blocked by Binance, which would make the trade-mode health check fail in CI (see CI result).
- **Outstanding dependencies:** None.
- **Next recommended task:** S1-05 migrations.

## 2026-12-03 S1-07 Metrics library (issue #8)
- **Objective:** One metrics library used identically by backtest, paper, live and dashboard.
- **Implementation completed:** `tradecore.metrics.compute_metrics`: net P&L after fees, total fees, trade count, win rate (reported only with the rest), profit factor, expectancy, max drawdown and its duration, CAGR, Sharpe, Sortino, Calmar, exposure, turnover. Undefined values return None, never infinity. Conventions documented in the module.
- **Files:** libs/tradecore/src/tradecore/metrics.py, libs/tradecore/tests/test_metrics.py
- **Tests executed:** Known-answer tests on a hand-worked reference series (equity 100, 110, 99, 108.9; trades +30, -10, +20, -5), annualisation, no trades, all wins, all losses, flat curve, invalid inputs.
- **Results:** All pass; tradecore coverage above 95%. Two expected values were first written from rounded hand arithmetic (Calmar 0.288280, annualised Sharpe 5.515130); the exact values are 0.288276 and 5.5151307, and the tests now use the exact values with the working shown.
- **Security findings:** None.
- **Known limitations:** Deflated Sharpe ratio is Sprint 3 (FR-17). Regime and per-pair splits come with the backtester.
- **Outstanding dependencies:** None.
- **Next recommended task:** S1-04 local stack.

## 2026-12-03 S1-06 Money core and position sizing (issue #7)
- **Objective:** Decimal-only money types, exchange rounding and stop-distance sizing that read the approved 0.5% from config.
- **Implementation completed:** `tradecore.money` (to_decimal refuses float, bool, NaN, infinity; tick, step and minimum-notional rules; quantities always round down), `tradecore.config` (loads `config/risk.toml`; refuses values above the approved ceilings 0.5% / 10% / 2%, floats, unknown keys), `tradecore.sizing` (size = equity x risk / per-unit loss including fees; capped at what equity can buy; rejects below exchange minimum), `tradecore.nofloat` AST check in pre-commit and CI.
- **Files:** config/risk.toml, libs/tradecore/src/tradecore/{money,config,sizing,nofloat}.py, libs/tradecore/tests/test_{money,config,sizing,nofloat}.py, .pre-commit-config.yaml, .github/workflows/ci.yml
- **Tests executed:** `uv run pytest --cov` (unit, known-answer and Hypothesis property tests: risk at stop never exceeds budget, quantity is a step multiple, notional plus fees never exceeds equity); ruff; mypy strict; no-float check.
- **Results:** All pass. tradecore coverage above 95% (see CI). Known answer: 10,000 USDT equity, entry 60,000, stop 58,800 -> 0.04166 BTC, 49.992 USDT at risk.
- **Security findings:** None.
- **Known limitations:** Long entries only (spot). Exposure caps, daily-loss and floor checks belong to the Sprint 4 risk service. The ceilings in `tradecore.config` restate the approved limits as a fail-closed guard; raising them needs an ADR and owner approval.
- **Outstanding dependencies:** None.
- **Next recommended task:** S1-07 metrics.

## 2026-12-03 S1-03 CI and security scans (issue #4)
- **Objective:** Every PR runs lint, types, tests with coverage gates and independent security scanners; a deliberately vulnerable branch fails.
- **Implementation completed:** `.github/workflows/ci.yml` with `quality`, `security` and the required `governance-checks` job, which fails unless both succeed. gitleaks, Bandit, pip-audit (locked deps), Semgrep (`p/python`, `p/secrets`, isolated and pinned). Coverage gate 95% on tradecore.
- **Files:** .github/workflows/ci.yml (replaces governance.yml), .github/scripts/governance_check.py (Bandit annotations), pyproject.toml, uv.lock
- **Tests executed:** Green run on PR #16: https://github.com/Nicky123-sud/automated-crypto-trading-platform/actions/runs/47001362744 . Canary PR #15 (shell=True, eval, hard-coded fake key): https://github.com/Nicky123-sud/automated-crypto-trading-platform/actions/runs/47001650050
- **Results:** Green run: all three jobs pass. Canary: `quality` failed at Ruff lint, `security` failed at Bandit, `governance-checks` failed because upstream failed. gitleaks did **not** flag the generic fake key (it ran and passed before Bandit); Ruff S105, Bandit and the governance script do. Semgrep did not run on the canary because the job stops at the first failure.
- **Security findings:** Semgrep 1.188.0 pins mcp 1.29.0 (CVE-2026-116686, CVE-2026-115563) and wcmatch 8.5.2 (CVE-2026-132276). Semgrep is kept out of project dependencies and runs in an isolated tool environment.
- **Known limitations:** CodeQL needs the owner to enable default setup in Settings. Trivy waits for S1-04 images; Checkov for S1-12 Terraform. Semgrep registry rules are not version-pinned. The canary branch `ci/4-canary-vulnerable` could not be deleted from this session (owner can delete it; PR #15 is closed, never merged).
- **Outstanding dependencies:** Owner enables CodeQL default setup.
- **Next recommended task:** S1-06 money core.

## 2026-12-03 S1-02 Tooling (issue #3)
- **Objective:** Pinned, reproducible Python and web tooling with strict linting and a local secret block.
- **Implementation completed:** uv workspace (Python 3.12, `uv.lock`) with `libs/tradecore` member; pnpm workspace with `pnpm-lock.yaml` and pinned pnpm; ruff and mypy strict; pre-commit with gitleaks (SHA-pinned), ruff, mypy and the governance check.
- **Files:** pyproject.toml, uv.lock, .python-version, libs/tradecore/, package.json, pnpm-workspace.yaml, pnpm-lock.yaml, .pre-commit-config.yaml, .gitignore, .github/scripts/governance_check.py (lint fixes only), docs/tooling-inventory.md, docs/evidence/sprint-1/S1-02-blocked-commit.txt
- **Tests executed:** `uv sync --locked`; `pnpm install`; `ruff check`, `ruff format --check`, `mypy` (strict), `pytest` (1 test); `pre-commit run --all-files`; commit with a planted fake token.
- **Results:** All checks pass. The planted-token commit was refused (gitleaks: 1 leak; ruff S105; governance check). Evidence file attached.
- **Security findings:** None.
- **Known limitations:** `pnpm install --frozen-lockfile` from a clean clone not yet run in CI (S1-03). The web workspace has no packages until Sprint 2.
- **Outstanding dependencies:** None.
- **Next recommended task:** S1-03 CI and security scans.

## 2026-12-03 Phase 0 closed
- **Objective:** Record the owner's approval of the Phase 0 package and the start of Sprint 1.
- **Implementation completed:** Decision A19; CLAUDE.md authorisation updated.
- **Files:** CLAUDE.md, docs/decision-register.md, docs/phase-0-readiness-report.md, docs/progress-register.md
- **Tests executed:** governance_check.py (see PR #1 CI).
- **Security findings:** None.
- **Known limitations:** GitHub security settings (section P) are the owner's to enable; not verifiable from this session.
- **Outstanding dependencies:** Owner's testnet key for the last step of S1-10.
- **Next recommended task:** Create the Sprint 1 issues; start S1-02.

## 2026-12-02 Phase 0: re-audit after the repository was made public
- **Objective:** Re-audit the now-public repository; configure `main` protection with GitHub Free features; update the Phase 0 report.
- **Implementation completed:** Full-history scan for secrets and personal data (clean). Added `governance-checks` CI job (stdlib only), SECURITY.md, the "Protect main" ruleset definition, public-repo rules in CLAUDE.md; updated the decision register (A11, A12, P15, O15, O16), tooling inventory, S1-01 and S1-03 drafts and the Phase 0 report (section P).
- **Files:** .github/workflows/governance.yml, .github/scripts/governance_check.py, SECURITY.md, docs/governance/main-ruleset.json, CLAUDE.md, docs/decision-register.md, docs/phase-0-readiness-report.md, docs/tooling-inventory.md, docs/blueprint/README.md, docs/sprint-1/issues/S1-01*, S1-03*
- **Tests executed:** governance_check.py locally: pass on the branch (45 files, 0 problems); negative test with a tracked `dry_run: false` file: fails as intended. CI result: see PR #1 checks.
- **Security findings:** No secrets, credentials or `.env` files in any commit. Personal data limited to the owner's name and handle (O15).
- **Known limitations:** This session cannot write repository settings: the ruleset, merge settings, secret scanning, private vulnerability reporting and Actions permissions must be applied by the owner. gitleaks could not be run here.
- **Outstanding dependencies:** Owner applies the ruleset and settings (report section P); decides O15 and O16.
- **Next recommended task:** After the ruleset is active and the package approved, create the Sprint 1 issues.

## 2026-12-02 Phase 0: repository readiness (Assignments A to H)
- **Objective:** Audit the repository and produce the Phase 0 readiness package. No Sprint 1 work.
- **Implementation completed:** Documentation and governance files only. GitHub labels (20) and milestones (10) created. No issues created.
- **Files:** docs/phase-0-readiness-report.md, docs/tooling-inventory.md, docs/sprint-1/ (README and 12 issue drafts), docs/source/ (original SDLC document), docs/blueprint/ (blueprint export), docs/decision-register.md, CLAUDE.md, .github/pull_request_template.md, .github/ISSUE_TEMPLATE/, .github/CODEOWNERS
- **Tests executed:** None (no code).
- **Security findings:** None in the repo. Governance gap: `main` cannot be protected on GitHub Free; accepted by the owner (A12) with process controls.
- **Known limitations:** Could not read branch protection, collaborators or Dependabot state from this session. Threat model, test strategy, runbooks and deployment guide still missing.
- **Outstanding dependencies:** Owner approval of the Phase 0 package, repo settings, O14, and approval to create the Sprint 1 issues.
- **Next recommended task:** Create the 12 Sprint 1 issues, then S1-01.

## 2026-12-02 Planning: documentation review package
- **Objective:** Assemble the owner's review package before final approval.
- **Implementation completed:** Documentation only. ADRs expanded with rationale and alternatives; full FR/NFR mapping; review package with authorisation statement and blockers.
- **Files:** docs/adr/ADR-001..008, docs/adr/README.md, docs/requirements-mapping.md, docs/review-package.md, docs/progress-register.md
- **Tests executed:** None (no code).
- **Security findings:** None. No credentials, configuration or code added.
- **Known limitations:** Architecture and Sprint 1 acceptance live in the planning blueprint; exported to the repository on approval.
- **Outstanding dependencies:** Owner's final approval; blockers 1-13 in docs/review-package.md.
- **Next recommended task:** S1-01 after approval.

## 2026-12-02 Planning: blueprint, amendments and repository scaffold
- **Objective:** Produce the readiness report and planning documents; prepare the repository.
- **Implementation completed:** Planning documents only. No application code.
- **Files:** README.md, CLAUDE.md, .gitignore, docs/decision-register.md, docs/adr/ADR-001..008, docs/progress-register.md
- **Tests executed:** None (no code).
- **Security findings:** None.
- **Known limitations:** Repository could not be created by Claude (GitHub access is scoped per session); owner creates it.
- **Outstanding dependencies:** Owner approval of decision register, architecture, ADRs and Sprint 1 acceptance criteria; Open items O1-O11.
- **Next recommended task:** S1-01 once approved.

## 2026-12-07 #122 (S3-01-F1): close a trade whose approved stop is missing
- **Objective:** Fail closed when a filled entry has no readable approved stop: exit the trade instead of leaving it on the -10% backstop alone (A35; READY marked by Claude Web on 7 Dec 2026, reported by the owner).
- **Implementation completed:** `TradeSignalStrategy.custom_exit` (final) returns `stop_missing` when the stored stop is missing, unreadable, not finite or not above zero, and on any error of its own; `_stored_stop` (final) reads it. `custom_stoploss` keeps the backstop until that exit fills and treats a stop of 0 or below as missing (it could otherwise widen beyond the backstop). Found while checking Freqtrade 2026.11's `should_exit`: `custom_exit` runs only while `use_exit_signal` is true, and `exit_profit_only` holds back a losing exit signal without calling it; the base therefore fixes `use_exit_signal = True` and `exit_profit_only = False`, the strategy guard refuses either change (FORBIDDEN_FLAGS), and the pre-start config guard refuses a config that overrides either (config wins over the strategy attribute). `custom_exit` and `_stored_stop` are in FORBIDDEN_OVERRIDES. The -10% backstop, risk limits, sizing and `dry_run` are unchanged. ADR-009 bypass table updated.
- **Files changed:** `engine/strategy/base.py`, `engine/strategy/guards.py`, `engine/guard/validate_config.py`, `engine/tests/test_strategy_guards.py`, `engine/tests/test_guard.py`, `engine/strategy/container_tests/test_base_in_freqtrade.py`, `docs/adr/ADR-009-freqtrade-entry-paths.md`, `docs/roadmap/BACKLOG.md`, this register.
- **Tests executed (local, Windows 10 + pinned image `freqtradeorg/freqtrade:2026.11@sha256:a12ed0f7…`, VERIFIED):** container suite inside the image: `Ran 40 tests ... OK`; statement coverage of `engine/strategy/base.py` measured with a stdlib tracer during that run (the image has no `coverage` package): 138 statements, 1 missed (the `TYPE_CHECKING`-only import) = 99.3%, against the 95% target. `pytest engine/tests`: 185 passed; `guards.py` 99%, `validate_config.py` 98%, `risk_client.py` 100% (branch coverage). Full `pytest --cov`: 1,491 passed, 5 skipped, 1 failed (`api/tests/auth/test_crypto.py::test_seal_and_open_round_trip`, Hypothesis deadline under local load; passed on rerun, 11 passed; unrelated to this change). `ruff check .`: all passed; `ruff format --check .`: clean; `mypy`: no issues in 88 files; no-float check: exit 0; Bandit on `engine/strategy engine/guard`: no issues; `governance_check.py`: 0 problems. CI: see the PR.
- **Results:** a trade with no stored stop, or a non-numeric stored stop, exits on the next candle with reason `stop_missing`, far inside the backstop (backtests); a valid stored stop never triggers it, and the existing 0.5% worst-case risk test still passes.
- **Security findings:** none open. Risk-boundary change: the bypass via exit flags is closed in the same PR.
- **Known limitations:** base.py coverage is measured by a stdlib tracer locally, not by CI (base.py is omitted from the CI coverage gate because it runs only in the image; adding coverage to the image or CI would be a CI change). Forbidding `exit_profit_only = True` removes that Freqtrade option for every strategy (OWNER DECISION REQUIRED only if a strategy ever needs it). External review (O7) still required before real capital.
- **Outstanding dependencies:** the owner's "merge N" (critical: risk boundary, strategy code that feeds orders). Unblocks S4-09 (#67) once merged.
- **Next recommended task:** after the A38 PR (#132) merges, S2-04 (#38), S2-05 and S2-06 (#40), once Claude Web refines them and marks them READY.

## 2026-12-07 S2-04 (#38): RBAC, deny by default; users lookup functions (migration 0004)
- **Objective:** Every route declares exactly one RBAC declaration, checked at start-up (deny by default); a permission matrix tested over every route x six principals x own/other account; `api_app` loses direct reads of `users` (review note on #38). READY marked by Claude Web on 7 Dec 2026 (A38 batch, PR #136).
- **Implementation completed:**
  - `tradeapi.rbac`: `Declaration` (public, pending, session, account_viewer, account_owner, platform_admin, platform_owner), `Principal`, the pure `decide()`, `requires(declaration)` (FastAPI dependency; after the rate limit and CSRF, re-reads session, user and membership on every request), `check_declarations()` (at app creation and in the lifespan; a route with none or two different declarations, or a route that cannot carry one, stops the app; FastAPI docs routes are the only exception), and `MATRIX`, written by hand and tested against `decide()`.
  - `tradeapi.db.account_tx` / `platform_tx`: set `app.user_id` with `app.account_id` or `app.scope = 'platform'` (never both) and re-check the membership or platform role inside the handler's transaction.
  - Every existing route declared: health, ready, csrf, login, logout `public`; totp `pending`; account, context `session`. `create_app(routers=...)` mounts the test-only probe routes. Cookie names moved to `tradeapi.auth.cookies`.
  - Migration 0004: `REVOKE SELECT ON users FROM api_app`; `auth_user_by_email(email)` and `auth_user_by_id(user_id)` (SECURITY DEFINER, fixed `search_path`, EXECUTE for `api_app` only; the id lookup never returns `password_hash` and returns nothing unless `user_id = app.user_id`). `sessions.py` uses them; `UserRow` lost `password_hash` (a separate `LoginUser` carries it on the login path only). 0003 frozen by hash.
  - Technical decisions (inside ADR-012): account declarations need the viewer context, so the admin context never reads account data even for an account the admin is a member of; the by-id parameter is named `user_id` because PostgreSQL forbids a parameter sharing a RETURNS TABLE column's name (the ticket wrote `id`).
- **Files changed:** `api/src/tradeapi/{app.py,db.py,health.py}`, `api/src/tradeapi/auth/{cookies.py,routes.py,sessions.py}`, `api/src/tradeapi/rbac/{__init__,roles,deps,matrix}.py`, `api/tests/rbac/{__init__,test_roles,test_startup_check,test_matrix}.py`, `api/tests/test_api_errors.py`, `db/migrations/versions/0004_users_lookup.py`, `db/tests/{test_users_lookup,test_isolation,test_migrations}.py`, `docs/security/SECURITY_CONTROLS.md` (section 5.2 and the generated matrix table), `docs/architecture/DATABASE_ARCHITECTURE.md`, `docs/roadmap/BACKLOG.md`, this register.
- **Tests executed (local, Windows 10; throwaway TimescaleDB 2.32.2-pg16 and Redis 8.12.0 containers, VERIFIED):** `pytest api/tests --cov=tradeapi --cov-fail-under=90`: 508 passed, coverage 98.22% (`rbac/roles.py`, `rbac/matrix.py`, `db.py` 100%, `rbac/deps.py` 97%); `test_matrix.py`: 168 matrix cases (14 routes x 6 principals x 2) plus failure modes; `pytest db/tests`: 174 passed (18 new for 0004, round trip to 0003, 0003 shape restored exactly); full `pytest --cov` with services: 1,994 passed, 99.09% against 95%; `ruff check .`, `ruff format --check .`: clean; `mypy`: no issues in 100 files; Bandit as CI runs it (`libs api .github/scripts`): no issues; `governance_check.py`: 0 problems. CI: see the PR.
- **Results:** all acceptance criteria have a test: matrix covers every route for every principal and own/other account; an undeclared route fails app creation; every other-account case is 403; platform principals see only the platform halt row and no account audit rows through `platform_tx`; `api_app` cannot `SELECT` from `users` and `auth_user_by_id` never returns `password_hash` or another user's row; the SECURITY_CONTROLS table matches `MATRIX`.
- **Security findings:** the S2-02/S2-03 review note (api_app could read every `password_hash`) is closed by 0004. No new finding open.
- **Known limitations:** no production route reads account data yet, so account and platform scopes are exercised through probe routes mounted only in tests. `auth_user_by_email` still lets `api_app` read any one user's hash by email (needed for login, as before). The step-up for owner actions is S2-05. External review (A7, O7) still required before real capital.
- **Outstanding dependencies:** the owner's "merge N" (critical: grants migration, auth). S2-06 (#40) follows on its own branch (migration 0005 revises 0004, so it is stacked on this PR).
- **Next recommended task:** S2-06 (#40), hash-chained audit log.

## 2026-12-07 S2-06 (#40): hash-chained audit log and verifier (migration 0005)
- **Objective:** Make `audit_log` tamper-evident: each row stores the hash of the previous row, computed in the database for every writer, with a verifier that finds the first edited, missing or reordered row; harden `actor_user_id` (review note on #40). READY marked by Claude Web on 7 Dec 2026 (A38 batch, PR #136).
- **Implementation completed:**
  - Migration `0005_audit_hash_chain` (revises 0004; 0001 to 0004 unchanged, 0004 now frozen by hash): `chain_seq`, `prev_hash`, `hash`; `audit_canonical` (every column, UTC microseconds, JSON array); `audit_chain_head` (one row, no grants); BEFORE INSERT trigger `audit_chain` (SECURITY DEFINER, fixed `search_path`) that locks the head `FOR UPDATE`, refuses supplied chain columns and non-integer JSON numbers, and chains every writer; backfill in `id` order under ACCESS EXCLUSIVE plus an `audit.chain.genesis` row; FK `actor_user_id -> users(id)`, aborting with the count on dangling rows; `record_auth_event` replaced (same signature and grants) to refuse an actor other than `app.user_id` when both are set. All `auth/routes.py` call sites already meet that rule (checked). The downgrade drops the chain and restores the 0003 function body byte for byte.
  - `python -m tradeapi.audit.verify` (`tradeapi.audit.verify`): owner connection only (exit 2 if the role is bound by RLS); exit 0 intact, 1 with the first broken `chain_seq` and reason (`edited`, `missing`, `reordered`, `head_mismatch`), 2 cannot verify; never prints `details` or the URL.
  - Technical decisions: reasons are checked in the order gap, link, content, so a swapped `chain_seq` reports `reordered` at the first moved row and a row rewritten with a recomputed hash is caught at the next row; the migration sets `row_security = off` locally so a non-superuser owner fails instead of silently skipping rows.
- **Files changed:** `db/migrations/versions/0005_audit_hash_chain.py`, `api/src/tradeapi/audit/{__init__,verify}.py`, `db/tests/test_audit_chain.py`, `db/tests/test_migrations.py`, `api/tests/test_audit_verify.py`, `api/tests/auth/test_audit_chain_api.py`, `docs/architecture/DATABASE_ARCHITECTURE.md`, `docs/security/SECURITY_CONTROLS.md`, `docs/operations/RUNBOOK.md` (8.1), `docs/roadmap/BACKLOG.md`, this register.
- **Tests executed (local, Windows 10; throwaway TimescaleDB 2.32.2-pg16 and Redis 8.12.0, VERIFIED):** `pytest db/tests`: 216 passed (chain: both writers, canonical form covers every column, UTC rendering, supplied columns and floats refused, grants on `audit_log` and `audit_chain_head`, unknown and mismatched actor refused, failed insert leaves the head unchanged, tamper cases `edited` details, `edited` actor_user_id, recomputed-hash edit, deleted middle row, deleted last row, swapped `chain_seq`, moved head, 50 parallel inserts, backfill plus genesis, abort on a dangling actor, CLI exit codes; migrations: round trip via 0004, 0004 shape restored exactly); `pytest api/tests --cov=tradeapi`: verifier 98%; full `pytest --cov` with services: 2,052 passed, 99.09%; `ruff`, `ruff format`, `mypy` (106 files): clean; Bandit as CI runs it: no issues; `governance_check.py`: 0 problems. Verifier on a database holding 136 S2-03 auth rows: `audit chain intact: 137 rows`, exit 0.
- **Results:** every acceptance criterion has a test: each tamper case detected at the right row, application roles cannot UPDATE or DELETE `audit_log` and have no privilege on `audit_chain_head`, `record_auth_event` refuses unknown and mismatched actors, existing rows chained, 50 concurrent inserts leave a valid chain. An audit failure during login fails closed (500, nothing half-written).
- **Security findings:** the review note on #40 (any `actor_user_id` accepted, not covered by integrity) is closed. No new finding open.
- **Known limitations:** rows written before 0005 are attested only from the migration onward; a superuser who rewrites the whole chain and the head is not detected until head anchoring (S7-04); every audit insert is serialised on the head row (acceptable at audit volume). The verifier is run by hand or in tests; scheduling it is not in scope. External review (A7, O7) still required before real capital.
- **Outstanding dependencies:** the owner's "merge N" for #137 first, then this PR (critical: SECURITY DEFINER function replaced, downgrade drops columns). After #137 squash-merges, this branch is rebased onto `main`.
- **Next recommended task:** S2-05 (#39) once the owner decides on `py_webauthn` and the two physical keys and Claude Web refines it; otherwise the next ticket Claude Web marks READY.

## 2026-12-07 S2-05 (#39): owner step-up with a hardware key (WebAuthn), migration 0006; A39 recorded
- **Objective:** Per-action Owner step-up with FIDO2 hardware keys: several keys per user (primary and backup), registration, challenges bound to the action and payload, expiry, signature, origin and RP ID checks, revocation and recovery; no private key material on the server; tests with simulated authenticators that weaken no check (owner decision 7 Dec 2026, 15:15 UTC, recorded as A39). READY marked by Claude Web on 7 Dec 2026 (A38; reported by the owner). The web UI is S2-05b, not this ticket.
- **Implementation completed:**
  - Dependency `webauthn==3.0.1` (approved, A39), locked with hashes; transitive `cbor2` 6.3.0, `pyasn1` 0.6.5, `pyasn1-modules` 0.4.2, `pyopenssl` 26.5.1; `cryptography` unchanged at 50.0.2. Tooling inventory updated.
  - Migration `0006_webauthn_stepup` (revises 0005; 0005 frozen by hash): credential metadata and revocation, `webauthn_challenges`, forced RLS on `app.user_id` for both tables, narrowed `api_app` grants (no DELETE; no UPDATE of a public key, an ID or an owner), nothing for `trading_app`; aborts if `webauthn_credentials` has rows; the downgrade restores the 0005 shape and the 0003 grants exactly.
  - `tradeapi.owner`: `ceremony` (py_webauthn with UV required, ES256 and EdDSA only, attestation `none`, the RP ID and origins from settings only, the sign count checked after the signature), `store` (atomic single-use challenge consumption with every binding in the WHERE clause), `stepup` (`step_up(action)` dependency after RBAC; typed confirmation checked before the challenge is touched; every outcome audited last in the transaction), `routes` (register options/verify, list, revoke, owner challenge, `owner/ping` in local and test only). Settings `WEBAUTHN_RP_ID`, `WEBAUTHN_ORIGINS`, `WEBAUTHN_RP_NAME` with production validation; unset means the routes answer 503. Recovery: `bootstrap_owner webauthn-reset --email`.
  - Technical decisions inside the ticket: a binding mismatch (other payload, action, session, user or account) consumes nothing, so only the exact bound request can use a challenge; the further-key step-up is bound to the new key's label; `db/tests/conftest.py` clears test WebAuthn rows before the migration round trips, because the API tests that run first in the same session (CI `quality` job) leave test keys and 0006 refuses to upgrade over existing rows.
- **Files changed:** `api/pyproject.toml`, `uv.lock`, `api/src/tradeapi/{app,settings,bootstrap_owner}.py`, `api/src/tradeapi/auth/audit.py`, `api/src/tradeapi/owner/{__init__,ceremony,store,stepup,routes}.py`, `db/migrations/versions/0006_webauthn_stepup.py`, `api/tests/owner/{__init__,conftest,soft_authenticator,test_registration,test_stepup,test_revoke_and_recovery}.py`, `api/tests/test_owner_ceremony.py`, `api/tests/{test_api_settings,rbac/test_startup_check}.py`, `db/tests/{conftest,test_webauthn,test_isolation,test_migrations}.py`; docs: decision register (A39), tooling inventory, SECURITY_CONTROLS (5.3), SECRETS_MANAGEMENT (4), THREAT_MODEL (S1, R1, E7), ADR-012 (implementation note), DATABASE_ARCHITECTURE, RUNBOOK (6.3), DEVELOPMENT_SETUP, BACKLOG, this register.
- **Tests executed (local, Windows 10; throwaway TimescaleDB 2.32.2-pg16 and Redis 8.12.0, VERIFIED):** full `pytest --cov` with services (API then database tests in one session, as CI): 2,261 passed, 99.09% against 95%; `pytest api/tests/owner api/tests/test_owner_ceremony.py --cov=tradeapi.owner --cov-branch --cov-fail-under=95`: 97 passed, 95.79%; `pytest api/tests --cov=tradeapi --cov-fail-under=90`: 694 passed, 97.67%; RBAC matrix: 240 cases (20 routes x 6 principals x 2); `ruff check .`, `ruff format --check .`: clean; `mypy`: no issues in 120 files; Bandit as CI runs it: no issues (asserts replaced by explicit checks, SQL written as literals); `pip-audit --strict` on the locked export: no known vulnerabilities; `governance_check.py`: 0 problems.
- **Results:** every row of the ticket's failure-mode table has a passing test (origin, http origin, RP ID, signature, other key, UV, UP, client data type; expired, replayed, other session, other user, other account, other action, other payload; confirmation missing or wrong; revoked key; sign-count regression audited with the key kept; last key 409; audit or database error fails closed; production settings refused). Primary and backup keys register, list and revoke; ES256 and EdDSA both work.
- **Security findings:** none open. The simulated authenticator signs genuinely; no check is disabled in tests.
- **Known limitations:** attestation `none` (no authenticator-model proof; AAGUID stored for review); physical keys not yet verified (A39 item 6: before S6-02 and G3); no real Owner action uses `step_up` yet (Phases 3, 4, 6, 8); expired challenge rows are not cleaned up yet (S6 housekeeping); the compose file does not pass the WebAuthn settings (S2-05b adds the web origin). External review (A7, O7) still required before real capital.
- **Outstanding dependencies:** the owner's "merge N" (critical: auth and crypto, migration with RLS and grants, new dependency).
- **Next recommended task:** the next ticket Claude Web marks READY (S2-05b after S2-09; S2-07 in the Phase 2 track).

## 2026-12-07 Second batch marked READY by the owner; TD-09 (#142): login hash residual risk
- **Objective:** Record the owner's READY marks for the second batch (BACKLOG, ticket files, issue labels) and complete TD-09: one residual-risk entry in SECURITY_CONTROLS.
- **Implementation completed:** BACKLOG and the eight ticket files say READY (owner, 7 Dec 2026, A38); label `status:ready` created and applied to #142, #141, #42, #43, #58, #135, #49, #59. Difference named: A38 says Claude Web marks a batch READY; here the owner marked it directly, which the owner may do as the only authority; recorded as the owner's mark. S2-08 (#42), S2-09 (#43) and S3-03 (#49) are stopped at the ticket stage under A38: S2-07 (#41) and S3-02 (#48) are REFINED but not READY and have no PR to merge or stack on, so they also keep `status:blocked`. TD-09: SECURITY_CONTROLS gains a residual-risks section with R-1 (a compromised API process can fetch a known email's Argon2id hash through `auth_user_by_email`): why it stays, limiting controls, the external review, and the not-planned option of moving verification into the database or an auth service.
- **Files changed:** `docs/security/SECURITY_CONTROLS.md`, `docs/roadmap/BACKLOG.md`, eight ticket files under `docs/roadmap/issues/`, this register.
- **Tests executed:** `python .github/scripts/governance_check.py`: see the PR (docs only).
- **Results:** TD-09 acceptance criteria met (entry present; governance checks pass in CI).
- **Security findings:** none new; R-1 recorded as an accepted residual risk.
- **Known limitations:** none for TD-09.
- **Outstanding dependencies:** OWNER DECISION REQUIRED to unblock S2-08, S2-09 and S3-03: mark S2-07 (#41) and S3-02 (#48) READY (both REFINED in PR #144), or change the order.
- **Next recommended task:** TD-08 (#141), then TD-01, TD-05, S4-01.

## 2026-12-07 S4-01 (#59): ADR-011, exchange as source of truth; reconciliation model
- **Objective:** Decide which record of trading state wins (exchange, Freqtrade's database, our orders/fills/ledger) and how the others reconcile, as numbered, testable rules for S4-12.
- **Implementation completed:** `docs/adr/ADR-011-source-of-truth.md` (Provisional) with status, context, decision (rules R1 to R7), rationale, alternatives and consequences, and a Mermaid diagram. Tolerances are Decimal rules: in flight under 10 s, one `LOT_SIZE.stepSize`, `10^-8` quote asset for fees; stale after 120 s. Unexplained differences raise L2 for that account only; an unreachable exchange is stale (L1), never "no difference". Register row A41 (Provisional; A39 and A40 come with PR #145). ADR index and RISK_ENGINE_ARCHITECTURE point to it.
- **Files changed:** `docs/adr/ADR-011-source-of-truth.md` (new), `docs/adr/README.md`, `docs/decision-register.md`, `docs/architecture/RISK_ENGINE_ARCHITECTURE.md`, this register.
- **Tests executed:** `python .github/scripts/governance_check.py` (local; CI in the PR). Documentation only.
- **Results:** acceptance criteria met: six ADR parts, Provisional, rules numbered, register row added.
- **Security findings:** none; the ADR defines the L2 trigger for an unexplained balance (ADR-007).
- **Known limitations:** tolerances are proposals inside the ADR; changing them needs the owner. The ADR stays Provisional until the owner approves it in writing.
- **Outstanding dependencies:** the owner's "merge N" (critical: decision-register row).
- **Next recommended task:** the batch is otherwise worked through; S2-08, S2-09 and S3-03 wait for S2-07 and S3-02 (OWNER DECISION REQUIRED).

## 2026-12-07 TD-05 (#135): measure and gate `engine/strategy/base.py` coverage in CI
- **Objective:** Replace the local, NOT VERIFIED 99.3% figure for `base.py` (stdlib tracer, PR #133) with a CI measurement inside the pinned Freqtrade image, gated at 95% statement plus branch.
- **Implementation completed:** The `stack` job's container-test step now installs `coverage==7.18.0` (the `uv.lock` version) into `/tmp` of the throwaway test container from `engine/strategy/container_tests/requirements-coverage.txt` (`--require-hashes --only-binary=:all: --no-deps`; the manylinux x86_64 wheel for CPython 3.14, the image's Python as found by the first CI run (a hash mismatch, failing closed as intended), hash from PyPI's JSON for 7.18.0), runs the same 40 container tests under `coverage run --branch --source=/opt/engine/strategy`, then `coverage report --include='*/engine/strategy/base.py' --fail-under=95 --show-missing`; the report lines go to the job summary. The bot's image digest is unchanged; the host `quality` job keeps its omit. Tooling inventory and TESTING_STRATEGY updated.
- **Files changed:** `.github/workflows/ci.yml` (one step), `engine/strategy/container_tests/requirements-coverage.txt` (new), `docs/tooling-inventory.md`, `docs/development/TESTING_STRATEGY.md`, this register.
- **Tests executed:** YAML parses; `governance_check.py`: 0 problems (local). The container run: CI `stack` job (Docker Desktop unresponsive on this machine). The first CI run refused the wheel on a hash mismatch (the image runs CPython 3.14), failing closed as designed; the cp314 wheel is now pinned.
- **Results (CI, run 47890415698, VERIFIED):** `Ran 40 tests ... OK`; `/opt/engine/strategy/base.py  155 stmts, 0 miss, 34 branches, 1 partial, 99%` (missing `243->exit`), gate 95% passed. This replaces the NOT VERIFIED 99.3% local-tracer figure of the #122 entry (PR #133).
- **Security findings:** none; the new install is hash-pinned and limited to the test container.
- **Known limitations:** the deliberate "lower coverage below 95% fails the step" check is not run locally (no Docker here); the gate is the standard `--fail-under` exit code.
- **Outstanding dependencies:** the owner's "merge N" (critical: CI workflow and a test-time package install).
- **Next recommended task:** S4-01 (#59).

## 2026-12-07 TD-02 (#113): log redaction for name=value secrets and signature
- **Objective:** Close the redaction gap found in the S2-01 review: secrets written as `name=value` in free text, and no rule for `signature`.
- **Implementation completed:** `tradeapi.logging`: the sensitive pattern adds `signature`, `credential`, `assertion`, `clientDataJSON` and `attestationObject` (the last three as defence in depth for S2-05, which does not log them); `scrub_text` also masks the value of any `name=value` / `name: value` pair whose name matches, in URLs, form bodies, JSON-ish text, messages and tracebacks (over-redaction accepted, never under-redaction; an already masked value is left alone); if redaction itself fails, the line is replaced by a fixed `log_redaction_error`. The processor stays after exception formatting.
- **Files changed:** `api/src/tradeapi/logging.py`, `api/tests/test_api_logging.py`, this register.
- **Tests executed (local, VERIFIED):** `pytest api/tests/test_api_logging.py`: 49 passed; the same new tests run against `main`'s `logging.py`: 17 failed (every evidence row, the new names, the property test, the query-string test and the redaction-failure test), so each closes a real gap. Found on `main` by the new query-string test: a request with `?apiKey=...&signature=...` leaked both values into the log. `ruff`, `ruff format`, `mypy`: clean.
- **Results:** every evidence row of the ticket is masked; existing logging tests unchanged and passing.
- **Security findings:** the query-string leak above, closed here.
- **Known limitations:** words such as `keys` in free text are over-redacted (accepted by the ticket).
- **Outstanding dependencies:** none; non-critical (logging only): self-merge when CI is green and the branch is current (owner's instruction, 7 Dec 2026).
- **Next recommended task:** S2-08 (#42), stacked on S2-07 (#153).

## 2026-12-07 S3-02 (#48): realism layer, pessimistic fill rules
- **Objective:** Re-simulate fills from a Freqtrade backtest's order intents with pessimistic rules, so results are not flattered by idealised execution (ADR-005). READY: owner and Claude Web, 7 Dec 2026 (A38).
- **Implementation completed:** New workspace member `backtest/` (depends only on `tradecore`). `backtest.intents.from_freqtrade` reads the export with `parse_float=Decimal`; a missing or mis-shaped field raises `IntentFormatError` naming it; short trades refused; stop exit reasons map to a stop exit. `backtest.fills.simulate` applies the rules (each its own function): trade-through by one tick for limits, next-candle entries, market at next open, stop at the stop or gap open, stop before target, only the stop live in the entry candle, `SymbolRules` rounding against the trader, minimums rejected, missing candle `no_data`, `open_at_end` when data ends. `backtest.costs`: `CostModel` protocol and `NoCost` (`cost_model="none"`). `to_json` is deterministic (sorted keys, Decimal strings). A container test runs a real export in the pinned Freqtrade image and parses it (field-name check). No-float check, coverage source, mypy and test paths extended to `backtest/`. Public-repo rule (A32): synthetic fixtures only.
- **Files changed:** `backtest/pyproject.toml`, `backtest/src/backtest/{__init__,intents,fills,costs}.py`, `backtest/tests/{test_intents,test_fills,test_fill_properties}.py`, `backtest/tests/fixtures/freqtrade_result.json` (synthetic), `engine/strategy/container_tests/test_freqtrade_export.py`, `pyproject.toml`, `uv.lock`, `.github/workflows/ci.yml` (no-float path; read-only mount of `backtest/src` into the stack test container), `.pre-commit-config.yaml`, `docs/adr/ADR-005-backtest-realism-layer.md`, `docs/architecture/EXCHANGE_INTEGRATION.md`, this register.
- **Tests executed (local, VERIFIED unless noted):** `pytest backtest/tests --cov=backtest --cov-branch --cov-fail-under=95`: 57 passed, 99.63% (one fixture test per rule; Hypothesis: never better than the limit or the stop, rounding never adds quantity, byte-identical output); `ruff`, `ruff format`, `mypy` (127 files): clean; no-float on `backtest/src`: exit 0. The container export test: CI `stack` job only (no Docker here), NOT VERIFIED locally.
- **Results:** see the PR's CI.
- **Security findings:** none.
- **Known limitations:** partial fills are not modelled (ADR-005); the entry window is a parameter (default one candle) whose calibration is S7-01; `NoCost` only until S3-03.
- **Outstanding dependencies:** the owner's "merge N" (critical: financial calculation, CI line).
- **Next recommended task:** TD-06 (#139).
- **Owner follow-up (8 Dec 2026):** CI `quality` job gains a separate gate, `pytest backtest/tests --cov=backtest/src --cov-branch --cov-fail-under=95`, independent of the 95% `tradecore` gate. `backtest/src` (not the bare name) because coverage reads `backtest` as the directory and would count the test files (local: 99.66% with them, 99.32% without). Stack job: the read-only `backtest/src` mount is on its own continued line. Local (VERIFIED): new gate 62 passed, 99.32%; `ruff`, `mypy` (145 files), governance check: clean. CI: see the PR.
- **Review fixes (8 Dec 2026, Claude Web):** (1) `pyproject.toml` no longer adds `backtest` to `[tool.coverage.run] source` (it diluted the 95% `tradecore` gate); backtest coverage is cited from CI run 47924348599 (`eec323d`, `quality` job): `fills.py` 99% (line 60), `intents.py` 100%, `costs.py` 100%. (2) Slow loop: the exit target and entry limit are rounded once per intent, not per candle, and each pair's candles are indexed once per `simulate` call with their last open time (was a full `max()` scan per intent). New tests count the calls and fail on the old code (3 failed), pass on the new: `pytest backtest/tests`: 62 passed (local, VERIFIED); `ruff`, `ruff format`, `mypy` (127 files): clean.

## 2026-12-07 S2-07 (#41): public live-price relay through Redis
- **Objective:** Stream public BTC/USDT, ETH/USDT and BNB/USDT prices from the exchange's market-data WebSocket into Redis and on to signed-in browsers, with an honest stale flag. READY: owner and Claude Web, 7 Dec 2026 (A38).
- **Implementation completed:**
  - `engine/marketfeed`: parses `@bookTicker` (bid, ask; no event time) and `@miniTicker` (last, event time `E`) from `wss://data-stream.binance.vision`; publishes `{symbol, bid, ask, last, exchange_ts, received_ts, source: "public"}` with prices as the exchange's strings to `prices.<SYMBOL>` and `prices:last:<SYMBOL>`; drops and counts unknown symbols and malformed frames; never publishes a partial quote; reconnects with capped jittered backoff (1 s to 60 s, integer milliseconds, `secrets` jitter); a Redis outage is logged and the feed continues.
  - `tradeapi.market.ws`: `GET /api/v1/ws/prices`, declaration `session`; closed before accept with 4401 (no session) or 4403 (Origin not in `WEB_ORIGINS`, or a sixth socket for the session); relays `prices.*` with `stale` computed by the relay (> 30 s); heartbeat per pair every 5 s from the last value, `unavailable` when a pair has none or Redis is down (never a zero, never an unflagged old price).
  - RBAC: WebSocket routes now carry declarations (`check_declarations` keys them `WS <path>`); a refused WebSocket closes with 4401/4403 instead of the JSON error body. The RBAC matrix includes the WebSocket route.
  - New setting `WEB_ORIGINS` (https only in production). `redis` (already locked at 8.2.0) added to the root member. Compose service `marketfeed` under an opt-in profile (CI never contacts Binance). The no-float check now also covers `engine/marketfeed` and `tradeapi/market` (CI and pre-commit).
- **Files changed:** `engine/marketfeed/{__init__,__main__,binance_public}.py`, `engine/marketfeed/Dockerfile`, `engine/tests/test_marketfeed.py`, `engine/tests/fixtures/marketfeed_frames.jsonl` (12 public frames), `api/src/tradeapi/market/{__init__,ws}.py`, `api/src/tradeapi/{app,settings}.py`, `api/src/tradeapi/rbac/deps.py`, `api/tests/test_market_ws_unit.py`, `api/tests/market/test_ws_prices.py`, `api/tests/rbac/{test_matrix,test_startup_check}.py`, `api/tests/test_api_settings.py`, `infra/compose/compose.yaml`, `.github/workflows/ci.yml` (no-float paths), `.pre-commit-config.yaml`, `pyproject.toml`, `uv.lock`, `docs/architecture/EXCHANGE_INTEGRATION.md`, `docs/development/DEVELOPMENT_SETUP.md`, this register.
- **Tests executed (local, VERIFIED unless noted):** `engine/tests/test_marketfeed.py`: 26 passed (recorded frames prove bookTicker has no `E`); `api/tests/test_market_ws_unit.py`: 16 passed (stale at 30 000 ms false, 30 001 and 31 000 ms true; 4401 without a session); full API and engine suites without services: all passed except the known Hypothesis deadline flake in `test_crypto.py` under local load; `ruff`, `ruff format`, `mypy` (126 files): clean; no-float check on the new packages: exit 0. Real-services tests (`api/tests/market/test_ws_prices.py`: price within 1 s, stale within 31 s, origin 4403, sixth socket 4403, signed-out 4401) and the RBAC matrix WebSocket cases: CI only, NOT VERIFIED locally (Docker Desktop unresponsive on this machine).
- **Results:** see the PR's CI.
- **Security findings:** none. The WebSocket's CSRF protection is the Origin allow-list (fail closed when unset).
- **Known limitations:** the 24-hour local run (connect and reconnect counts) is owner-machine evidence and not yet done; staleness does not yet pause trading (S4-06).
- **Outstanding dependencies:** the owner's "merge N" (critical: exchange integration, RBAC change, CI no-float paths).
- **Next recommended task:** S3-02 (#48).
- **Review fixes (8 Dec 2026, Claude Web):** the PR says `Refs #41`, not `Closes #41` (VERIFIED: GitHub lists no closing issue for #153); #41 stays open until the 24-hour local run is done. `main` merged in; the RBAC matrix conflict kept both sides (this PR's WebSocket probes and TD-08's ledger probes). Local: `ruff`, `mypy` (129 files) clean; `pytest api/tests` without services: 374 passed, 7 skipped (the matrix runs in CI).

## 2026-12-07 S2-08 (#42): read-only market, portfolio, halt and metrics endpoints
- **Objective:** Typed read endpoints for candles, prices, portfolio, metrics and halt state, each value carrying its source so simulated data is never shown as live (A40). READY: owner and Claude Web, 7 Dec 2026 (A38). **Stacked on S2-07 (#153)**, which is not merged yet; `GET /api/v1/prices` reads its Redis keys.
- **Implementation completed:** `tradeapi.market.routes` (candles: `session`, approved pairs and timeframes only, `from < to` with time zones, at most 5,000 rows then `next_from`, empty range `unavailable`; prices: Redis `prices:last:*` with the 30 s stale rule, `unavailable` per pair when missing or Redis is down). `tradeapi.account.routes` (`account_viewer`): halt (account row through `account_tx`, platform row through the new `platform_read_tx`, both `live`); portfolio and metrics from the local dry-run bot, `simulated` only for `FREQTRADE_DRYRUN_ACCOUNT_ID`, otherwise `unavailable` with a reason and every number `null`. `tradeapi.freqtrade_client`: stdlib HTTP, 2 s timeout, Basic auth from settings, `parse_float=Decimal`, fixed credential-free failure reasons. New settings `FREQTRADE_DRYRUN_ACCOUNT_ID`, `FREQTRADE_API_URL`, `FREQTRADE_API_USERNAME`, `FREQTRADE_API_PASSWORD`. `api/openapi.json` generated by `api/scripts/export_openapi.py`, guarded by a pytest contract test (no workflow change for that). No-float check extended to the new modules (CI and pre-commit).
- **Files changed:** `api/src/tradeapi/{app,settings,db,freqtrade_client}.py`, `api/src/tradeapi/market/routes.py`, `api/src/tradeapi/account/{__init__,routes}.py`, `api/scripts/export_openapi.py`, `api/openapi.json`, `api/tests/{test_read_endpoints_unit,test_openapi_contract,test_api_settings}.py`, `api/tests/read/test_read_db.py`, `api/tests/rbac/test_startup_check.py`, `.github/workflows/ci.yml` and `.pre-commit-config.yaml` (no-float paths), `docs/architecture/SYSTEM_ARCHITECTURE.md`, `docs/development/DEVELOPMENT_SETUP.md`, this register.
- **Tests executed (local, VERIFIED unless noted):** API tests without services: 387 passed (33 new read-endpoint tests: unbound and failing bots give null numbers, exact Decimal strings, metrics `unavailable` without closed trades, 422 for other scopes and bad candle requests, per-pair price labels, Redis down, the Freqtrade client's Decimal parsing and fixed failure reasons, and a scan that no unavailable response contains a number); OpenAPI contract test: passed; `ruff`, `ruff format`, `mypy` (134 files): clean; no-float on the new modules: exit 0. Database tests (candles 5,000-row paging and `next_from`, empty range, halt account versus platform rows, another account's halt never returned even with its id in a parameter) and the RBAC matrix cases for the new routes: CI only, NOT VERIFIED locally (no Docker here).
- **Results:** see the PR's CI.
- **Security findings:** none. The Freqtrade password is a `SecretStr`, sent only as Basic auth, never logged.
- **Known limitations:** metrics sample equity at each closed trade (labelled in `basis`), not on a fixed calendar; testnet and live sources come later (S4, S8).
- **Outstanding dependencies:** S2-07 (#153) merges first; then the owner's "merge N" (critical because the CI no-float line changed).
- **Next recommended task:** S3-03 (#49), stacked on S3-02 (#154).

## 2026-12-08 S2-08 (#42) review fixes (PR #158)

- **Objective:** Claude Web review: metrics were always `unavailable` on a real bot, and only the first 500 trades were read.
- **Implementation completed:** `account/routes.py`: `utc()` reads a Freqtrade date without a time zone as UTC and converts an aware one to UTC (documented in the module and SYSTEM_ARCHITECTURE section 5). `_all_trades()` follows `offset` in pages of 500 until the bot's `total_trades`; a short or empty page, a `total_trades` that changes during the read, or more than 100,000 trades gives `unavailable` with reason `trade history incomplete` and every number null. Trades are sorted by parsed exit time; `period_start` is the earliest entry.
- **Files changed:** `api/src/tradeapi/account/routes.py`, `api/tests/test_read_endpoints_unit.py`, `docs/architecture/SYSTEM_ARCHITECTURE.md`, this register.
- **Tests executed:** `pytest api/tests` (no services): 427 passed, 7 skipped (service tests run in CI). New: a closed trade in Freqtrade's own `/api/v1/trades` shape with naive dates gives `simulated` with exact Decimals; `utc()` on naive, `Z` and `+02:00`; 1,203 trades read as offsets 0, 500, 1000; short, empty-page, over-cap and changing histories are `unavailable` with null numbers; malformed pages are `bot answered unexpected data`.
- **Results:** VERIFIED locally. The old parsing raised `MoneyError: trade times must be timezone-aware` on a naive Freqtrade date (VERIFIED, reproduced). CI: see the PR.
- **Security findings:** none. `ruff`, `ruff format`, `mypy` (73 files) clean.
- **Known limitations:** NOT VERIFIED against a running Freqtrade bot (no Docker on this machine); the payload shape follows Freqtrade's REST schema.
- **Outstanding dependencies:** owner "merge 158" after #153.
- **Next recommended task:** S3-02 (#154) review fixes.

## 2026-12-07 TD-04 (#134): guard the exit path
- **Objective:** Make sure no strategy can block, delay or re-price an exit, including the fail-closed `stop_missing` exit and the stop-loss (review of PR #133).
- **Implementation completed:** `confirm_trade_exit` and `custom_exit_price` join `FORBIDDEN_OVERRIDES` (the base keeps Freqtrade's defaults: accept every exit, use the proposed rate). New `FORBIDDEN_ATTRIBUTES` (`order_types`, `order_time_in_force`, `unfilledtimeout`): any definition in a subclass or a mixin before the base is refused at class creation, whatever the value. The pre-start config guard refuses a config that sets any of the three keys (Freqtrade lets the config override them). ADR-009 bypass-table row added.
- **Files changed:** `engine/strategy/guards.py`, `engine/guard/validate_config.py`, `engine/tests/test_strategy_guards.py`, `engine/tests/test_guard.py`, `engine/strategy/container_tests/test_base_in_freqtrade.py`, `docs/adr/ADR-009-freqtrade-entry-paths.md`, this register.
- **Tests executed (local, VERIFIED unless noted):** `pytest engine/tests`: 212 passed (each new name refused directly and in a mixin, every value of each order setting refused, config keys refused); `ruff`, `ruff format`, `mypy` (120 files): clean; no-float on `guards.py`: exit 0. Container tests (a strategy that vetoes exits cannot be imported; each order setting refused in the pinned image; the existing tests still pass): CI `stack` job only, NOT VERIFIED locally (no Docker here).
- **Results:** see the PR's CI.
- **Security findings:** the exit-veto and order-type bypasses are closed before any concrete strategy exists.
- **Known limitations:** none.
- **Outstanding dependencies:** the owner's "merge N" (critical: strategy code that feeds orders).
- **Next recommended task:** TD-02 (#113).
- **Review fixes (8 Dec 2026, Claude Web):** a mixin listed *after* the base (`class S(TradeSignalStrategy, Mixin)`) could still set `unfilledtimeout`, because the guard stopped at the base in the MRO and the base leaves that name to Freqtrade. `check_strategy_class` (run from the base's `__init_subclass__`) now checks every class in the MRO except the base and its own parents, which also covers the exit callbacks the base leaves at Freqtrade's defaults. New unit tests (after-base mixin with `unfilledtimeout`; every forbidden name; a mixin subclassing the base's parent; a harmless mixin accepted) and an in-image `ContractTests` case. Local (VERIFIED): `pytest engine/tests`: 238 passed; the new guard tests on the old `guards.py`: 25 failed; `ruff`, `ruff format`, `mypy` (120 files): clean. The in-image test runs in CI's `stack` job only.

## 2026-12-07 TD-08 (#141): RBAC probes for the capital ledger
- **Objective:** Prove at the HTTP and database level that a platform admin and another account's user cannot read an account's capital ledger, and require later per-account tables to join the probes in the PR that creates them.
- **Implementation completed:** The RBAC matrix world seeds a ledger row in every account involved; the account and platform probe routes each try `SELECT ... FROM capital_ledger` inside a savepoint and report what they can read. The matrix asserts **permission denied (SQLSTATE 42501)** in both scopes, with a comment saying what to assert instead if a future migration grants `api_app` SELECT. Database tests: `trading_app` sees only account A's rows with `app.account_id` = A, only B's with B, none with nothing set and none in the platform scope; `api_app` is denied in every scope. S2-14, S4-10, S4-12 and S4-13 each gain the acceptance line "The new per-account tables join the RBAC probes and the cross-account database test in this PR (TD-08, #141)". No grant, policy or migration changed.
- **Files changed:** `api/tests/rbac/test_matrix.py`, `db/tests/test_isolation.py`, the S2-14, S4-10, S4-12 and S4-13 ticket files, this register.
- **Tests executed:** `ruff check .`: all passed; `ruff format`: clean; `mypy`: no issues in 106 files (local, VERIFIED). The database and HTTP tests run in CI (`quality` and `database` jobs): NOT VERIFIED locally, because Docker Desktop on this machine stopped responding (low memory); CI is the evidence, see the PR.
- **Results:** see the PR's CI.
- **Security findings:** none; the ledger was already closed to `api_app` (0002), now asserted.
- **Known limitations:** orders, balances and exchange-key tables do not exist yet; they join the probes in their own PRs (acceptance line added).
- **Outstanding dependencies:** Claude Web's review recommendation (A34 gate 1; not docs-only), then self-merge.
- **Next recommended task:** TD-01 (#58).

## 2026-12-07 TD-06 (#139): audit rows last; `lock_timeout` on the audit chain head
- **Objective:** Stop one slow transaction from blocking every audit writer through the chain-head lock (S2-06 review).
- **Implementation completed:** `tradeapi.auth.audit.record` runs `SET LOCAL lock_timeout = '2s'` before the insert; SQLSTATE 55P03 becomes `ApiError` 503 `audit_busy` with `Retry-After: 1` (new optional fixed headers on `ApiError`), logged as `audit_lock_timeout`, and the transaction rolls back. Every audit-writing path now writes its audit rows last: `_totp_failed` checks the lockout and revokes the pending session before auditing; `/login`'s failure path checks the lockout before its audits; `/account` reads the database clock before its audit; `/logout` revokes both tokens, then audits; WebAuthn `register/verify` re-reads the new key before its audit. The other paths (login success, TOTP success, context switch, step-up, revocation, owner bootstrap) already ended with the audit. CODING_STANDARDS rule added; DATABASE_ARCHITECTURE note.
- **Files changed:** `api/src/tradeapi/auth/{audit,routes}.py`, `api/src/tradeapi/errors.py`, `api/src/tradeapi/owner/routes.py`, `api/tests/auth/test_audit_lock_timeout.py`, `db/tests/test_audit_chain.py`, `docs/development/CODING_STANDARDS.md`, `docs/architecture/DATABASE_ARCHITECTURE.md`, this register.
- **Tests executed:** local `ruff`, `ruff format`, `mypy` (121 files): clean; API tests without services: pass. The held-lock tests (database: a writer fails with 55P03 in 1.5 to 3.5 s; API: failed login, password step, account switch, logout and a wrong TOTP code each answer 503 within 4 s, leave no attempt row, session or revocation behind, and the chain verifies) need the services: CI only, NOT VERIFIED locally (Docker Desktop unresponsive here).
- **Results:** see the PR's CI.
- **Security findings:** none; availability only. Audit rows stay mandatory.
- **Known limitations:** `statement_timeout` is not set (not in scope); engine writers adopt the rule when they exist (Phase 3 and 4).
- **Outstanding dependencies:** the owner's "merge N" (critical: auth code paths and database session settings).
- **Next recommended task:** TD-04 (#134).

## 2026-12-07 TD-01 (#58): unit tests for the candle downloader CLI and store
- **Objective:** Raise unit coverage of `engine/downloader/__main__.py` and `store.py` (0% outside the database job) to at least 90% with branch coverage, with no behaviour change.
- **Implementation completed:** `engine/tests/test_downloader_cli.py` (fake HTTP and connection; real archive parsing and checksums): approved pairs only (BNB/USDT included, A30), timeframe refusal, inclusive months across a year, DSN driver, a full run with report file and gap lines, missing archives counted, no-checksum stop, checksum mismatch stops before any insert, defaults cover 3 pairs x 4 timeframes, rerun reports zero. `engine/tests/test_downloader_store.py` (fake connection): COPY staging and upsert-once, Decimal prices into COPY, timeframe refused before SQL, gap step per timeframe. `db/tests/test_candle_store.py`: NUMERIC(38, 18) round-trip returns the exact Decimals. `pyproject.toml`: `engine.downloader` joins `[tool.coverage.run] source`, so the quality job's existing `pytest --cov` report shows it (no workflow edit, no threshold change). Finding named (not a defect, no behaviour change): the CLI does not retry a checksum mismatch; it stops the run before inserting (fail closed). Transient HTTP errors are retried inside `fetch` (tested in `test_binance_vision.py`).
- **Files changed:** `engine/tests/test_downloader_cli.py`, `engine/tests/test_downloader_store.py`, `db/tests/test_candle_store.py`, `pyproject.toml`, this register.
- **Tests executed (local, VERIFIED unless noted):** `pytest engine/tests/test_downloader_cli.py engine/tests/test_downloader_store.py --cov=engine.downloader --cov-branch`: 23 passed; `__main__.py` 98% (the missed line is the `__main__` guard), `store.py` 100%; full `pytest --cov` (no database): 1,649 passed, 99.10% against 95%, downloader rows in the report; `ruff`, `ruff format`, `mypy` (108 files): clean. The new database test runs in CI only (Docker Desktop unresponsive here): NOT VERIFIED locally.
- **Results:** acceptance criteria met locally for both modules (>= 90% with branch coverage); CI evidence in the PR.
- **Security findings:** none (public data only).
- **Known limitations:** none.
- **Outstanding dependencies:** Claude Web's review recommendation (A34 gate 1), then self-merge.
- **Next recommended task:** TD-05 (#135).

## 2026-12-08 S2-09 (#43): Next.js dashboard foundation
- **Objective:** Create `web/` (strict TypeScript, typed client generated from `api/openapi.json`, password-then-TOTP sign-in, logout, protected shell, secure headers), with real data only (A40). READY: owner, 7 Dec 2026 (A38). **Stacked on S2-08 (#158)**, whose `api/openapi.json` is the generator's input; #158 is itself stacked on S2-07 (#153).
- **Implementation completed:** `web/` package (Next.js 16.5.1 App Router, React 19.3.1, TypeScript 5.9.3 strict with `noUncheckedIndexedAccess`). `src/api/schema.ts` generated by openapi-typescript; `src/api/client.ts` (same-origin `/api/v1/*` through a Next.js rewrite, CSRF token fetched and sent in `X-CSRF-Token` on every POST, failures returned as `{status, code}` with no data). Pages `/login` (password, then TOTP; "Service unavailable" when `/health` fails), `/` (shell: context badge, active account name from the sign-in answer, switcher when there are several accounts, no metric), `/logout`. `src/proxy.ts`: per-request CSP nonce (no `unsafe-inline` for scripts), `frame-ancestors 'none'`, `Referrer-Policy: no-referrer`, `Permissions-Policy` (camera, microphone, geolocation denied), `nosniff`, `X-Frame-Options: DENY`, HSTS in production only; pages other than `/login` and `/logout` without the session cookie go to `/login`. `src/lib/money.ts` formats Decimal strings by string operations only (half-away-from-zero rounding on digits); an ESLint rule forbids `parseFloat`, `Number`, unary `+`, `Number.parseFloat` and `Math.round` in `src/lib/money.ts` and `src/features/**`. `web/Dockerfile` (standalone server, non-root), compose service `web` (profile `web`), CI job `web` in a digest-pinned `node:22.23.5` container (frozen install, lint, type-check, Vitest, schema freshness, production build), and `governance-checks` now also needs `web`. Tooling inventory, SYSTEM_ARCHITECTURE (frontend) and DEVELOPMENT_SETUP updated.
- **Files changed:** `web/**`, `package.json` (engines `>=22.12 <23`, Vitest's minimum), `pnpm-lock.yaml`, `.dockerignore`, `infra/compose/compose.yaml`, `.github/workflows/ci.yml`, `docs/tooling-inventory.md`, `docs/architecture/SYSTEM_ARCHITECTURE.md`, `docs/development/DEVELOPMENT_SETUP.md`, this register.
- **Tests executed (local, VERIFIED):** `pnpm --filter web test`: 6 files, 67 passed (money formatter: 18-decimal strings exact, rounding cases a float gets wrong such as `1.005`, invalid input gives null; client: CSRF on POST, same-origin, unreachable/5xx/empty/non-object answers are failures with no data; shell: no digit shown while checking, when the API is unreachable, when it returned nothing, and with no account; admin view labelled separately; switcher only for several accounts; sign-in messages; proxy: every header on `/login`, `/` and `/logout`, HSTS only in production, redirect without a session, fresh nonce per request; no-float rule: five forbidden fixtures fail in both scoped paths, and removing the rule makes all five fail the test). `pnpm --filter web lint` (0 warnings), `typecheck`: clean. `pnpm --filter web build`: compiled; every route dynamic. Against the built server (`next start`, no API running): `/login` 200, `/` 307 to `/login`, `/logout` 200, all with the full header set; all 11 `<script>` tags carry the nonce. `python .github/scripts/governance_check.py`: 0 problems.
- **Results:** acceptance criteria met locally except the two below; CI evidence in the PR.
- **Security findings:** none. Advisory database checked for every package before pinning (see the tooling inventory).
- **Known limitations:** (1) **NOT VERIFIED:** the login flow against the running local API (Docker does not run on this machine; the flow is covered by client and message tests only). The owner can check it with `docker compose --profile web up -d --build web`. (2) The `/login` and shell screenshots at phone width are not attached, for the same reason. (3) The API has no "current session" read: the shell keeps the sign-in answer (accounts, active account, context; no secret) in `sessionStorage` and probes the session with `GET /api/v1/halt` without showing its values. A new tab shows "account details unavailable". The user's own name is not exposed by the API. **Follow-up proposed:** `GET /api/v1/auth/session` returning the user's name, memberships and active account. (4) Behind the Next.js rewrite, the API's rate limiter sees the web server's address for every browser. Trusted-proxy handling of `X-Forwarded-For` is a follow-up for S2-11.
- **Outstanding dependencies:** #153, then #158, then this PR. Critical (new dependencies, CI workflow): the owner's "merge N" and confirmation of the exact versions.
- **Next recommended task:** the batch is complete; await merges and Claude Web's next READY set.

## 2026-12-07 S3-03 (#49): realism layer, fee, spread and slippage cost model
- **Objective:** Charge every simulated fill realistic costs (maker and taker fees, half-spread, size-dependent slippage) with a doubled-cost mode, and expose the round-trip cost for the permission gate. READY: owner and Claude Web, 7 Dec 2026 (A38). **Stacked on S3-02 (#154)**, which is not merged yet.
- **Implementation completed:** `backtest.costs`: `FillContext`, `CostBreakdown`, `CostModel` protocol (`costs(fill) -> CostBreakdown | None`), `NoCost`, `FeeTable` + `load_fee_table` (TOML with `parse_float=Decimal`; unknown version refused), `SpreadTable` (median by UTC hour, symbol median fallback, empty symbol fails), `SlippageParams` (`k * atr * (size/volume) ** alpha`, precision 28), `RealisticCosts` (multiplier 1 or 2, doubling exact; missing volume, ATR or spread returns None so the fill is `no_data`, never zero cost; `round_trip_cost` as taker both ways). `backtest.fills`: candles carry an optional volume, a 14-candle ATR is computed, and every fill carries `entry_costs` and `exit_costs` (replacing S3-02's fee fields) and the model's name (fee table, calibration version, multiplier). `backtest.calibrate`: least-squares fit of `ln(impact/atr)` on `ln(size/volume)` in Decimal, hourly spread medians, versioned output to the git-ignored `backtest/.private/`; fewer than 1,000 trades per symbol, or sizes that do not vary, writes nothing. `backtest/fees/binance_spot_v1.toml` committed (public rates). ADR-005 and EXCHANGE_INTEGRATION updated.
- **Files changed:** `backtest/src/backtest/{costs,fills,calibrate}.py`, `backtest/fees/binance_spot_v1.toml`, `backtest/tests/{test_costs,test_calibrate,test_fills}.py`, `.gitignore`, `docs/adr/ADR-005-backtest-realism-layer.md`, `docs/architecture/EXCHANGE_INTEGRATION.md`, this register.
- **Tests executed (local, VERIFIED):** `pytest backtest/tests --cov=backtest --cov-branch --cov-fail-under=95`: 89 passed, 99.40% (known answer: notional 400 gives fee 0.400, half-spread 0.0400, slippage 0.4, total 0.8400; multiplier 2 doubles each component; maker versus taker; hour fallback; round trip; every missing input refuses; bad fee tables refused; Hypothesis: costs never negative and strictly growing with size; fills carry breakdowns and the model name, and lack of ATR history is `no_data`; calibration recovers three known `(k, alpha)` pairs within 5% from 2,000 synthetic trades; the CLI writes one private versioned file and nothing when data is short or unfittable). Found and fixed while testing: with identical sizes, Decimal rounding left a tiny non-zero variance, so the "sizes do not vary" guard now checks distinct values. `ruff`, `ruff format`, `mypy` (130 files): clean; no-float on `backtest/src`: exit 0; after a calibration run `git status` shows only ignored files.
- **Results:** acceptance criteria met locally; CI evidence in the PR.
- **Security findings:** none. Calibration output stays out of the public repository (A32).
- **Known limitations:** the calibration is preliminary (short recorder history) and must be re-run in S7-01; the database loader of the calibration CLI needs recorder data and is exercised on the owner's machine, not in CI (CI never connects to Binance).
- **Outstanding dependencies:** S3-02 (#154) merges first; then the owner's "merge N" (critical: financial calculation).
- **Next recommended task:** S2-09 (#43), stacked on S2-08 (#158).
- **Update (8 Dec 2026):** S3-02's review fixes merged in (loop hoist; coverage source back to `tradecore` only, so this PR adds no coverage-config line either). The hoist renamed `_simulate_one`'s `by_time` to `series`; the cost model's two calls now pass `series.by_time` (no behaviour change). Local (VERIFIED): `ruff`, `ruff format`, `mypy` (133 files) clean; `pytest backtest/tests --cov=backtest --cov-branch`: 94 passed; `fills.py` 97% (lines 62, 68, 286: the same three as before the merge), `costs.py` and `calibrate.py` 100%.

- **Review fixes (8 Dec 2026, Claude Web):** (1) `pyproject.toml` no longer adds `backtest` to `[tool.coverage.run] source` (it diluted the 95% `tradecore` gate); backtest coverage is cited from CI run 47924348599 (`eec323d`, `quality` job): `fills.py` 99% (line 60), `intents.py` 100%, `costs.py` 100%. (2) Slow loop: the exit target and entry limit are rounded once per intent, not per candle, and each pair's candles are indexed once per `simulate` call with their last open time (was a full `max()` scan per intent). New tests count the calls and fail on the old code (3 failed), pass on the new: `pytest backtest/tests`: 62 passed (local, VERIFIED); `ruff`, `ruff format`, `mypy` (127 files): clean.

## 2026-12-08 TD-03 (#127): trusted-proxy client IP and a per-email login limit
- **Objective:** Make the auth rate limit count each real client behind the dashboard's web hop, without letting a client forge its address, and add a per-email login limit.
- **Implementation completed:** `tradeapi.client_ip.client_address` (one rule: peer unless it is in `TRUSTED_PROXIES`; then the right-most untrusted `X-Forwarded-For` entry; missing, malformed, more than 16 hops or only proxies fall back to the peer; IPv4-mapped IPv6 counted as IPv4). `TRUSTED_PROXIES` setting (CIDRs, host bits zero, invalid stops the app, empty by default). `AuthService.ip_hash` resolves once per request (cached) and logs `forwarded_header_unusable` with the problem only. Per-email limit: 10 `POST /auth/login` per 15 minutes per email HMAC, every attempt, before any database work, fail closed. **Recorded:** Next.js 16.5.1 does not add or append the client address on `/api/*` rewrites and passes the browser's `X-Forwarded-For`, `Forwarded` and `X-Real-IP` through unchanged (both `next start` and standalone `server.js`). So `web/forwarded-for.mjs` (loaded with `node --import` in `web/Dockerfile`) overwrites `X-Forwarded-For` with the TCP peer and drops the other two; a CI step checks the built server on every run. Compose: fixed subnet `10.231.27.0/24`, web at `10.231.27.10`, API `TRUSTED_PROXIES=10.231.27.10/32` (stricter than the ticket's "the subnet": host connections to the published API port arrive through the subnet's gateway). uvicorn runs with `--no-proxy-headers`.
- **Files changed:** `api/src/tradeapi/{client_ip.py,settings.py,app.py,auth/routes.py,auth/ratelimit.py}`, `api/Dockerfile`, `api/tests/{test_client_ip.py,test_api_settings.py,auth/conftest.py,auth/test_client_rate_limits.py}`, `web/{forwarded-for.mjs,forwarded-for-preload.mjs,forwarded-for.d.mts,Dockerfile,scripts/check-forwarded-headers.mjs,src/server/forwarded-for.test.ts}`, `infra/compose/compose.yaml`, `.github/workflows/ci.yml` (one new web step), `docs/security/{SECURITY_CONTROLS.md,THREAT_MODEL.md}`, `docs/development/DEVELOPMENT_SETUP.md`, `docs/operations/RUNBOOK.md`, `docs/roadmap/{BACKLOG.md,TRACEABILITY_MATRIX.md,issues/phase-02/TD-03-trusted-proxy-client-ip.md}`, this register.
- **Tests executed (local, VERIFIED):** `ruff`, `ruff format`, `mypy` (151 files): clean; `pytest` (whole repo, no services): 1972 passed, 15 skipped; `test_client_ip.py` 25 passed (including two Hypothesis properties); web `lint`, `typecheck` clean, `vitest` 72 passed; `node web/scripts/check-forwarded-headers.mjs` against a local build: OK (output in the ticket file). Security: bandit no issues; gitleaks (staged) no leaks; pip-audit and `pnpm audit --prod` no known vulnerabilities; governance check 0 problems.
- **Results:** service-backed tests (`test_client_rate_limits.py`, 9 tests) and the Docker images run in CI only.
- **Security findings:** the forwarded-header pass-through above (would have let any browser pick its rate-limit bucket once a proxy was trusted); closed here. No raw IP or email in logs (test).
- **Known limitations:** NOT VERIFIED: the owner's two-browser check through `docker compose --profile web` (Docker not running here); the web and API images were not built locally (CI `stack` builds the API; the web image build is not in CI). A load balancer in front of the web server (S6-02) needs `forwarded-for.mjs` extended first (runbook). Subnet `10.231.27.0/24` may clash with another local network (documented how to change it).
- **Outstanding dependencies:** the owner's "merge N" (critical: authentication, CI workflow).
- **Next recommended task:** S2-10 (#44), stacked on TD-10 (#168).

## 2026-12-08 Docs: S2-07 (#41) residual risks
- **Objective:** Record two known limits of the merged price relay (owner's batch prompt, item 0).
- **Implementation completed:** `S2-07-live-price-relay.md` gains "Residual risks": (1) the stale flag follows the miniTicker event time only, so bid and ask from bookTicker (no event time) can be old while `stale` is false, and host clock skew shifts the 30 s boundary; (2) the session is checked only before the socket is accepted, so an open price socket outlives logout or revocation. Each has a proposed mitigation; neither may feed a trading decision as-is (S4-06).
- **Files changed:** `docs/roadmap/issues/phase-02/S2-07-live-price-relay.md`, this register.
- **Tests executed:** none needed (docs only); both statements checked against `engine/marketfeed/binance_public.py` and `api/src/tradeapi/market/ws.py` (VERIFIED). Governance check: see the PR.
- **Results:** documented.
- **Security findings:** finding (2) is recorded, not fixed: public data only, no account data exposed. A fix needs a ticket (OWNER DECISION REQUIRED: whether to file one).
- **Known limitations:** no code change.
- **Outstanding dependencies:** the owner's "merge N" (A47).
- **Next recommended task:** TD-10 (#161).

## 2026-12-08 TD-10 (#161): current-session endpoint for the dashboard
- **Objective:** One server-side answer to "who am I, in which context, with which accounts", so the shell stops reading `sessionStorage` and stops probing `/api/v1/halt`.
- **Implementation completed:** `GET /api/v1/auth/session` (`session` declaration; pending refused) returns `context`, `active_account_id`, `accounts` (own memberships in active accounts, user-scoped RLS), `expires_at`, `as_of`, with `Cache-Control: no-store`; an active account the caller is no longer a member of is `null`. Mounted on `session_router` (same prefix, without the per-IP login limiter: a signed-in read like `/halt`, so page loads do not spend the login budget). `rbac.deps._authorize` maps a database failure to 503 `service_unavailable` (was 500) for every signed-in route. Web: `client.session()` replaces `probeSession`; `viewForSession` decides the shell view (200 shown as returned, 401 to `/login`, anything else "unavailable", never last-known accounts); `features/session/store.ts` deleted; login and logout no longer touch storage.
- **Files changed:** `api/src/tradeapi/{app.py,auth/routes.py,rbac/deps.py}`, `api/openapi.json`, `api/tests/auth/test_current_session.py`, `api/tests/test_current_session_unit.py`, `api/tests/rbac/test_startup_check.py`; `web/src/api/{client.ts,client.test.ts,schema.ts}`, `web/src/features/{auth/LoginForm.tsx,auth/LogoutRunner.tsx,shell/*}`, `web/src/no-browser-storage.test.ts`; `docs/architecture/SYSTEM_ARCHITECTURE.md`, `docs/roadmap/{BACKLOG.md,TRACEABILITY_MATRIX.md}`, this register.
- **Tests executed (local, VERIFIED):** `ruff`, `ruff format`, `mypy` (150 files): clean; `pytest api/tests` without services: 434 passed, 9 skipped (the database tests, including the 16 in `test_current_session.py`, run in CI); web `lint`, `typecheck`: clean; `vitest`: 79 passed; `next build`: OK. Security: bandit 0 issues; gitleaks (staged diff) no leaks; pip-audit and `pnpm audit --prod` no known vulnerabilities; governance check 0 problems. Semgrep: CI only (uvx fails on this OneDrive profile).
- **Results:** CI run 48011460318 (`bc243b2`): all 11 checks green; `test_current_session.py` 16 passed; `tradeapi` coverage 97.38% (gate 90%), `auth/routes.py` 96%, `rbac/deps.py` 99%.
- **Security findings:** none new. Two decisions for review: the route is not under the login limiter; database failures during authorisation are now 503.
- **Known limitations:** NOT VERIFIED locally against TimescaleDB and Redis (CI). No browser check of the shell (Playwright arrives with S2-11).
- **Outstanding dependencies:** the owner's "merge N" (critical: auth code path).
- **Next recommended task:** TD-03 (#127).

## 2026-12-08 S2-10 (#44): Overview screens, phone-first
- **Objective:** The owner's Overview: halt state, live price tiles with a stale indicator, portfolio value with a source badge, key metrics and a candlestick chart, for the active account only, from real API answers only (A40).
- **Implementation completed:** `web/src/features/overview/` (`view.ts` pure view logic, `prices.ts` snapshot and WebSocket messages, `chartData.ts` candles to plot points, `Overview.tsx` presentational, `OverviewClient.tsx` loading, `CandleChart.tsx`), shown inside the shell once `GET /api/v1/auth/session` answers and remounted per account. Client reads for prices, candles, portfolio, halt and metrics. `formatDecimal` accepts exponent notation (`1E-8` shows `0.00000001`; refinement decision 2) with string operations only. Chart: `lightweight-charts` 5.3.0 exactly (with `fancy-canvas` 2.1.0); zoom, pan, crosshair; `extend` hook for volume, indicators and trade markers; attribution logo on; upstream NOTICE in `web/NOTICE` and under the chart. `chartData.ts` is the one ESLint no-float exception (plotting only; decision 1). No order, trade or control action; no `dangerouslySetInnerHTML`; nothing in browser storage.
- **CSP (OWNER DECISION REQUIRED):** the library injects one fixed `<style>` (no nonce) for its attribution logo. `style-src` now also allows that stylesheet's SHA-256 (`CHART_STYLE_HASH`); no `unsafe-inline`, `unsafe-eval` or `unsafe-hashes`. Decision 3 says "CSP unchanged"; a hash is narrower than either forbidden source but is still a CSP change, so it is named for the owner. `web/src/chart-csp.test.ts` recomputes the hash from every installed bundle and pins the version. Alternative if refused: switch the logo off and keep the link in the NOTICE line (the licence accepts a link on the page).
- **Files changed:** `web/package.json`, `pnpm-lock.yaml`, `web/eslint.config.mjs`, `web/NOTICE`, `web/src/{proxy.ts,chart-csp.test.ts}`, `web/src/api/client.ts`, `web/src/lib/{money.ts,money.test.ts}`, `web/src/app/globals.css`, `web/src/features/shell/{Shell.tsx,ShellClient.tsx}`, `web/src/features/overview/*`; `docs/architecture/SYSTEM_ARCHITECTURE.md`, `docs/tooling-inventory.md`, this register.
- **Tests executed (local, VERIFIED):** web `lint` clean; `typecheck` clean; `vitest` 150 passed (12 files; overview: 37 new across `view.test.ts`, `data.test.ts`, `Overview.test.tsx`, plus 11 exponent cases and 3 CSP tests); `next build` OK. Security: `pnpm audit` no known vulnerabilities (lightweight-charts 5.3.0, fancy-canvas 2.1.0, 8 Dec 2026); gitleaks on the branch commits; governance check 0 problems. No Python change (bandit, pip-audit not affected). Semgrep: CI only.
- **Results:** CI: see the PR.
- **Security findings:** none. The CSP hash above is for the owner's decision.
- **Known limitations:** (1) NOT VERIFIED: screenshots at 375 x 812 and 1440 x 900 and the "visible without scrolling" criterion at phone width. Docker is not running here and a signed-in page needs the owner's TOTP; evidence owed from the owner's machine (or S2-11's Playwright). (2) The owner's own-phone check (definition of done). (3) A local vitest run once hit EBUSY on a OneDrive-locked ESLint plugin file under parallel load; the rerun passed 150/150.
- **Outstanding dependencies:** TD-10 (PR #168) merged first (this branch is stacked on it); the owner's decision on the CSP hash; the owner's "merge N" (critical: new dependency).
- **Next recommended task:** S2-13a (#110).

## 2026-12-08 S2-10 (#44) evidence: screenshots and browser CSP check (owner approved the CSP hash)
- **Objective:** The screenshots owed by PR #170 and a browser check of the CSP. The owner approved the single SHA-256 for the chart's attribution style on 8 Dec 2026; no `unsafe-inline`, `unsafe-eval` or `unsafe-hashes`.
- **Done:** `main` merged into the branch (TD-10 is on `main`, so the stack is gone; the PR diff is now S2-10 only).
  - Throwaway local stack: a separate compose project `s210shot`, a scratchpad env file with fresh random `TOTP_KEK`, `AUTH_HMAC_KEY` and database passwords (never committed), and ports 55433, 18000 and 13000. Migrated; `api_login` provisioned; a throwaway test user bootstrapped.
  - Real public BTC/USDT 1d candles (Jan to Oct 2026, 304 rows, checksum-verified) loaded with the existing downloader (`engine.downloader`). No sample data.
  - Headless Edge signed in with password and TOTP and captured the Overview at 375 x 812 (plus full page) and 1440 x 900.
  - Afterwards the stack was removed with its volume (`down -v`, which deletes the user), and the env file, credentials file and browser profiles were deleted.
- **Results (VERIFIED from the capture report):**
  - Every card shows its source label. With no prices, portfolio or metrics, no number appears (UNAVAILABLE with the reason); the chart is badged LIVE with real candles.
  - At 375 x 812, halt state, prices, portfolio value and key metrics (incl. drawdown) sit above the fold, the lowest ending at y = 662.
  - CSP header: `style-src 'self' 'nonce-...' 'sha256-3pRED1tOXas1FXFoPb9TGCjmYe9XQsmO9OV23khV2nY='`, no `unsafe-*`.
  - The chart rendered with its attribution logo. **CSP violations: 0** (a `securitypolicyviolation` listener plus the browser log).
  - `web/src/chart-csp.test.ts`: 3 passed. Web suite: 150 passed (a first run had 1 failure, gone on the rerun, consistent with the known OneDrive file-lock flake).
- **Observed, not fixed (the owner asked for nothing else on #170):**
  1. The browser console shows `WebSocket connection to 'ws://localhost:13000/api/v1/ws/prices' failed ... 404`: the Next.js rewrite does not proxy WebSocket upgrades, so the tiles use the 5-second polling fallback.
  2. At 375 px the metric values wrap mid-word ("unavailabl / e").
  3. A favicon 404.
- **Outstanding dependencies:** the owner's review and "merge N"; the screenshot files are attached to the PR by the owner (no API upload for comment images); the owner's own-phone check.

## 2026-12-08 TD-03 (#127) rework: no unauthenticated account lockout (owner decision, 09:37 UTC)
- **Objective:** Nobody who merely knows an email can lock that person out. **This changes S2-03's merged lockout rule** as well as TD-03's per-email limit.
- **Implementation completed:** Removed the hard per-email limit (`ratelimit.py`) and the email-wide lockout (`auth/lockout.py` deleted). New `auth/throttle.py`, computed from `login_attempts`:
  - **pair** (email, address): 5 failures in 15 min start `60 s x 2^(n-5)`, capped at 1 h;
  - **address** across emails: 20 failures in 15 min, same progression, capped at 1 h;
  - **email** across addresses: 10 failures in 15 min start `2 s x 2^(n-10)`, capped at 60 s, for clients without a valid device cookie only.
  - A failed TOTP code is a pair failure. Throttled attempts get 429 `throttled` with `Retry-After` before Argon2 and are not recorded. Each one writes an `auth.login.throttled` audit row and a `login_throttled` log line with HMACs only.
  - New `auth/devices.py`: a `__Host-device` cookie (30 days) set after password and TOTP, stored as an HMAC; it makes the holder's pair (email, device), so other people's failures never delay them.
  - Migration **0007** (`0007_login_devices.py`): `login_devices` (forced RLS; `api_app` INSERT only), `login_attempts.device_hash`, `auth_device_valid()`. The owner reset revokes devices with sessions. The per-address limit (20 per minute) is unchanged.
- **Files changed:** `api/src/tradeapi/auth/{throttle.py,devices.py,routes.py,ratelimit.py,crypto.py,audit.py}`, `auth/lockout.py` (deleted), `owner/routes.py`, `bootstrap_owner.py`; `db/migrations/versions/0007_login_devices.py`; tests `api/tests/auth/{test_throttle_rules.py,test_no_lockout.py}` (new), `test_lockout_rules.py` (deleted), `test_flow.py`, `test_client_rate_limits.py`, `test_bootstrap_db.py`, `test_audit_lock_timeout.py`, `db/tests/test_login_devices.py` (new), `db/tests/test_migrations.py`; `docs/security/{SECURITY_CONTROLS.md,THREAT_MODEL.md}`, `docs/operations/RUNBOOK.md`, the TD-03 ticket, this register. `main` merged in (TD-10).
- **Tests executed (local, VERIFIED):** `ruff`, `ruff format --check`, `mypy` clean; against throwaway TimescaleDB and Redis: the throttle, device, flow, bootstrap and client-limit tests (`test_login_devices.py`, `test_throttle_rules.py`, `test_no_lockout.py`, `test_flow.py`, `test_bootstrap_db.py`, `test_client_rate_limits.py`) **89 passed**. The full local suite was stopped by the machine (low memory) and not rerun; CI runs the full `db/tests` and `api/tests` on the PR.
- **Results:** CI: see PR #169.
- **Security findings:** none open. Residual: a victim without a device cookie can be made to wait at most 60 s per attempt by distributed failures.
- **Known limitations:** migration revision 0007 collides with S2-13a's 0007 (#171, stacked on this branch); #171 is renumbered to 0008 when it takes this rework. Disabling a user (S2-13a) must also revoke device cookies; added there.
- **Outstanding dependencies:** the owner's re-review and "merge N" (critical: auth).
- **Next recommended task:** #171 (S2-13a) rework.

## 2026-12-08 S2-13a (#110): invitations and user administration, API and database
- **Objective:** Invite-only onboarding (ADR-012): the platform owner invites a new account owner, who creates their own login and account; the platform owner disables users or accounts; account owners grant read-only viewers. API and database only (screens: S2-13b).
- **Implementation completed:** Migration **0008** (`0008_invitations_user_admin.py`; renumbered from 0007 when TD-03's 0007 came first): `invitations` gains `account_display_name`, `used_by`, `account_id` and forced RLS (platform rows); `api_app` loses `SELECT` on it; seven `SECURITY DEFINER` functions with a fixed `search_path` (`platform_create_invitation`, `accept_invitation`, `platform_set_user_disabled`, `platform_set_account_status`, `account_set_viewer`, `platform_users`, `record_admin_event`) plus an internal owner check; `EXECUTE` for `api_app` only. API `tradeapi/admin/`: `POST /auth/accept-invitation` (public, rate-limited, CSRF), `POST /platform/invitations`, `GET /platform/users`, `PATCH /platform/users/{id}`, `PATCH /platform/accounts/{id}` (platform owner), `POST /accounts/{id}/viewers` (account owner); seven new step-up actions with distinct phrases. Token: 256-bit, HMAC-stored, 72 h, single use under a row lock. Disabling a user revokes every session in the same transaction; disabling an account sets its halt and enabling never clears it. Audit: `admin.*`, `account.*` (new `record_admin_event`) and `auth.invitation.*`; ids and reasons only.
- **Design decisions for review:** (1) acceptance creates the user, account, membership and TOTP secret in one call and answers the TOTP URI once; the first sign-in proves the TOTP and the first hardware key is registered with the existing S2-05 flow (first key: TOTP only), so no second WebAuthn ceremony was added; S2-13b will run both steps in one screen. (2) Added `GET /platform/users` and `PATCH /platform/accounts/{id}`: the ticket asks for a users list and for account disabling (decision 5) but names no route for them. (3) Viewers are granted by email (one generic 404 for unknown or disabled). (4) `invitations` got forced RLS because it now has an `account_id` column (the isolation guard test requires it).
- **Files changed:** `db/migrations/versions/0008_invitations_user_admin.py`; `api/src/tradeapi/{app.py,admin/__init__.py,admin/routes.py,admin/store.py,auth/audit.py,auth/crypto.py,owner/stepup.py}`; `api/openapi.json`, `web/src/api/schema.ts`; tests `db/tests/test_invitations.py` (new), `db/tests/{test_migrations.py,test_isolation.py}`, `api/tests/admin/{__init__,conftest,test_invitations}.py` (new), `api/tests/rbac/test_startup_check.py`, `api/tests/test_owner_ceremony.py`; `docs/security/SECURITY_CONTROLS.md` (5.4), `docs/operations/RUNBOOK.md` (8.2), `docs/roadmap/TRACEABILITY_MATRIX.md`, this register.
- **Tests executed (local, VERIFIED):** `ruff`, `ruff format --check`, `mypy` (161 files): clean. Against a throwaway TimescaleDB 2.32.2-pg16 and Redis 8.12.0 (local containers): `db/tests` **314 passed** (52 new in `test_invitations.py`, including the round trip through 0006 and `test_downgrade_restores_the_0006_shape_exactly`); `api/tests` **1,027 passed** (16 new in `api/tests/admin/`, the RBAC matrix over the six new routes, 10 new step-up phrases checked), `tradeapi` coverage **97%**. Security: bandit 0 issues; governance check 0 problems; no dependency change (pip-audit, pnpm audit unaffected). Semgrep: CI only.
- **Results:** CI: see the PR.
- **Security findings:** none open. The guard test `test_every_account_table_has_forced_rls_and_a_policy` caught `invitations` gaining an `account_id` without RLS during development; fixed in the migration.
- **Known limitations:** no invitation revoke call (a leaked unused link stays valid until it expires, 72 h); no email delivery (S6); screens in S2-13b; the users list shows emails to the platform owner; invited users stay on testnet and paper until O22 (decision 6).
- **Outstanding dependencies:** TD-10 (PR #168) and TD-03 (PR #169) merged first (this branch is stacked on both); the owner's "merge N" (critical: auth, RLS and grant migration).
- **Next recommended task:** TD-07 (#140), stacked on this PR.

## 2026-12-08 S2-13a (#110) rework: no account-existence disclosure (owner decision, 09:37 UTC)
- **Objective:** The unauthenticated acceptance route and the signed-in viewer route must not reveal whether an email belongs to a registered user.
- **Implementation completed:**
  - Acceptance: every refusal (`unknown`, `used`, `expired`, `email_mismatch`, `email_taken`) gives one 400 `invalid_invitation`, byte-identical in body and headers. Each does the same work before the database answers: one Argon2 hash and one TOTP sealing (unchanged order, now tested).
  - Viewer grant and revoke: always 202 `{"status": "request_recorded", "account_id", "access"}`, whatever the outcome. The audit row (`account.viewer.granted`/`revoked`) records the true result (`ok`, `unchanged`, `not_found`, `self`) for every attempt. A per-account-owner limit of 10 attempts per hour (Redis, keyed on the user id, counted before the step-up; 429; 503 if Redis is down).
  - Invitation creation stays platform-owner only.
  - Branch brought current: `main` merged (TD-10), then the reworked TD-03 branch. The migration is renumbered **0007 to 0008** (TD-03's 0007 comes first), and disabling a user now also revokes their device cookies.
- **Files changed:** `api/src/tradeapi/admin/{routes.py,store.py}`, `db/migrations/versions/0008_invitations_user_admin.py` (renamed), `api/openapi.json`, `web/src/api/schema.ts`, `api/tests/admin/{conftest.py,test_invitations.py}`, `db/tests/{test_invitations.py,test_migrations.py}`, `docs/security/SECURITY_CONTROLS.md` (5.4 rows and the residual), `docs/operations/RUNBOOK.md` (8.2), `docs/roadmap/TRACEABILITY_MATRIX.md`, this register.
- **Tests executed (local, VERIFIED, throwaway TimescaleDB and Redis):** `ruff`, `ruff format --check`, `mypy` (165 files) clean; `api/tests/admin` + `db/tests/test_invitations.py` + `db/tests/test_login_devices.py` **77 passed** (new: `test_every_acceptance_refusal_is_byte_identical_and_does_the_same_work`, `test_the_viewer_answer_does_not_reveal_whether_an_email_is_registered`, `test_viewer_changes_are_limited_to_ten_per_account_owner_per_hour`); `db/tests/test_migrations.py` + `test_isolation.py` **157 passed** (round trip through 0007 and 0008, `test_downgrade_restores_the_0007_shape_exactly`); unit `test_owner_ceremony.py`, `test_startup_check.py`, `test_openapi_contract.py` 47 passed. The full suites run in CI (this machine stopped a full local run for low memory earlier today).
- **Results:** CI: see PR #171.
- **Security findings:** none open. **Residual (recorded in SECURITY_CONTROLS 5.4):** once a grant succeeds, the viewer shows among the account's members, so a successful grant reveals that the email was registered; limited by the 10-per-hour cap, the step-up and invite-only onboarding.
- **Known limitations:** as before (no invitation revoke call, no email delivery, screens in S2-13b).
- **Outstanding dependencies:** #169 (TD-03) merges first (this branch is stacked on it); the owner's re-review and "merge N".
- **Next recommended task:** #170 screenshots, then TD-07.

## 2026-12-08 TD-07 (#140): personal-data erasure by crypto-shredding (A48)
- **Objective:** Personal data under per-user keys, and erasure that destroys the key while the hash-chained audit log stays intact. Built from the corrected ticket on `main` (#172), stacked on S2-13a (#171).
- **Implementation completed:**
  - **Migration 0009** (`0009_crypto_shredding.py`):
    - `user_data_keys`: one DEK per user, wrapped under `PII_KEK`.
    - `users.email` replaced by `email_hash` (the existing email HMAC, UNIQUE, the login blind index) plus a sealed email, and `erased_at`.
    - `accounts.display_name` sealed under the account owner's DEK; plain only for an ownerless system account.
    - `invitations.email_hash` made nullable.
    - `erasure_ledger` added.
    - New functions: `auth_user_by_email_hash`, `auth_user_pii`, `auth_member_accounts`, `invitation_account_name`, `purge_invitation_names`, `platform_erase_user`, and owner-only `erase_user_data` and `reapply_erasures`. Reworked: `auth_user_by_id`, S2-13a's `accept_invitation`, `account_set_viewer`, `platform_users`.
    - `audit_details_guard` trigger.
    - Existing rows are encrypted in place on upgrade. The downgrade decrypts back and rebuilds `users` in its 0002 column order (shape-tested), and restores the 0004 and 0008 function bodies from those files.
  - **API:**
    - `PII_KEK` setting (validated like `TOTP_KEK`), and `auth/pii.py` (wrap, unwrap, seal, open).
    - Login by blind index; account names opened for members; the users list opens emails.
    - Acceptance seals the email and the account name under the new user's DEK, with the same work for every outcome.
    - Viewer grant by blind index.
    - `POST /api/v1/admin/users/{id}/erase`: platform owner, step-up `user.erase`, `Idempotency-Key`, one transaction, audit row last with `erasure_ref` only. The viewer counter for the user is cleared from Redis afterwards.
    - A `PiiError` maps to a fail-closed 503.
    - Background purge of pending invitation names every 10 minutes.
    - Log redaction now covers personal-data keys.
    - **The TD-03 throttle log now carries per-process tags instead of the email HMAC** (see Design decisions).
  - **Bootstrap:** the owner gets a DEK and a sealed email; the system account's name is sealed. `webauthn-reset` now needs `AUTH_HMAC_KEY`.
  - **Infra:** `PII_KEK` in compose and `.env.example`; CI's stack job generates a throwaway key and checks it never reaches the API log.
  - **Docs and config:** `config/retention.example.toml` (every period `pending-legal-review`); SECRETS_MANAGEMENT section 5 (key lifecycle); SECURITY_CONTROLS 5.5; RUNBOOK 4.1 (re-apply erasures after a restore), 8.3 (erase) and 8.4 (upgrading to 0009); DEVELOPMENT_SETUP.
- **Design decisions for review:**
  1. **Blind index format:** the existing `keyed_hash("email", ...)` HMAC, consistent with `login_attempts` and invitations, rather than a new `"email:"` format.
  2. **Ownerless system account:** keeps a plain name until the owner bootstrap seals it.
  3. **Erased users after a downgrade:** they get a placeholder email; an erased owner's account name becomes "Erased account".
  4. **Endpoint path:** `/api/v1/admin/users/{id}/erase`, as the ticket names it.
  5. **Throttle log conflict:** TD-03 asked for a throttle log line "with hashes only". A48 forbids anything in logs that is linkable to a person "even with `PII_KEK` and `AUTH_HMAC_KEY`" after erasure. The line now carries an HMAC tag under a random per-process key that is never stored.
  6. **Test keys:** every API test client shares one per-run HMAC key, because seeded users need the same blind index. Rate-limit counters are cleared between tests instead.
  7. **Self-erasure:** refused in addition to the last owner. The last-owner check is defensive, since an owner actor always remains.
- **Tests executed (local, VERIFIED, throwaway TimescaleDB and Redis):** `ruff`, `ruff format --check`, `mypy` (171 files) clean; `db/tests` **372 passed** (new `test_crypto_shredding.py` 46; round trip through 0008; `test_downgrade_restores_the_0008_shape_exactly`); `api/tests` **1,059 passed** (new `api/tests/admin/test_erasure.py` 12, `test_retention_schedule.py` 2), `tradeapi` coverage **97%** (`admin/erase.py` 86%, `auth/pii.py` 88%). Unit tests without services 460. A manual round trip of 0009 with a real user and account restored the email and name exactly. Bandit, gitleaks and the governance check are run before the PR.
- **Results:** CI: see the PR.
- **Security findings:** none open. **Residual risks (SECURITY_CONTROLS 5.5):**
  - Backups keep wrapped keys until they expire; erasures are re-applied after a restore.
  - PostgreSQL row versions and WAL keep old values until VACUUM or WAL expiry.
  - A later failed login with an erased email records its HMAC like any unknown email.
  - A lost `PII_KEK` makes all personal data unreadable.
  - The `PII_KEK` re-wrap command for rotation is documented, not built.
- **Known limitations:** no erasure screen (after S2-05b and S2-13b); the rotation command is a follow-up; O22 retention periods are pending legal review.
- **Outstanding dependencies:** #169 (TD-03) and #171 (S2-13a) merge first (this branch is stacked on #171, which is stacked on #169). The owner's "merge N" (critical: crypto, key handling, a migration that alters data, a CI workflow change). **Before deploying:** add `PII_KEK` to the local `.env` and back it up offline (RUNBOOK 8.4).
- **Next recommended task:** S2-11 (#45).

## 2026-12-09 TD-17 (#191): caller authentication for the risk service (A57: before S4-03)
- **Objective:** no approval can be recorded without a valid caller signature; network position is no longer the only control.
- **Implementation completed:**
  - `riskengine.auth`: HMAC-SHA-256 over method, path, timestamp and the exact body, keyed by `RISK_SERVICE_KEY` (at least 32 characters). 30 s window either way; constant-time comparison; `sign` and `signed_headers` for callers.
  - `POST /v1/approvals`: a missing, malformed, wrong or stale signature answers 401 with a `refuse` body (`unauthenticated`), is counted and logged by reason only, and records nothing. `/health` and `/ready` stay open. The service does not start without the key.
  - `store.record`: the same `request_id` with a different body is refused with `request_id_reuse` and recorded once; the same values in another notation are not a reuse.
  - Compose passes `RISK_SERVICE_KEY` to the service (`:?` required); `.env.example`; the CI stack job generates a key per run, includes it in the no-secret-in-logs check, signs its probe and checks that an unsigned probe gets 401 and records nothing.
  - Docs: RISK_ENGINE_ARCHITECTURE (row and caller contract for S4-09), SECRETS_MANAGEMENT.
- **Tests executed (local, VERIFIED, throwaway TimescaleDB):** `ruff`, `ruff format`, `mypy` clean; `risk/tests` 60 passed (the slow dead-database test deselected locally; CI runs it), `riskengine` coverage **98.48%** (floor 80%).
- **Results:** CI: see the PR.
- **Security findings:** none open. The key is a shared secret: anything holding it can sign. A per-caller key or mTLS is a later option if more callers appear.
- **Known limitations:** no caller exists yet (S4-09 uses `signed_headers`); `ci_random_env.sh`, named in the ticket, does not exist; CI generates the key in its stack job instead. When #193 (S4-07a) merges, its restart-drill probe must sign too (one of the two PRs is updated at merge).
- **Outstanding dependencies:** the owner's "merge N" (critical: risk path, service authentication, CI workflow). S4-03 starts only after this merges (A57).
- **Next recommended task:** S3-09a (#55) while Docker is unavailable for S3-04, or S3-04 if it is.

## 2026-12-09 S4-07a (#65): persistent halt without order cancel
- **Objective:** L2 persistent halt: set by the risk service and the API emergency stop, cleared only by the platform owner with a hardware-key step-up and an incident report; the risk pipeline checks the halt first. No order is placed, changed or cancelled (cancel is S4-07b, after S4-10).
- **Implementation completed:**
  - **Migration 0013** (revises 0012; functions and grants only, no table or column; revokes `risk_app`'s direct UPDATE on `halt_state`, R1): internal `halt_apply` (never granted; only raises, L1 < L2 < L3; idempotent; writes `halt_state`, `risk_events` and `audit_log` in one transaction, audit row last); `risk_halt_set` (`risk_app`: L1 or L2, session account only); `account_emergency_stop`, `platform_emergency_stop`, `platform_clear_halt` (`api_app`, each re-checking the session user and account; the clear needs a 20 to 4000 character report and runs as the table owner, so the 0002 guard allows it).
  - **Risk service:** `riskengine.halt` (`read_halt`, `set_halt`); the pipeline refuses with `account_halt:Lx` / `platform_halt:Lx`, and with `halt_unknown` when the halt cannot be read (fail closed). Still approves nothing.
  - **API:** `POST /api/v1/halt/stop` (account owner, step-up `halt.stop.account`), `POST /api/v1/halt/platform/stop` (platform owner, `halt.stop.platform`), `POST /api/v1/halt/clear` (platform owner, `halt.clear`); a clear with an invalid report is refused 422 and audited (`admin.halt.clear_refused`). OpenAPI and web types regenerated.
  - **CI (`stack` job):** a halt set through `risk_halt_set` survives risk, API, database and full-stack restarts, and the risk service still refuses for it after each.
  - **Docs:** RISK_ENGINE_ARCHITECTURE, DATABASE_ARCHITECTURE (grants), INCIDENT_RESPONSE (stop and clear procedure).
- **Design decisions for review:** (1) the platform stop has its own path (`/halt/platform/stop`) so each route keeps one RBAC declaration; the ticket named one path. (2) The ticket expected a migration only for a new column; 0013 adds functions because `api_app` must not clear directly. (3) The reconciliation run is recorded as "not available" until S4-12. (4) R1 (review of 9 Dec 2026): 0013 revokes `risk_app`'s 0011 column UPDATE on `halt_state` (restored by the downgrade); the risk service changes a halt only through `risk_halt_set`, which never lowers one. (5) Merged after S3-10 and TD-17: 0013 now revises 0012, and the restart drill signs its approval calls.
- **Tests executed (local, VERIFIED, throwaway TimescaleDB and Redis):** `ruff`, `ruff format`, `mypy` (152 files) clean; governance check 0 problems; `db/tests/test_halt.py` 35 passed; `risk/tests` 49 passed; `api/tests/halt` 12 passed. Full `db/tests` and `api/tests` with coverage: CI (local full run limited by this machine).
- **Results:** CI: see the PR.
- **Security findings:** none open.
- **Known limitations:** no order cancel on L2 (S4-07b); no UI (S6-05); heartbeat, reconciler and watchdog triggers come with S6-04, S4-12, S6-07; none on migration order (S3-10 is merged; 0013 revises 0012).
- **Outstanding dependencies:** the owner's "merge N" (critical: kill switch and halt, auth step-up, grants migration, CI workflow change).
- **Next recommended task:** TD-17 (#191), then S4-03 only after TD-17 is merged (A57).

## 2026-12-09 Docs: TD-18 to TD-21 filed (review of PRs #193 and #194)
- **Objective:** file the review's follow-ups as tickets, specs only (owner's instruction, 9 Dec 2026).
- **Implementation completed:** TD-18 (F1, oversized body refused before reading), TD-19 (F2, `request_id_reuse` answers `approval_id` null), TD-20 (F3, `RISK_SERVICE_KEY` rotation with a bounded previous key, before S4-09), TD-21 (N2, S4-09 re-checks the halt immediately before sending an entry); BACKLOG rows added.
- **Tests executed:** governance check (VERIFIED, see the PR). No code.
- **Known limitations:** the GitHub issues are not published yet; publish them with `.github/scripts/publish_phase_issues.sh` after this PR merges, so the specs and issues stay in step. State is FILED: refinement and READY belong to Claude Web and the owner.
- **Outstanding dependencies:** the owner's "merge N" (docs-only, not a governance document).
- **Next recommended task:** none from this PR.

## 2026-12-09 S3-04 (#50): backtest runner, baselines and doubled-cost reports
- **Objective:** one command runs a strategy through Freqtrade, re-fills it at 1x and 2x costs, computes the metrics, compares against hold-cash and buy-and-hold BTC, splits by pair and regime, and writes a reproducible report to private storage (FR-16).
- **Implementation completed:** `backtest.candles` (load from `candles`; gap check, no interpolation), `backtest.freqtrade_job` (pinned image from compose, `--network none`, guard first, read-only mounts; markets from the committed public `exchangeInfo` snapshot, which also gives the exchange rules), `backtest.regime` (simple trend and ATR label until S5-09), `backtest.report` (accounting, mark-to-market equity on a labelled simulated balance, metrics as Decimal strings, baselines, splits, inputs hash, JSON and Markdown; `NoCost` refused), `backtest.run` (CLI; exit 2 refused, 3 Freqtrade, 4 store). `fills.atr_at` exposes the fill rules' ATR for the baseline.
- **Design decisions for review:** (1) Market metadata from a committed snapshot of Binance's public `exchangeInfo` (three pairs; public data, no key) so Freqtrade makes no exchange call; re-check it before G1. (2) The catalog strategy id is the snake_case form of the Freqtrade class (`SignalWithStop` -> `signal_with_stop`), the pattern `research_runs` requires. (3) The runner's verdict is at 2x costs: `inconclusive` below 30 trades, `pass` only if net PnL is positive and beats both baselines; it is not a gate assessment. (4) An `open_at_end` position is marked to market in the equity curve and is not counted as a closed trade.
- **Tests executed (local, VERIFIED, throwaway TimescaleDB):** `ruff`, `ruff format`, `mypy` (219 files), no-float check clean; `backtest/tests` 191 passed, `backtest/src` coverage **98.50%** (gate 95%). Local evidence with the pinned Freqtrade image: a 3-day synthetic BTC/USDT run of `SignalWithStop` exited 0 twice with the same inputs hash and the same report address (byte-identical report); redacted summary: `strategy=SignalWithStop verdict=inconclusive inputs_hash=085f5f41...`.
- **Results:** CI: see the PR.
- **Security findings:** none. Reports stay in the research store (outside the repository); nothing from a run is committed.
- **Known limitations:** the Docker step runs only locally (CI's quality job has no Docker; adding it to the stack job would be a CI workflow change); the regime label is a placeholder for S5-09; 1m validation runs are possible (`--timeframe 1m`) but not yet exercised on real data.
- **Outstanding dependencies:** the owner's "merge N" (non-critical: research code, places no order).
- **Next recommended task:** S3-09a (#55); S3-05 depends on this PR.

## 2026-12-10 S3-09a (#55): owner-approved strategy configuration, database, API and engine loader
- **Objective:** versioned per-account strategy configurations; the account owner approves with a hardware key; risk increases take effect 24 hours after approval and can be cancelled; the engine runs only configurations in force (FR-11, FR-32, A15).
- **Implementation completed:**
  - **Migration 0014** (revises 0013): `strategy_configs`, `config_approvals` (composite FK into the configuration's account), forced RLS, and `strategy_config_propose`, `_approve` (bound to the stored `config_hash`; the database clock sets `effective_at`, +24 h for an increase) and `_cancel` (only before `effective_at`). No role writes either table directly; `api_app` and `trading_app` get SELECT.
  - **API** (`tradeapi.strategies`): `GET /api/v1/strategies`, `POST /api/v1/strategies/{strategy}/configs`, `POST /api/v1/configs/{id}/approve` (step-up `strategy_config.approve`, payload `{config_id, config_hash}`), `POST /api/v1/configs/{id}/cancel`. The server validates (A30 pairs, Decimal strings, no risk-limit fields), classifies against the configuration in force (cash to trading, a new pair, a larger allocation, a wider stop or any other changed or unknown field is an increase) and audits every action and refusal.
  - **Engine loader** (`engine/config_loader.py`): the latest approved, non-cancelled configuration in force at a given `now` per strategy; none means cash; an invalid newest row is skipped and reported without falling back to an older one (fail closed).
  - Docs: DATABASE_ARCHITECTURE, SECURITY_CONTROLS; CI's no-float check covers the new modules.
- **Design decisions for review:** (1) The account owner proposes and approves (ADR-012 account scope); the ticket's "Admin proposes" has no account scope under RLS. (2) Platform-owner approval of another account's configuration (decision 1's "or the platform owner") is not built. (3) An approved configuration cannot be cancelled once in force: a new decreasing configuration replaces it at once. (4) A later increase approved before a decrease still takes over at its own `effective_at` (the latest in force wins); the owner can cancel it.
- **Tests executed (local, VERIFIED, throwaway TimescaleDB and Redis):** `ruff`, `ruff format`, `mypy` (223 files), no-float check clean; `db/tests/test_strategy_config.py` and `test_isolation.py` (with both new tables in the cross-account probes) 177 passed; loader 14 passed (frozen clock: not in force one second before `effective_at`, in force at it); API routes, RBAC inventory and step-up actions 53 passed; classification table 31 passed.
- **Results:** CI: see the PR.
- **Security findings:** none open.
- **Known limitations:** no form (S3-09b, after S2-05b); platform-owner approval not built; the loader is not yet wired into the Freqtrade strategies (S4-09 and S3-06 read it).
- **Outstanding dependencies:** the owner's "merge N" (critical: configuration that feeds orders, step-up, a migration with RLS and grants, a CI workflow change). Migration order with #193.
- **Next recommended task:** S3-06 depends on S3-04 (#195); the research track is at its two-PR limit.

## 2026-12-11 S7-01 Part A (#93): paper-versus-backtest comparison tool
- **Objective:** a tested comparison of a paper result set with a backtest over the same window, against tolerances the caller supplies, before any paper run exists.
- **Implementation completed:** `backtest/src/backtest/paper_compare.py` (new; `calibrate.py` untouched). Compares net return, trade count, total fees, expectancy and win rate (relative deviation) and slippage (observed over modelled ratio); each is met, not met or unavailable (a zero or missing backtest value is never met). `Tolerances` has no default (O11). The paper side comes from `tradecore.metrics` (`Summary.from_metrics`), the backtest side from an S3-04 report at 1x costs or a documented summary file. Decimal only; floats refused, also in JSON. CLI writes JSON and Markdown under `backtest/.private/` only, labelled simulated, no clock (same inputs, same bytes).
- **Tests executed (local, VERIFIED):** `backtest/tests/test_paper_compare.py` 59 passed, module coverage 99.28% (branch); full `backtest/tests` 408 passed, `backtest/src` 98.77% (gate 95%); ruff, ruff format, mypy, no-float check, bandit clean.
- **Security findings:** none. No dependency; no result committed (A32).
- **Known limitations:** no real paper data (Part B); the re-fit, re-running G1/G2 and the calibration report are Part B; per-trade P&L distribution is compared through expectancy and win rate, not a full distribution test.
- **Outstanding dependencies:** the owner's "merge N" (non-critical: research tooling); O11 tolerances (owner).
- **Next recommended task:** S6-09 Part A (stacked on this PR).

## 2026-12-11 S6-09 Part A (#91): weekly paper-report builder
- **Objective:** the weekly report the paper run must produce, built and tested before the run exists.
- **Implementation completed:** `backtest/src/backtest/paper_report.py` with a CLI; format `paper-trades/v1` documented in the module and `docs/research/PAPER_TRADE_EXPORT.md` (indexed in docs/README.md). Refusals name the line and reason (other label, float, missing or unknown field, non-UTC time, time outside the window, pair, side, range). Metrics from `tradecore.metrics` over a daily realised-equity curve; the S7-01 Part A comparison (stacked on #250) with all tolerances required; unhandled errors against zero. Every value SIMULATED; unavailable where it cannot be computed (an empty window shows no zeros). Output under `backtest/.private/` only; same inputs, same bytes.
- **Tests executed (local, VERIFIED):** `backtest/tests/test_paper_report.py` 47 passed, module 99% (branch); full `backtest/tests` 455 passed, `backtest/src` 98.82%; ruff, ruff format, mypy (281 files), no-float check, bandit, governance check clean.
- **Security findings:** none. No engine, Freqtrade, database or API change; no dependency; no result committed (A32).
- **Known limitations:** no real paper run (Part B, after S6-02 to S6-08); the engine-side shared fill model and its parity test are Part B; the export holds closed long round trips only (spot, v1).
- **Outstanding dependencies:** #250 first (stacked); the owner's "merge N" (non-critical).
- **Next recommended task:** S6-09 Part B after S6-02 to S6-08.

## 2026-12-11 S7-04 Part A (#96): audit-chain anchors and the tamper drill
- **Objective:** close the S2-06 gap (a superuser who edits a row and recomputes every later hash and the head) with head anchors kept outside the database.
- **Implementation completed:** `tradeapi.audit.anchor` (`--out <file>`; verifies first, also against the file's earlier anchors, in one REPEATABLE READ snapshot; refuses a path inside a git work tree; appends only; never reads `details`). `tradeapi.audit.verify --anchors <file>`: new reasons `anchor_mismatch` and `anchor_beyond_head`; malformed, empty or unreadable anchor file exits 2 naming the line number only. Without `--anchors`, output and exit codes unchanged. Docs: DATABASE_ARCHITECTURE, SECURITY_CONTROLS.
- **Tests executed (local, VERIFIED):** `api/tests/test_audit_anchor.py` and the unchanged `api/tests/test_audit_verify.py`: 47 passed, `tradeapi.audit` 98.68% (branch). `db/tests/test_audit_anchor_drill.py` (4 tests, the drill) on a throwaway `timescale/timescaledb:2.32.2-pg16`; full `db/tests`: 637 passed. ruff, ruff format, mypy (280 files), bandit clean.
- **Security findings:** none. No migration, no change to how audit rows are written, no grant, role or dependency change.
- **Known limitations:** the local anchor file is not write-once; nothing takes anchors on a schedule yet (Part B: nightly job, Object Lock bucket after the owner's A42 approval, S6-04 alert).
- **Outstanding dependencies:** the owner's "merge N" (non-critical: read-only tooling and tests).
- **Next recommended task:** S7-04 Part B after S6-03.

## 2026-12-11 Docs: backlog sync before batch 11c (#247)
- **Objective:** record the batch 11c Claude Web refinements before their tickets start.
- **Implementation completed:** Part A refinements, to the full ticket standard, for S7-01 (#93, comparison tool in `paper_compare.py`; the "Files or components" line corrected, `calibrate.py` left alone), S6-09 (#91, weekly paper-report builder, stacked on S7-01 Part A) and S7-04 (#96, local anchors, `verify --anchors`, the tamper drill). BACKLOG: the three rows and the batch 11c Now table. S7-02 unchanged (no "approve D4").
- **Tests executed:** governance check, 0 problems (VERIFIED). No code.
- **Known limitations:** the batch 11 step 0 items (the batch 11 file, including step 0.3) were not available to Claude Code; only what batch 11c states is recorded (NOT VERIFIED against batch 11).
- **Outstanding dependencies:** the owner's "merge N" (docs-only, not a governance document).
- **Next recommended task:** D3 S7-04 Part A, B1 S7-01 Part A.
