# [S4-26] Record every trading signal and show it

| Field | Value |
|---|---|
| ID | S4-26 |
| Phase | 4: Risk and execution |
| State | **DONE** (Part A PR #413, `4f8a524`; Part B PR #404, `ac593c0`), for practice (simulated) accounts only. Part A: the record and its read. Part B: the page. #64, #67 and #327 stay open for their testnet parts and do not block this scope |
| GitHub | #331 (filed 24 Dec 2026 on the owner's completion directive) |
| Labels | `priority:medium`, `type:feature`, `area:backend`, `area:frontend` |
| Depends on | S4-09 (#67), S4-06 (#64), S4-22 (#327), S2-15j (#283) |
| Requirements | NFR-06; owner directive, 24 Dec 2026 (section 2G) |

## Objective
Each strategy signal is stored with its outcome and shown on a Trading signals page.

## Business justification
The owner must see what the bot wanted to do and why it did or did not trade.

## Background
VERIFIED at `c2bd319`: there is no signals table. A signal leaves a trace only when it reaches the risk service, as an approval or a refusal.

## Detailed instructions
1. Store account, strategy, configuration version, pair, candle time, entry, stop and source label, once per signal.
2. Link each to its approval or refusal and to its order, if any.
3. Serve a paged, account-scoped read and show it with the reason in plain words.
4. If storing fails, trading decisions are unchanged and the failure is counted.

## Implementation scope
**In:** the steps above, their tests and documentation.
**Out:** Strategy parameters or indicator values in the API, advice wording. Any live mode, production credential or host, real money, risk-limit change or cloud spend.

## Files or components (hypotheses until refined)
Migration (next free number), `engine/strategy/`, new API route and `web/src/app/signals/`

## Dependencies
S4-09 (#67), S4-06 (#64), S4-22 (#327), S2-15j (#283)

## Security considerations
Forced row-level security and the cross-account test. No parameter is exposed (A32).

## Testing requirements
- Duplicate candle processing stores one row.
- A signal before and after a halt.
- Empty and unavailable states show no invented value.

## Acceptance criteria
- [ ] Every signal in a scripted dry-run appears once, with its outcome.
- [ ] Another account's signals are never returned.

## Definition of done
The general definition of done (`docs/quality/DEFINITION_OF_DONE.md`), with evidence from real runs and a progress register entry.

## Documentation updates
SYSTEM_ARCHITECTURE endpoint table.

## Deliverables
Migration, route, page, tests.

## Pull request expectations
One draft PR on its own branch from the template, split if it cannot be reviewed in detail. It waits for the owner's "merge N" (A47).

## Risks and rollback
Extra writes on the entry path. Disable the writer.

## Owner approvals
Critical: a draft PR with evidence, individual review and the owner's "merge N". It adds an access policy and touches strategy code. Filing this issue authorises nothing (A25).
