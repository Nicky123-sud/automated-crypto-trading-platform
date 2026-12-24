# Phase 4 (risk and execution): status report, 24 Dec 2026 (first written 15 Dec 2026)

This is a **status report, not a phase completion report.** Phase 4 cannot complete while the S4-06 thresholds, S4-08, S4-11, S4-12 Part B and S4-15 wait for the owner. Each item below is labelled with exactly one state: Completed (merged with evidence), In review (PR open), Built (on a branch, PR held by a cap), Blocked, Awaiting owner, or Not started.

State as of `main` = `d77d42f`. GitHub milestone "Phase 4": 15 closed, 26 open (#325 to #331 and #344 were filed on 24 Dec; the specs of #325 to #331 are in PR #337).

## Per issue

| Issue | Scope | State | PR / commit |
|---|---|---|---|
| #59 S4-01 | ADR-011, source of truth | Completed (ADR Provisional, A41) | closed |
| #60 S4-02 | Risk service skeleton, approval contract | Completed | closed |
| #61 S4-03 | Equity, start-of-day snapshot, capital floor | Completed | closed |
| #62 S4-04 | Pre-trade checks | Completed: Part A (`1eddd46`), Part B caps for simulated and testnet accounts (`96b2566`; A68, A72) | #237, #338 |
| #63 S4-05 | Daily loss limit, L1 pause | Completed | closed |
| #64 S4-06 | Permission gate, "not trading because" | Part A completed (`0945660`); threshold values **awaiting owner**, after calibration and backtests | #311 |
| #65 S4-07 | Persistent halt (S4-07a) | Completed | closed |
| #235 S4-07b | Cancel entry orders on halt | Completed in code (`5f3eab6`); stays open for the owner-run testnet case and the halt watcher (S4-12 Part B) | #316 |
| #66 S4-08 | L3 kill-switch exit ladder | **Blocked**: S4-10 and S4-11 runs; owner testnet authorisation | none |
| #67 S4-09 | Freqtrade risk client | Completed (`94d8baf`); stays open for its owner-run testnet case | #264 |
| #68 S4-10 | Order lifecycle | Completed (`1303026`); stays open for the owner-authorised testnet runs | #219 |
| #69 S4-11 | Exchange-side stop on every entry | **Blocked**: the owner's M19 probe run | none |
| #70 S4-12 | Reconciler and order trace | Part A completed (`fcce185`); Part B **blocked** (S4-11, owner's induced-difference run; it also wires the schedule and the halt watcher) | #309 |
| #71 S4-13 | Capital ledger, sweep instruction | Part A completed (`c2bd319`); Part B open; the ratio (O1) stays unset | #317 |
| #72 S4-14 | Adversarial suite | Parts A and B and their follow-ups completed; Part C not started | #244, #272, #312 |
| #73 S4-15 | Kill-switch drill on testnet | **Blocked**: owner authorisation of the run | none |
| #234 S4-16 | Orders and fills view | Parts A and B completed; the issue is still open | #265, #271, #274 |
| #297 S4-17, #298 S4-18, #299 S4-19 | Risk page, positions page, completion report | Not started (not in this run's scope) | none |
| #325 S4-20, #326 S4-21 | Practice account books, equity and balance source | Practice part completed (`2e81675`; ADR-017); the testnet part is open; follow-ups in TD-42 (#344) | #341 |
| #191 TD-17, #215 TD-19, #216 TD-20, #245 TD-30, #262 TD-34 | Risk service hardening | Completed | closed |
| #214 TD-18 | Oversized body refused | Completed; the owner accepted the wording on 24 Dec 2026 (A65; closed) | #225 |
| #217 TD-21 | Halt re-check before send | Folded into S4-09; open for the owner-run testnet case | #264 |
| #261 TD-33 | Per-account caller keys + N2 | Completed (`2633add`) | #315 |
| #266 TD-35 | Column-level grant | Completed (`d9b9709`) | #310 |
| #267 TD-36 | Halt-check request id | Completed (`619fba9`) | #314 |
| #268 TD-37 | Confirm rate within the approval | **Awaiting owner**: held until A61 is in effect (its recording PR, #204, after #270) | none |
| #318 TD-38 | Caller-key wiring, account status in single-key mode, counters | Not started | none |
| #319 TD-39 | Cancel-on-halt follow-ups | Not started | none |

## Tests and security checks (runs of 15 and 16 Dec, historical; #309 to #317, #338 and #341 have since merged, results in the progress register)

| PR / branch | Local results | CI |
|---|---|---|
| #309 S4-12 Part A | reconciliation DB 20, risk and adversarial DB 109, affected suites 981, pure 47; 8 mutation checks fail as intended | all checks pass on the head |
| #310 TD-35 | orders DB and 0020 round trip 35, S4-16 API 21; mutation fails as intended | all checks pass on the head |
| #311 S4-06 Part A | risk 405, risk DB 96, function/route/RBAC/OpenAPI 22, web 226; 3 mutations fail as intended | all checks pass on `b2ee968`; restacked on #309's fixes (`fb8a0f7`): 0019 to 0021 DB tests and round trips 69 passed |
| #312 test follow-ups | engine 13, fills DB 16, backtest 77; 3 mutations fail as intended | all checks pass |
| `fix/267-halt-check-request-id` | risk and engine 1010, halt-check DB 6; 2 mutations fail as intended | no PR yet |

Security finding fixed in this run: a definer view (`v_order_trace`) would have returned every account's orders, because the migration role is a superuser in compose and CI (caught by the cross-account test; the view is now `security_invoker`). Bandit and ruff found nothing on the changed Python; no dependency was added or upgraded.

## Owner input and what each unlocks

| Owner input | Unlocks |
|---|---|
| Merge #270, then the A61 recording PR (#204) | A61's caps; TD-37 (#268) |
| The recorder run, calibration and backtests, then the S4-06 threshold values | entries past the permission gate |
| O1 profit-split ratio | S4-13 sweep instructions (none is produced until then) |
| Named testnet runs (S4-10, S4-11 M19 probe, S4-12 Part B, S4-15) | S4-08, S4-11, S4-12 Part B, S4-15 |
| The owner-run testnet cases of #67, #68, #217 and #235 | closing those issues |
| ADR-011 / A41 approval | ADR-011 from Provisional to Approved |
| The v_order_trace reader decision (#309) | an API reader for the order trace |

## Open risks
- The review of #309 found that a fill during a reconciliation run could raise a false L2 halt (three races). Fixed and tested before the merge.
- Every entry is refused today, by design: the gate thresholds (#64) and the stop-distance limits have no approved values.
- The cancel-on-halt pass has three low findings (TD-39) and nothing calls it yet; they are fixed before the halt watcher is wired.
- In single-key mode a disabled account whose halt was cleared is not refused (TD-38, K-4); this is fixed before the first approved entry.
- A deposit, withdrawal or testnet balance reset outside the platform halts the account through the reconciler (the safe failure ADR-011 accepts); the owner should expect it after a testnet reset.
