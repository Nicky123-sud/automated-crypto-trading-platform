# Baseline audit, 3 Dec 2026

Re-audit of the repository and its GitHub state, done before the project execution system was installed (issue #32). This audit replaces the "Project status audit and execution roadmap, 3 Dec 2026" as the current snapshot. That document stays as source material.

Each finding carries one of these labels:
- **VERIFIED**: checked by a command or API call quoted here.
- **INFERRED**: follows from verified facts but was not checked directly.
- **NOT VERIFIED**: could not be checked from this session.
- **BLOCKED**: needs something this session cannot do.
- **OWNER DECISION REQUIRED**.

Auditor: Claude, in a cloud session that has GitHub REST access through the `gh` CLI. This session has no Binance access, because the session proxy blocks Binance hosts.

## 1. Repository identity and settings

All of these were checked with `gh api repos/Nicky123-sud/automated-crypto-trading-platform` and its sub-endpoints at **05:33 UTC on 3 Dec 2026**.

| Item | Result | Label |
|---|---|---|
| Repository | `Nicky123-sud/automated-crypto-trading-platform`, default branch `main` | VERIFIED |
| Visibility | `public` (`private: false`) | VERIFIED |
| Visibility history | Private from 04:31:49 UTC to about 05:00 UTC on 3 Dec. The owner confirmed public at 05:34 UTC (decision A24) | VERIFIED (API and owner) |
| `main` head | `ea723b694490abeb4268d2bf9cbda76541ec60dc` (S1-11, PR #25), 12 commits. No commit reached `main` during the private interval | VERIFIED |
| Branch protection | `GET /branches/main` returns `protected: true` | VERIFIED |
| Ruleset 28615675 "Protect main" | `enforcement: active`, 0 bypass actors. Rules: deletion, non_fast_forward, required_linear_history, pull_request, required_status_checks | VERIFIED |
| Merge settings | Squash only (merge commit and rebase off); delete branch on merge on | VERIFIED |
| Private vulnerability reporting | `enabled: true` | VERIFIED |
| CodeQL | The workflow "CodeQL" (dynamic) is listed as `active`. The default-setup and alerts endpoints return 403 "Resource not accessible by integration" to this token | NOT VERIFIED (owner to confirm it runs and that the #29 alerts are visible) |
| Secret scanning, push protection, Dependabot alerts | `security_and_analysis` is not returned to this token | NOT VERIFIED (owner to confirm) |
| Actions minutes | Not readable | NOT VERIFIED (unmetered while public) |

## 2. Pull requests, issues, branches, runs

**Pull requests** (`GET /pulls?state=all`):

| PR | State | Content | Finding |
|---|---|---|---|
| #31 | Open, ready, green | Decisions A23 (owner merges every PR) and A24 (visibility) | Awaiting the owner's merge |
| #28 | Open, draft, green | S1-13 knowledge base: roadmap, 72 specs for Phases 2 to 9, architecture, security and operations documents, constitution (A21) | Merge-rule and visibility text corrected on 3 Dec. Superseded by the issue #32 PR, which contains it |
| #26 | Open, draft, green | S1-09 order-book and trade recorder | Evidence run in progress (section 4) |
| #25, #24, #23, #22, #21, #19, #18, #17, #16, #14 | Merged | S1-11, S1-12, S1-08, S1-10, S1-05, S1-04, S1-07, S1-06, S1-03, S1-02 | Merged by Claude under A20, which was in force at the time |
| #20, #15 | Closed, unmerged | Stale evidence branch; the S1-03 canary (failed on purpose) | Correct |
| #1 | Merged | Phase 0 package | Done |

**Issues:** open #2 (S1-01), #10 (S1-09), #11 (S1-10), #12 (S1-11), #27 (S1-13), #29 (CodeQL alerts), #30 (A23 merge rule) and #32 (this work). Closed: #3 to #9 and #13. The milestone "Phase 1" was 8 closed and 7 open before #32. Milestones for Phases 0 and 2 to 9 exist and are empty. Label: VERIFIED.

**Branches:**
- `main`
- `docs/27-knowledge-base` (#28)
- `docs/30-merge-authority` (#31)
- `docs/32-execution-system` (this PR)
- `feat/10-orderbook-recorder` (#26)
- `evidence/s1-09-recorder` (live run; keep)
- `evidence/s1-11-spikes` (stale; delete once #12 closes)

Label: VERIFIED.

**Workflow runs:**
- The last `ci` run on `main` is 47012296857, a success at 01:31 UTC on `ea723b6`.
- Every PR run since then is green: the latest runs on #28 and #31 succeeded.
- Recorder evidence run 47004145959:
  - segment 1 completed successfully from 00:32:45 to 05:23:34 UTC;
  - segment 2 has been running since 05:23:37;
  - segments 3 to 5 are queued.
  - The run should finish at about 01:30 UTC on 4 Dec.

Label: VERIFIED.

## 3. Local validation on `main` (`ea723b6`)

These commands ran in a clean worktree of `origin/main` from 05:34:06 to 05:34:20 UTC. The toolchain was `uv 0.11.32` with Python 3.12.

| Command | Result | Label |
|---|---|---|
| `uv sync --locked --python 3.12` | OK | VERIFIED |
| `uv run ruff check .` | All checks passed | VERIFIED |
| `uv run ruff format --check .` | 79 files already formatted | VERIFIED |
| `uv run mypy` | Success: no issues found in 36 source files | VERIFIED |
| `uv run pytest -q` | **1166 passed, 2 skipped** in 1.86 s. The skips are `db/tests/test_candle_store.py` and `db/tests/test_migrations.py` (DATABASE_URL not set; they run in the CI `database` job) | VERIFIED |
| `python3 .github/scripts/governance_check.py` | 116 tracked files, 0 problems | VERIFIED |
| `uv run pytest --cov=libs/tradecore/src/tradecore --cov=engine` | `config`, `keycheck`, `money` and `sizing` at 100%; `metrics` and `nofloat` with one statement missed each. `engine/downloader/__main__.py` (78 statements) and `store.py` (33) at **0%** in unit tests. Total over the measured paths: 85% | VERIFIED |
| Database suites | Not run locally; green in CI (`database` job) | VERIFIED via CI only |
| Testnet commands (`engine.keycheck`, `spikes/m19 info`) | Not run. Binance answers HTTP 451 to GitHub runners and the session proxy blocks it | BLOCKED (owner's machine) |

## 4. Sprint 1 status by issue

| Task | Issue / PR | State | Evidence or gap |
|---|---|---|---|
| S1-01 Governance baseline | #2 | Open | Files, templates and the ruleset are in place and enforced again. The settings screenshot and the rejected direct-push evidence (owner runs it) are not recorded yet |
| S1-02 Tooling | #3 / PR #14 | Done | Merged with evidence |
| S1-03 CI and scans | #4 / PR #16 | Done | Canary #15 failed as designed |
| S1-04 Local stack | #5 / PR #19 | Done | CI `stack` job |
| S1-05 Migrations | #6 / PR #21 | Done | CI `database` job |
| S1-06 Money core and sizing | #7 / PR #17 | Done | 100% coverage on money, sizing and config |
| S1-07 Metrics | #8 / PR #18 | Done | Known-answer tests |
| S1-08 Candles | #9 / PR #23 | Done | 3,737,396 rows (run 47004143076); the rerun inserted 0 |
| S1-09 Recorder | #10 / PR #26 | In progress | Segment 1 of 5 succeeded; the results are not yet recorded |
| S1-10 Key checker | #11 / PR #22 | Open | Code merged. The read-only testnet run on the owner's machine is not recorded |
| S1-11 Spikes | #12 / PR #25 | Open | M18 evidenced (ADR-009). M19 `info` not run; M19 `probe` not authorised |
| S1-12 Terraform | #13 / PR #24 | Done | validate passes; Checkov 38 passed, 0 failed; never applied |
| S1-13 Knowledge base | #27 / PR #28, #32 | In progress | This PR |
| #29 CodeQL alerts | #29 | Open | Visible again only if CodeQL runs; owner decision (fix-forward recommended) |
| #30 Merge rule | #30 / PR #31 | Open | Awaiting the owner's merge |

**Phase status:**
- Phase 0: complete (VERIFIED: PR #1, A19).
- Phase 1: in closeout, with 8 of 13 tasks done.
- Phases 2 to 9: not started. There is no code under `api/`, `web/`, `risk/`, `watchdog/` or `ml/` (VERIFIED: `git ls-tree origin/main`).

## 5. Drift found between documents, GitHub and code

| # | Drift | Resolution in this PR |
|---|---|---|
| D1 | The register and PR #28 said the repository was private (written during the 04:31 to 05:00 interval). GitHub says public with the ruleset enforced | A24 records public visibility; private wording removed |
| D2 | PR #28 numbered the constitution A21 and a draft routine-merge policy A22. PR #31 first numbered the owner's merge rule A21. The owner's 3 Dec audit calls the merge rule "A21" | Final numbers: A21 is the constitution, A22 the draft policy (not adopted), A23 the owner's merge rule and A24 visibility. The register maps the audit's "A21" to A23 |
| D3 | The roadmap and acceptance criteria present G4 as an approved gate. The 3 Dec audit and the master instructions say G4 is pending the owner's decision | G4 is marked **Pending owner decision (O17)** everywhere |
| D4 | The 3 Dec audit estimated the recorder end at about 01:00 to 01:15 UTC on 4 Dec. Segment 1 ended at 05:23 UTC, about 4 h 51 min after it started | The new estimate is about 01:30 UTC on 4 Dec, after four more segments and their handovers |
| D5 | The downloader CLI and store have 0% unit coverage | Recorded as technical debt; ticket TD-01 before Sprint 3 relies on them |
| D6 | The SDLC document's example values (1% risk per trade, 3% daily loss) | Not used. The approved values are 0.5% (A3) and 2% (A5), verified in `config/risk.toml` |
| D7 | PR #28's issue specs use a 16-field format. The master instructions require a fuller ticket standard | The ticket standard is added, with a refinement rule: a ticket must meet the full standard before it can be READY ([EXECUTION_PROTOCOL.md](../EXECUTION_PROTOCOL.md)) |

## 6. Safety invariants, current code

Nothing in the current code can place an order:
- Freqtrade is locked to dry-run, by the guard and by the `--dry-run` flag.
- There is no order client.
- The halt is seeded halted.

| Invariant | State | Label |
|---|---|---|
| Spot only, approved pairs | Guard refuses non-spot, margin and other pairs | VERIFIED (tests) |
| Risk per trade 0.5%, drawdown 10%, daily loss 2% | `config/risk.toml` values; loader refuses higher values | VERIFIED |
| Runtime drawdown and daily-loss enforcement | **Not implemented** (Sprint 4) | VERIFIED absent |
| Independent fail-closed risk service | **Not implemented** (Sprint 4). ADR-009 shows that Freqtrade fails open by default | VERIFIED absent |
| Decimal-only money | `tradecore.money` plus the no-float AST check | VERIFIED |
| Withdrawal-permission keys refused | Key checker: all 1,024 permission combinations tested (mocked) | VERIFIED (mocked); testnet run BLOCKED |
| Append-only audit and ledger | Database grants deny UPDATE and DELETE (CI test); no writers yet | VERIFIED |
| Idempotent orders, reconciliation | **Not implemented** (Sprint 4) | VERIFIED absent |

## 7. Not verified in this audit
- CodeQL runs and alert state, secret scanning, push protection and Dependabot (token 403).
- Whether the owner has run any testnet command locally. Nothing is recorded, so it counts as not done.
- Recorder results for segments 2 to 5 (still running).
- Database suites locally (CI only).

## 8. Owner briefing (summary)

**Verified:**
- `main` is green and protected again.
- Sprint 1 code is complete apart from the S1-09 merge.
- There are 1,166 passing tests.

**What remains in Sprint 1 (closeout tickets CO-1 to CO-9 in [docs/sprint-1/closeout/](../sprint-1/closeout/)):**
- governance evidence;
- two read-only testnet runs on the owner's machine;
- the recorder evidence;
- merges of #31 and this PR;
- issue #29;
- the Phase 1 completion report.

**Owner actions now:**
- merge #31, then this PR;
- confirm CodeQL and secret scanning are on;
- run the read-only keycheck with a testnet key (CO-3, the READY ticket; Claude Code runs it with the owner);
- decide G4 (O17);
- later, accept the segmented recorder run as meeting "24 hours unattended".

**Safe for Claude Code next:** CO-3 only, as defined in its ticket.

**Prohibited:**
- Sprint 2 or later;
- the M19 order probe;
- any order, live mode, production key, risk-limit change, `terraform apply` or cloud spend;
- merging.
