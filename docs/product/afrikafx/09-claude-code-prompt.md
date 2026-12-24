# 9. Claude Code implementation instructions (batch 12, AfrikaFX accounting core)

**Status: PROPOSAL.** Prepared by Claude Web on 10 Dec 2026 from `main` at `41c58aa`. It **follows** batches 9, 10
and 11 and never jumps ahead of them. It authorises nothing by itself: each ticket starts only when Claude Web has
marked it READY in BACKLOG.md and its **Start when** condition holds. Copy the block below into the loop's batch
folder next to batches 9 to 11.

---

Read CLAUDE.md, then `git fetch` and pull `main`. Batch 12 (Claude Web, 10 Dec 2026). Read
`docs/product/afrikafx/` (especially `05-accounting-and-profit-allocation.md`) and ADR-014 first.

**Rules (unchanged):** A59 caps (two tracks, up to three tickets each, up to three unmerged non-critical PRs per
track); **you merge nothing**; every PR is a draft and waits for the owner's "merge N"; critical PRs are reviewed
and merged one by one; latest `main` merged in and CI green before reporting; testnet and paper only; no testnet
order run of any kind and no testnet call in CI; no new dependency without asking; Decimal only; never skip,
weaken or suppress a check; results and tuned parameters stay private (A32). Do not rewrite existing modules:
extend them.

## When each part starts

| Step | Start when | Critical? | If the condition never holds |
|---|---|---|---|
| 0 Docs sync | This pack's PR merged, and batch 11 step 0 merged | No (docs; touches no governance file) | Wait |
| A0 ADR-014 boundary | The owner approved PD-2 (ADR-014) in writing | Yes (exchange integration) | Skip and report |
| A1 S4-12 Part C position read model (#70) | S4-12 Part A merged and step 0 merged | Yes (financial calculation) | Wait |
| A2 S4-13 Part A ledger postings (#71) | A1 merged | Yes (ledger, migration with RLS) | Wait |
| A3 S4-13 Part B allocation policy and eligible equity (#71) | A2 merged **and** the owner decided PD-1 and PD-3 to PD-6 in writing | Yes | Skip and report "waiting for PD-1" |

## Step 0. Docs-only sync PR
Branch `docs/<issue>-afrikafx-sync`; a tracking issue if none fits.
1. Write the refinements to the full ticket standard (EXECUTION_PROTOCOL section 6): `phase-04/S4-12-reconciler.md`
   **Part C** (position read model from `fills`: quantity, average cost including buy fees, realised and unrealised
   P&L, fee conversion USDT/base/BNB as doc 05 section 5.3); `phase-04/S4-13-capital-ledger-split.md` split into
   **Part A** (postings, doc 05 sections 5.3, 5.10, 5.11) and **Part B** (policy, distributable profit, allocation,
   eligible equity, confirmation: doc 05 sections 5.5 to 5.9, 5.12, tests T-01 to T-14). Sync the issue bodies of
   #70 and #71 with `.github/scripts/publish_phase_issues.sh` (no duplicates).
2. Amend `phase-04/S4-11-exchange-stops.md`: L3 leaves stops untouched (finding C-9).
3. Refresh stale status: progress-register status table (migrations, A59), FINANCIAL_SAFETY_SPEC section 1 (O12,
   O10, O4 decided; S4-03, S4-05 built), requirements-mapping FR-21/FR-22 marked superseded by A3/A5 (findings
   C-2, C-5, C-8). Do not edit the decision register, CLAUDE.md or other governance files in this PR.
4. Progress-register entry.

## A0. ADR-014 boundary (only after PD-2)
If PR #219 is still open, add this to it; otherwise a new branch `fix/68-single-order-authority`.
- Inspect: `engine/execution/client.py`, `lifecycle.py`, every caller; ADR-001, ADR-009, ADR-014.
- Change: services may import only read, lookup, reconcile and `cancel` (entry orders) from `engine/execution`;
  `place` and `amend` stay reachable only from the probe script and `testnet_orders` tests.
- Tests: an import-boundary test that fails if any module under `risk/`, `api/`, `engine/strategy`, `engine/marketfeed`,
  `engine/recorder` or a service entry point reaches `place` or `amend`; a test that `cancel` refuses an order whose
  type is a protective stop.
- Acceptance: both tests green in CI; no behaviour change to Freqtrade; R1 to R4 still hold.

## A1. S4-12 Part C: position read model (#70)
Branch `feat/70-positions-c`.
- Inspect: `fills`, `orders` (migration 0017), `risk/src/riskengine/equity.py`, `libs/tradecore/src/tradecore/money.py`.
- Change: a pure Decimal module (`risk/src/riskengine/positions.py` or `tradecore`, follow the code's pattern) and,
  if a table is needed, a migration with the next free number (check `main` and every open PR), one head, working
  downgrade, forced RLS, `SECURITY DEFINER` writes, cross-account test.
- Tests: known answers for buys at two prices, a partial sell, a full close; fees in USDT, base and BNB; rounding
  down; a fill counted once; financial coverage >= 95%.
- Acceptance: positions reconcile to exchange balances in the reconciler fixtures; unrealised P&L uses the S4-03 mark
  and is unknown when the mark is stale.

## A2. S4-13 Part A: ledger postings (#71)
Branch `feat/71-ledger-a`.
- Inspect: `capital_ledger` (0001, `account_id` and RLS in 0002), its grants, doc 05 sections 5.3, 5.10, 5.11.
- Change: post `realised_pnl` and `fee` (`details.included_in_pnl`) per fill, `reconciliation_adjustment` and
  `reversal`; idempotent by exchange trade id; no change to the `capital_ledger` CHECK list.
- Tests: known answers; repeat fill posts once; `trading_app` cannot UPDATE or DELETE; another account refused;
  weekly ledger-to-equity reconciliation raises L2 on an unexplained difference.
- Acceptance: every posting traceable to its fill, order and approval (`v_order_trace` from Part A).

## A3. S4-13 Part B: allocation policy and eligible trading equity (#71) — only after PD-1
Branch `feat/71-allocation-b`. Exactly doc 05 sections 5.5 to 5.9 and 5.12; tables `allocation_policies`,
`allocation_runs`, `allocation_lines`; owner-only endpoints with WebAuthn step-up under `api/src/tradeapi/capital/`;
`E_elig = E - O` passed to sizing (S4-04's input). **No percentages in code or config defaults**; with no approved
policy every run is `skipped` with `policy_not_approved`. **No transfer, withdrawal or exchange write of any kind.**
Tests T-01 to T-14.

## Every PR
Draft, using `.github/pull_request_template.md`, every section filled; "Refs" (not "Closes") while any acceptance
criterion needs the owner; quote results from the actual output: `ruff check .`, `ruff format --check .`, `mypy`,
`python -m tradecore.nofloat` on the touched packages, the package tests with coverage, full `db/tests` on a fresh
TimescaleDB container when a migration changes, the governance check, and the CI run on the head commit. State the
security impact (no new permission, no new dependency, no secret) and the risk-control impact (limits unchanged).
Progress-register entry in the CLAUDE.md format.

## Report
After each PR and at the end: issue, PR, critical or not, tests and scans with numbers, findings, known
limitations, what waits for the owner (PD-1 to PD-7, merges).
