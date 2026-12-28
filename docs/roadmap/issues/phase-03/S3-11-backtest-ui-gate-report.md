# [S3-11] Backtest pages and G1/G2 gate report

| Field | Value |
|---|---|
| ID | S3-11 |
| Phase | 3: Trading research and backtesting |
| State | Part A **DONE** (PR #252, `2cacb50`); Part B **DONE** (PR #253, `07ad29a`); B1 **DONE** (PR #259, `848d9a4`) and C2 **DONE** (PR #260, `aad5027`); the browser case of Part B **IN REVIEW** (#181 is merged); the Phase 3 gate report needs real G1/G2 runs. #57 stays open |
| GitHub | #57 (published 3 Dec 2026 on the owner's instruction, A25; label `status:not-authorised`) |
| Labels | `priority:medium`, `type:feature`, `area:frontend`, `area:backend` |
| Depends on | S3-04, S3-05, S3-10; S2-11 (Playwright in CI); reuses S2-10's chart library |
| Requirements | FR-16 (reports in the UI), FR-17 |

## Ticket control (full standard, EXECUTION_PROTOCOL.md section 6)

Refined by Claude Web on 8 Dec 2026 against `main` at `29f3afe`, after the owner's decisions of 8 Dec 2026, 03:28 UTC (A42 to A47). **Every PR for this ticket waits for the owner's "merge N" (A47); Claude Code never self-merges.**

| Item | Value |
|---|---|
| Branch | `feat/57-backtest-pages` |
| Owner approvals | Before merging: the owner's "merge N" (A47). Not critical under A34 unless it adds a package |
| New dependencies | None (Lightweight Charts from S2-10) |
| Migration | None (reads `research_runs` through `api_app` SELECT, S3-10) |

### Decisions (refinement)
1. The API reads the private store server-side; parameters are visible to Admin and Owner only, never Viewer.
2. Every simulated figure carries the `simulated` label (A40); with the backend returning nothing, no number appears.
3. The gate report in `docs/reports/` holds verdicts and reasons only, no parameters or balances.

### Acceptance criteria
As below; Playwright passes on a fixture report labelled as sample.

### Rollback
Revert the PR.

## Part A: report read API, PostgreSQL metadata only (DONE, PR #252, `2cacb50`)

| Item | Value |
|---|---|
| Branch / PR | `feat/57-report-api-a`, PR #252 (merged 14 Dec 2026 on the owner's instruction, A59) |
| Critical? | No: no migration, no grant, no new dependency |
| Owner approvals | Scope approved 11 Dec 2026; merged on the owner's "merge the unmerged" (14 Dec 2026) |
| Scope | `GET /api/v1/backtests` (paged: `limit` 1 to 100, default 20; `offset` 0 to 10,000; optional `strategy`) and `GET /api/v1/backtests/{run_id}`, reading `research_runs` joined to `research_artifacts` through `api_app` (SELECT since 0012). Served: run id, strategy, run kind, period, pairs, `config_hash`, `inputs_hash`, the artifact's SHA-256, kind and size, `code_commit`, created time, the verdict and the metrics JSONB as written; each value labelled `simulated` or `unavailable`, never `live`. Never served: `object_key`, `backend`, a bucket, host, path or parameter value. RBAC: `platform_admin` (platform admin and owner, admin context). The runner evaluates G1 on every new run (criteria unchanged): the row's verdict is G1's and its metrics carry one `g1_<criterion>` flag per criterion |
| Acceptance (met) | Known answers for list and detail; empty result is an empty list; RBAC matrix (24 cases) and explicit owner, admin, trader, viewer, viewer-context owner and anonymous cases; a forbidden-field check on every response; labels; paging bounds; the runner records a G1 verdict; no `backtest` or `boto3` in the API's locked closure |
| Evidence | `api/tests/backtests/test_backtests.py`, `api/tests/rbac/test_startup_check.py`, `backtest/tests/test_runner.py`, `backtest/tests/test_runner_db.py`; CI 11/11 on the merged head |
| Rollback | Revert PR #252 |

**Hard limits (also in the API docs and the PR):**

1. **Report bodies** (full reports, trade lists, logs) are not served: `report_body` is always `unavailable` with its reason, never a fabricated value.
2. **Charts** (equity curves, drawdown) are not available, for the same reason: `charts` is `unavailable`.
3. **Historical G1 verdicts:** `research_runs` is append-only, so a run recorded before the runner evaluated G1 (no `g1_*` criterion flags in its metrics) is shown as `not_evaluated`, whatever its verdict column holds. Only a new run records a G1 verdict; nothing back-fills or rewrites old rows.
4. **Metrics** are only those the runner wrote to the `metrics` JSONB.
5. **Serving report bodies later** needs a separate read-only worker and the owner's approval of the S3 bucket's creation and spend (A42).

## Part B: backtest pages (DONE, PR #253, `07ad29a`; browser case in review)

| Item | Value |
|---|---|
| Branch / PR | `feat/57-backtest-pages`, PR #253 (stacked on #252; merged 14 Dec 2026) |
| Critical? | No: UI only, no package, CSP unchanged |
| Scope | `web/src/app/backtests/` (runs list, run detail) reading only Part A's endpoints; every value SIMULATED or UNAVAILABLE; report bodies and charts an explicit UNAVAILABLE state with the API's reason; verdict badge pass, fail, inconclusive or "not evaluated"; win rate never alone; admin context only (others get the forbidden state) |
| Acceptance (met) | Vitest (18): no number on screen when the backend answers nothing; labels; the badge; role gating; win rate never alone. Screenshots at 390 px and 1440 px on the never-merged branch `screenshots/57-backtest-pages` |
| Browser case | `web/e2e/backtests.spec.ts`, now that #181 is merged: the platform owner opens the list and one report, and an ordinary account cannot. The run is made up, named `sample_not_a_result` and stored by the CI seed, so the real API answers. Charts and the report body stay unavailable (Part A, limits 1 and 2) |
| Rollback | Revert PR #253 |

## B1: G1 verdict marked provisional while #223 is open (DONE, PR #259, `848d9a4`)

| Item | Value |
|---|---|
| Branch | `fix/57-g1-provisional`, from `main`. Non-critical. "Refs #57, #223" |
| Finding | R1 from Claude Web's review of #252: `backtest/g1.py` said no real verdict is recorded before the owner decides the sideways rule, but the runner records a G1 verdict on every new run |
| Scope | No criterion changes. `g1.py` gains `SIDEWAYS_RULE_STATUS = "proposed"` (the owner's decision sets `"approved"`); the runner writes `g1rule_sideways` with that value (the key never starts with `g1_`, so it is never read as a criterion); the API's `VerdictOut` gains `provisional: bool` (true when the marker is `"proposed"` or absent on an evaluated run) and the fixed `provisional_reason` "The sideways-period rule awaits the owner's decision (#223)"; `api/openapi.json` and `web/src/api/schema.ts` regenerated; `g1.py`'s docstring corrected |
| Tests | The runner records the marker; the API shows `provisional: true` for an evaluated run with the marker and for one without it, `false` for `"approved"`; `not_evaluated` runs unchanged; the forbidden-field check still passes |
| Follow-up | C2 (**DONE**, PR #260, `aad5027`): the pages show "fail (provisional)" and the reason |
| Rollback | Revert |

## Objective
Show backtest and walk-forward reports in the dashboard (equity curve, drawdown, full metrics, cost levels, baselines, G1/G2 verdict), and produce the Phase 3 gate report.

## Business justification
The owner decides which strategies proceed. The evidence must be readable without running code.

## Technical requirements
- `GET /api/v1/backtests` and `GET /api/v1/backtests/{hash}` read the private store server-side (Admin+). No raw parameters are exposed to the Viewer role.
- Pages:
  - list;
  - detail: equity curve versus baselines, drawdown chart, metrics table at 1× and 2× costs, per-window walk-forward table, verdict badge.
- `docs/reports/phase-03-gate-report.md`: a redacted summary per candidate (verdict and reasons, no parameters or balances).

## Implementation scope
**In:** API, pages, gate report.
**Out:** strategy editing (S3-09 covers configuration).

## Files or components
`api/src/tradeapi/backtests/`, `web/src/app/backtests/`, `docs/reports/phase-03-gate-report.md`.

## Dependencies
S3-04, S3-05, S3-10.

## Security considerations
- No fabricated or demonstration values presented as live account data (owner rule, 7 Dec 2026; see Acceptance criteria).
Role checks: parameters are visible to Admin and Owner only.

## Testing requirements
API contract and matrix tests; Playwright on a fixture report.

## Acceptance criteria
- **Owner rule (7 Dec 2026, 15:22 UTC): real data only.** Every metric, balance, price and status shown comes from an actual backend interface. No fabricated or demonstration value is ever shown as live account data. Where no data exists the screen shows an explicit empty or "no data" state; sample data, only where unavoidable, is visibly labelled as sample and never styled or worded as live. Every value carries its source label (live, testnet, simulated/dry-run, unavailable). A test proves that with the backend returning nothing, no number appears.
- Each candidate's verdict is visible in the UI and in the gate report.
- Win rate is never displayed alone.

## Definition of done
Global definition of done; the owner reviews the gate report.

## Documentation updates
Phase 3 completion report.

## Pull request expectations
Branch `feat/<issue>-backtest-ui`.

## Risks and rollback
Low. Rollback: revert.
