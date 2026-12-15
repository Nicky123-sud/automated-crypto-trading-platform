# Phase 4 (risk and execution): status report, 15 Dec 2026 (updated 16 Dec 2026, run 2)

This is a **status report, not a phase completion report.** Phase 4 cannot complete while S4-04 Part B, S4-08, S4-11, S4-12 Part B and S4-15 wait for the owner. Each item below is labelled with exactly one state: Completed (merged with evidence), In review (PR open), Built (on a branch, PR held by a cap), Blocked, Awaiting owner, or Not started.

State as of `main` = `b0ef7e9`. GitHub milestone "Phase 4": 10 closed, 21 open.

## Per issue

| Issue | Scope | State | PR / commit |
|---|---|---|---|
| #59 S4-01 | ADR-011, source of truth | Completed (ADR Provisional, A41) | closed |
| #60 S4-02 | Risk service skeleton, approval contract | Completed | closed |
| #61 S4-03 | Equity, start-of-day snapshot, capital floor | Completed | closed |
| #62 S4-04 | Pre-trade checks | Part A completed; **Part B awaiting owner** (exposure-cap values) | #237 |
| #63 S4-05 | Daily loss limit, L1 pause | Completed | closed |
| #64 S4-06 | Permission gate, "not trading because" | **In review**: Part A, PR #311 (stacked on #310); threshold values awaiting owner | #311 |
| #65 S4-07 | Persistent halt (S4-07a) | Completed | closed |
| #235 S4-07b | Cancel entry orders on halt | Not started (next run; needs #309's L2) | none |
| #66 S4-08 | L3 kill-switch exit ladder | **Blocked**: S4-10 and S4-11 runs; owner testnet authorisation | none |
| #67 S4-09 | Freqtrade risk client | Completed (`94d8baf`); stays open for its owner-run testnet case | #264 |
| #68 S4-10 | Order lifecycle | Completed (`1303026`); stays open for the owner-authorised testnet runs | #219 |
| #69 S4-11 | Exchange-side stop on every entry | **Blocked**: the owner's M19 probe run | none |
| #70 S4-12 | Reconciler and order trace | **In review**: Part A, PR #309 (review fixes R-1 to R-3 pushed 16 Dec at `1abaf63`, re-review requested); Part B **blocked** (S4-11, owner's induced-difference run; it also wires the reconciler's schedule) | #309 |
| #71 S4-13 | Capital ledger, sweep instruction | Not started: starts after #309 merges; the ratio (O1) awaits owner | none |
| #72 S4-14 | Adversarial suite | Parts A and B completed (#244, #272); follow-ups in review (#312); Part C after scopes merge | #312 |
| #73 S4-15 | Kill-switch drill on testnet | **Blocked**: owner authorisation of the run | none |
| #234 S4-16 | Orders and fills view | Parts A and B completed (#265, #271, #274) | closed PRs |
| #297 S4-17, #298 S4-18, #299 S4-19 | Risk page, positions page, completion report | Not started (not in this run's scope) | none |
| #191 TD-17, #215 TD-19, #216 TD-20, #245 TD-30, #262 TD-34 | Risk service hardening | Completed | closed |
| #214 TD-18 | Oversized body refused | Merged (#225); **awaiting owner** "accept #214 wording" | #225 |
| #217 TD-21 | Halt re-check before send | Folded into S4-09; open for the owner-run testnet case | #264 |
| #261 TD-33 | Per-account caller keys + N2 | Not started (next run; stacked on TD-36's branch) | none |
| #266 TD-35 | Column-level grant | **In review**: PR #310 (stacked on #309) | #310 |
| #267 TD-36 | Halt-check request id | **Built**: `fix/267-halt-check-request-id` (`49eb00f`); PR held by the A59 workstream A cap | none yet |
| #268 TD-37 | Confirm rate within the approval | **Awaiting owner**: held until A61 is in effect (its recording PR, #204, after #270) | none |

## Tests and security checks (this run, real results)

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
| "merge N" on #309, then #310, then #311 (critical) | the reconciler and entry block; the column grant; the permission gate; frees workstream A slots for TD-36 and the next scopes |
| Merge #270, then the A61 recording PR (#204) | A61's caps; TD-37 (#268) |
| Exposure-cap values (S4-04 Part B) | entries past `exposure_caps_not_configured` |
| The S4-06 threshold values (listed in #311) | entries past the permission gate |
| O1 profit-split ratio | S4-13 sweep instructions (none is produced until then) |
| Named testnet runs (S4-10, S4-11 M19 probe, S4-12 Part B, S4-15) | S4-08, S4-11, S4-12 Part B, S4-15 |
| "accept #214 wording"; the owner-run testnet cases of #67 and #217 | closing those issues |
| ADR-011 / A41 approval | ADR-011 from Provisional to Approved |
| The v_order_trace reader decision (#309) | an API reader for the order trace |

## Open risks
- Found in the review of #309 (R-1), fixed in place on 16 Dec 2026, not yet re-reviewed: a fill landing during a reconciliation run could raise a false L2 halt during normal trading (three races). The fix counts fills by id, reads balances first, treats a just-filled order as in flight, and re-reads once after the 10 s window before any L2; four race tests failed on the old head and pass now.
- Every entry is refused today, by design: the gate has no approved threshold and the exposure caps are unset.
- Three migration PRs are stacked (#309 0019, #310 0020, #311 0021); each must merge in that order, and a later branch is rebased if an earlier one changes.
- A deposit, withdrawal or testnet balance reset outside the platform halts the account through the reconciler (the safe failure ADR-011 accepts); the owner should expect it after a testnet reset.
