# [S4-13] Capital ledger and profit-split instruction

| Field | Value |
|---|---|
| ID | S4-13 |
| Phase | 4: Risk and execution |
| State | NOT AUTHORISED, SPEC: its phase needs the owner's written approval, and Claude Web refines it to the full ticket standard before it can be READY (docs/EXECUTION_PROTOCOL.md, sections 2 and 6) |
| Part A | DONE (PR #317, `c2bd319`, 24 Dec 2026; average cost approved, A71): postings, the balance check inside a reconciliation pass, the instruction (none while O1 is undecided), the confirm endpoint and the sweep list. In `engine/ledger/`, not `risk/src/riskengine/ledger/`: `risk_app` has no ledger access and the job runs inside the engine's reconciler |
| Part B (open) | **Before O1 gets a value** (Claude Web's review of #317): G-2, no instruction while the account or the platform is halted (05-accounting section 5.5); G-3, a confirmed sweep lowers equity, so the daily-loss and floor checks must know about sweeps, and C0 is protected first (sections 5.1 and 5.7, test T-12); G-4, a posting path for deposits, without which the weekly check fails every week after one. Also: the weekly schedule (with S4-12 Part B); deposits and confirmed sweeps known to the reconciler's own baseline; an approved price source for BNB fees; the owner's O1 ratio (kept unset, A70; no automatic sweeps without separate approval) |
| Part C | **READY** (Claude Web, 27 Dec 2026), IN REVIEW: the Capital page, read only. Starting capital, floor, equity, what is free and what is tied up (from the risk read), and the ledger's postings with paging; `account_viewer`; migration 0039 (two read-only functions, no right on a table). Practice trades write no postings yet (#327), so the page says that and shows no empty list. The split is one line: the ratio is undecided, no instruction is made. **Out:** the form to confirm a sweep, any instruction, any change of capital, the ratio, G-2 to G-4, and totals across accounts |
| GitHub | #71 (published 3 Dec 2026 on the owner's instruction, A25; label `status:not-authorised`) |
| Labels | `priority:high`, `type:feature`, `area:risk`, `needs:owner-decision` |
| Depends on | S4-12; O1 (split ratio, no default) |
| Requirements | FR-26, FR-27, ADR-002, P4 |

## Objective
Post realised P&L, fees and reconciliation adjustments to the append-only `capital_ledger`. Compute a weekly sweep *instruction* from realised, free USDT only. The owner executes and confirms the sweep by hand.

## Business justification
ADR-002 makes the vault physical and the sweep manual. The ledger must make the instruction safe: never ask to move money that is tied up in positions.

## Technical requirements
- Postings: `realised_pnl`, `fee`, `reconciliation_adjustment`, `reversal` (corrections are new rows, never edits).
- Split instruction: `amount = min(realised_profit_since_last_sweep × ratio, free_usdt_in_sub_account)`, Decimal, rounded down to 0.01.
  - `ratio` comes from `config/capital.toml` `profit_split_ratio`.
  - **No default.** If it is unset, the job writes a `risk_events` warning "O1 undecided" and produces no instruction.
- `sweep_instruction` row, then the owner records `sweep_confirmed` through the API with Owner step-up, entering the amount actually moved. The difference is visible.
- The ledger balance is reconciled to the sub-account balance weekly; a difference triggers L2 via S4-12.

## Implementation scope
**In:** postings, instruction job, confirm endpoint, capital view data.
**Out:** any automated transfer: no key with transfer permission exists (ADR-002, A8).

## Files or components
`risk/src/riskengine/ledger/*.py`, `api/src/tradeapi/capital/routes.py`, `config/capital.example.toml`, tests.

## Dependencies
S4-12; O1.

## Security considerations
No transfer permission anywhere. The instruction is advice; only the owner moves money.

## Testing requirements
- Arithmetic known answers.
- Free USDT lower than the profit share means the instruction is capped.
- Unset ratio means no instruction plus a warning.
- Reversal postings.
- `trading_app` cannot UPDATE or DELETE (already tested by S1-05; re-asserted here).

## Acceptance criteria
- The new per-account tables join the RBAC probes and the cross-account database test in this PR (TD-08, #141).
- The instruction is computed only from realised, free USDT (test).
- The unset-ratio path is tested.
- Confirmation is Owner-only.

## Definition of done
Global definition of done.

## Documentation updates
ADR-002 notes, `DATABASE_ARCHITECTURE.md`.

## Pull request expectations
Branch `feat/<issue>-ledger-split`; the PR states the O1 status.

## Risks and rollback
None to capital, because the output is advice. Rollback: revert.
