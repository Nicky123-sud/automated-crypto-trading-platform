# [TD-71] The backtest stops for the day after a 2% loss, like the risk engine

| Field | Value |
|---|---|
| ID | TD-71 |
| Phase | 3: Trading research and backtesting |
| State | **READY** (marked by Claude Web on 28 Dec 2026), refined against the code and built the same day; waits for review and the owner's "merge N" |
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
1. One rule for both. `tradecore.dayloss` holds the UTC day, the loss and "2% is reached at exactly 2%". The risk service and the backtest both use it; neither keeps a copy.
2. `backtest.daily_pause` follows the simulated account through each UTC day. The day starts with the equity at 00:00 UTC, open positions included (O12, ADR-011); the first day of a period starts with its starting balance.
3. When an entry is asked for and 2% or more of that is lost, refuse it and every later one until 00:00 UTC. Exits go on. A refused entry has no result.
4. Count the refused entries: `daily_pause` in the runner's report (`s3-04/v4`), `entries_paused` in the walk-forward report (`s3-05/v4`). Older reports are not comparable.
5. Each cost level has its own account, so the pause can differ between normal and doubled costs.

**Where a candle does not say enough, the cautious side:**

| Question | Answer |
|---|---|
| What is an open position worth at the open of a candle? | The lower of the close before and the open |
| It closes inside this candle: before or after the entry? | It still counts as open |
| A price is missing | The equity is unknown, and unknown pauses the day, as in the risk service |
| The candle falls after its open | Not used: the entry was asked for before that. Using it would remove losing entries with knowledge of the future and flatter the strategy |

**What the report says it does not show:** a trade that a refused entry would have left room for, because Freqtrade chose its entries without the pause; and the loss inside a candle, because it is measured at the open.

## Scope
**In:** The daily loss rule in the re-fill, the walk-forward and the report.
**Out:** The permission gate; the halt at the 10% floor; any change to the 2%; tuning a strategy; any judged run or result. Any live mode, production credential or host, real money, risk-limit change or cloud spend.

## Files or components
`libs/tradecore/src/tradecore/dayloss.py`, `backtest/src/backtest/{daily_pause,fills,report,run,walkforward}.py`, `risk/src/riskengine/{daily_loss,pipeline,snapshots}.py` (they call the shared rule; no decision changes)

## Dependencies
S3-16 (#424): Parts A and B are merged. Its four declared runs wait for this ticket.

## Security considerations
No result or tuned value enters the repository (A32).

## Testing requirements
- Exactly 2%, just under and just over, and across midnight UTC.
- The same made-up day gives the same answer in the backtest and in the risk service's own check: 150 made-up accounts, judged by `riskengine.pipeline` itself.
- Nothing after the moment of the entry is used.

## Acceptance criteria
- [x] An entry after the pause is refused and counted; an exit is not.
- [x] The backtest and the risk service agree on every made-up day of the test.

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
Critical: it decides which trades feed G1 and G2. The owner's "merge N". Filing this issue authorises nothing (A25).
