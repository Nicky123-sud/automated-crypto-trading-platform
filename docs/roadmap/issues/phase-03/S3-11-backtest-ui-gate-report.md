# [S3-11] Backtest pages and G1/G2 gate report

| Field | Value |
|---|---|
| ID | S3-11 |
| Phase | 3: Trading research and backtesting |
| State | REFINED (8 Dec 2026). READY when the owner names it in the Claude Code prompt |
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

## Part A: report read API, PostgreSQL metadata only (owner-approved 11 Dec 2026; batch 11d B0)

Branch `feat/57-report-api-a`. Non-critical (no migration, no grant, no new dependency). "Refs #57"; the issue stays open for Part B and the gate report.

- `GET /api/v1/backtests` (paged: `limit` 1 to 100, default 20; `offset` 0 to 10,000; optional `strategy`) and `GET /api/v1/backtests/{run_id}` read `research_runs` joined to `research_artifacts` through `api_app`, which already has SELECT on both (migration 0012).
- Served: run id, strategy, run kind, period start and end, pairs, `config_hash`, `inputs_hash`, the artifact's SHA-256, kind and size, `code_commit`, created time, the verdict, and the metrics JSONB as the runner wrote it. Each value carries a label, `simulated` or `unavailable`, never `live`.
- Never served: `object_key`, `backend`, a bucket name, a host, a filesystem path or any parameter value.
- RBAC: `platform_admin` (the platform admin and the platform owner, admin context). Research rows carry no account; viewer, trader and unauthenticated callers are refused.
- The runner evaluates G1 on every new run (criteria unchanged): the `research_runs` verdict is G1's, the metrics carry one `g1_<criterion>` flag per criterion (`"1"`/`"0"`, no values), and the report body keeps the runner's own 2x-cost verdict with the G1 verdict and reasons (criteria and counts only, A32).
- No `backtest` package and no `boto3` in the API image or the `tradeapi` workspace member (a test reads the locked closure).

**Hard limits (also in the API docs and the PR):**

1. **Report bodies** (full reports, trade lists, logs) are not served: `report_body` is always `unavailable` with its reason, never a fabricated value.
2. **Charts** (equity curves, drawdown) are not available, for the same reason: `charts` is `unavailable`.
3. **Historical G1 verdicts:** `research_runs` is append-only, so a run recorded before the runner evaluated G1 (no `g1_*` criterion flags in its metrics) is shown as `not_evaluated`, whatever its verdict column holds (before this change the column held the runner's 2x-cost verdict, not G1's). Only a new run records a G1 verdict; nothing back-fills or rewrites old rows.
4. **Metrics** are only those the runner wrote to the `metrics` JSONB (the 2x-cost `net_pnl`, `max_drawdown`, `sharpe`, `profit_factor`, `trade_count`, as Decimal strings).
5. **Serving report bodies later** needs a separate read-only worker and the owner's approval of the S3 bucket's creation and spend (A42).

**Open point (OWNER DECISION REQUIRED, #223):** G1's sideways-period rule is still a proposal. Part A wires G1 into the runner as instructed; a real run recorded before the owner decides #223 carries a G1 verdict that depends on the proposed rule. No real run is made in Part A.

**Tests:** list and detail known answers on fixture rows; an empty result is an empty list, never invented rows; the RBAC matrix (automatic for every route) and explicit owner, admin, trader, viewer, viewer-context owner and anonymous cases; a forbidden-field check on every response of the test module; labels; paging bounds; the runner records a G1 verdict and its flags (`backtest/tests/test_runner.py`, `test_runner_db.py`).

## Part B: backtest pages (batch 11d C1, stacked on Part A)

Pages in `web/src/app/backtests/` read only Part A's endpoints. Vitest covers them; the Playwright case waits for #181 (S2-11) and is listed as a known limitation, not stubbed. The Phase 3 gate report needs real G1/G2 runs and is not in Part B.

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
