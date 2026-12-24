# [S7-10] Extended local validation and the AfrikaFX completion report

| Field | Value |
|---|---|
| ID | S7-10 |
| Phase | 7: System validation |
| State | **SPEC**, filed 24 Dec 2026 (owner's completion directive). Not READY: Claude Web refines it against the code and marks it READY |
| GitHub | #336 (filed 24 Dec 2026 on the owner's completion directive) |
| Labels | `priority:high`, `type:testing`, `area:trading` |
| Depends on | S7-09 (#335), S6-14 (#332) to S6-16 (#334), S4-15 (#73), S4-24 (#329), S3-13 (#296), S5-10 (#300) |
| Requirements | Owner directive, 24 Dec 2026 (section 5); G3 inputs |

## Objective
An evidence-based report that states, for each completion requirement in the directive, pass, fail or not shown.

## Business justification
The owner wants proof of a working system before calling it complete.

## Background
S6-09 (#91) and S7-02 (#94) cover paper trading and soak tests after cloud deployment, and S7-08 (#100) covers gate G3. None covers completion on the owner's machine.

## Detailed instructions
1. Fix the run length and pass limits with the owner before the run starts, not after.
2. Run the full system on dry-run, and separately on testnet once authorised, with no unexplained difference left open.
3. Include planned interruptions, one restore and one kill-switch drill.
4. Compare results with the backtest over the same period, with costs, and report losses as plainly as gains.
5. List what is not proven, and state that this is not permission for live trading.

## Implementation scope
**In:** the steps above, their tests and documentation.
**Out:** Gate sign-off, live trading, profit claims without evidence. Any live mode, production credential or host, real money, risk-limit change or cloud spend.

## Files or components (hypotheses until refined)
`docs/reports/` (redacted), private results outside the repository

## Dependencies
S7-09 (#335), S6-14 (#332) to S6-16 (#334), S4-15 (#73), S4-24 (#329), S3-13 (#296), S5-10 (#300)

## Security considerations
No balance, account identifier or tuned parameter in the public repository (A32).

## Testing requirements
- Every figure in the report can be reproduced from stored records.

## Acceptance criteria
- [ ] Each directive requirement has a verdict with a link to its evidence.
- [ ] Failures and limits are listed.
- [ ] The owner signs or rejects the report.

## Definition of done
The general definition of done (`docs/quality/DEFINITION_OF_DONE.md`), with evidence from real runs and a progress register entry.

## Documentation updates
Reports index, progress register.

## Deliverables
The report and its evidence.

## Pull request expectations
One draft PR on its own branch from the template, split if it cannot be reviewed in detail. It waits for the owner's "merge N" (A47).

## Risks and rollback
Declaring completion too early. The report can fail.

## Owner approvals
Owner sets run length and limits, authorises testnet runs and signs. Filing this issue authorises nothing (A25).
