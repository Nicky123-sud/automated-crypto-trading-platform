# [TD-71] The backtest stops for the day after a 2% loss, like the risk engine

| Field | Value |
|---|---|
| ID | TD-71 |
| Phase | 3: Trading research and backtesting |
| State | **SPEC**, filed 28 Dec 2026 after the owner asked what is still missing. Not READY: Claude Web refines it against the code and marks it READY |
| GitHub | #451 |
| Labels | `priority:high`, `type:feature`, `area:trading` |
| Depends on | S3-16 (#424) |
| Requirements | NEW-2, FR-16, FR-22, A5 |

## Objective
A judged run counts only the trades the risk engine would have allowed after a losing day.

## Business justification
Without the pause a backtest takes entries that would be refused in practice, so its result describes another system.

## Background
S3-16 made the backtest refuse what the exposure caps refuse, and its report says that the 2% daily pause is not simulated. The permission gate cannot be simulated before its thresholds exist (#64).

## Detailed instructions
1. Follow the equity through each UTC day as the risk service does, open positions included (O12, ADR-011).
2. After a loss of 2% of the day's opening equity, refuse entries until 00:00 UTC. Exits go on.
3. Count the refused entries in the report, with a new report version. Older reports are not comparable.

## Scope
**In:** The daily loss rule in the re-fill, the walk-forward and the report.
**Out:** The permission gate; any change to the 2%; tuning a strategy. Any live mode, production credential or host, real money, risk-limit change or cloud spend.

## Files or components (hypotheses until refined)
`backtest/src/backtest/report.py`, `backtest/src/backtest/walkforward.py`

## Dependencies
S3-16 (#424).

## Security considerations
No result or tuned value enters the repository (A32).

## Testing requirements
- Exactly 2%, just under and just over, and across midnight UTC.
- The same made-up day gives the same answer in the backtest and in the risk service's own check.

## Acceptance criteria
- [ ] An entry after the pause is refused and counted; an exit is not.
- [ ] The backtest and the risk service agree on every made-up day of the test.

## Definition of done
`docs/quality/DEFINITION_OF_DONE.md`, with evidence from real runs and a progress register entry.

## Documentation updates
ADR-005 note, TESTING_STRATEGY.

## Deliverables
The change, its tests and the documents above.

## Pull request requirements
Its own small draft PR from the template, every section filled.

## Risks and rollback
Medium: it changes the numbers of the gates, so it should be in before the four declared runs are judged. Revert restores the old report version.

## Owner approvals
Critical: it decides which trades feed G1 and G2. The owner's "merge N", and the owner's word on whether the declared runs wait for it. Filing this issue authorises nothing (A25).
