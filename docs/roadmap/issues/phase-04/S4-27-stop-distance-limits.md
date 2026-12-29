# [S4-27] Smallest and largest allowed stop distance: approved values and where they are read

| Field | Value |
|---|---|
| ID | S4-27 |
| Phase | 4: Risk and execution |
| State | **SPEC**, filed 27 Dec 2026. Not READY: Claude Web refines it against the code and marks it READY |
| GitHub | #425 (filed 27 Dec 2026 on the owner's instruction to prepare for live trading) |
| Labels | `priority:critical`, `type:feature`, `area:risk`, `needs:owner-decision` |
| Depends on | S4-04 (#62, DONE), S3-16 (#424), the G1 and G2 runs |
| Requirements | ADR-003, ADR-016, FR-20 |

## Objective
The risk service knows the nearest and farthest stop it may approve, from values the owner approved.

## Business justification
Without them it refuses every ordinary entry, in practice mode too. No ticket held this decision.

## Background
VERIFIED at `2af61a9`: `riskengine.checks.steps.stop` answers `stop_bounds_not_configured` while `PreTrade.stop_bounds` is unset, and nothing sets it outside tests.

## Detailed instructions
1. After the backtests, propose both values with their evidence (see "What a measurement must show"). The 1.5% and 8% named here before were a starting point without a measurement; they are withdrawn (29 Dec 2026).
2. Record the owner's values in the decision register.
3. Read them from versioned configuration. A missing, malformed or unapproved value keeps refusing.
4. Apply the same values in the backtest, so both refuse the same trades.

## What the approved limits already force (29 Dec 2026)
This is arithmetic only. It proposes no value.

The size of a trade is chosen so that the loss at the stop, with the fee for buying and selling, is 0.5% of the account (`tradecore.sizing`). With a stop at distance `d` below the entry and a fee `f` for each side, the share of the account that goes into the trade is:

`share = 0.5% / (d + f x (2 - d))`

The share may not pass 30%. So `d` has to be at least:

| Fee for each side | Nearest stop that fits under 30% |
|---|---|
| None | 1.667% |
| 0.1%, which the practice books charge | 1.468% |

| Stop distance, fee 0.1% | Share of the account | Result |
|---|---|---|
| 0.5% | 71.5% | Refused by the 30% cap |
| 1.0% | 41.7% | Refused |
| 1.468% | 30.0% | The edge |
| 2.0% | 22.8% | Fits |
| 5.0% | 9.6% | Fits |
| 10.0% | 4.9% | Fits, at the bot's own backstop |

What follows from it:
- **The cap already sets a nearest stop.** At this fee, an approved smallest distance below 1.468% would refuse nothing more. It matters only above that, or as a second lock if the cap or the fee changes.
- **Nothing in 0.5% and 30% sets a farthest stop.** A wider stop gives a smaller trade with the same planned loss. The only bound today is the bot's 10% backstop (`engine/strategy/base.py`), and an approved stop must lie inside it.
- **The planned loss is not a guarantee.** If the price jumps past the stop, the loss grows with the share of the account in the trade. A near stop means a large share, so the same jump costs more.

## What a measurement must show before the owner can choose
From the runs of #424, for each pair and candle size, and with the private numbers kept out of this repository (A32):
1. **Which distances the strategies ask for**, and how many entries the 30% cap refuses already.
2. **How far below the stop the sale really happens**, from the slippage calibration, compared with the distance. This says how near is too near.
3. **What share of the planned loss goes to fees and spread** at each distance. It grows as the stop gets nearer.
4. **How trades with near and far stops did**, each group with its number of trades. A group with few trades shows nothing.
5. **Whether trades with a very wide stop ever reach it**, or end for another reason. A stop that is never reached protects only on paper.

One caution: limits chosen from the same trades that later judge a strategy flatter it. So the limits are set first, and the judged result is one run again with them, or on data the choice did not use.

## Implementation scope
**In:** the steps above, their tests and documentation.
**Out:** The permission gate's thresholds (#64). Any live mode, production credential or host, real money, risk-limit change or cloud spend.

## Files or components (hypotheses until refined)
`config/`, `libs/tradecore/src/tradecore/config.py`, `risk/src/riskengine/`, `engine/strategy/risk_client.py`

## Dependencies
S4-04 (#62, DONE), S3-16 (#424), the G1 and G2 runs

## Security considerations
Fail closed on anything unreadable. Loosening a value later is a risk-increasing change.

## Testing requirements
- Each boundary, one tick inside and outside.
- Missing, malformed and unapproved values refuse.

## Acceptance criteria
- [ ] The owner's values are in the decision register.
- [ ] The service and the backtest give the same answer for the same stop.

## Definition of done
The general definition of done (`docs/quality/DEFINITION_OF_DONE.md`), with evidence from real runs and a progress register entry.

## Documentation updates
Decision register, FINANCIAL_SAFETY_SPEC, RISK_ENGINE_ARCHITECTURE.

## Deliverables
Proposal, configuration, tests.

## Pull request expectations
One draft PR from the template, every section filled. It waits for the owner's "merge N" (A47).

## Risks and rollback
A wide limit admits thinly protected trades; a narrow one stops trading. Remove the values: everything is refused.

## Owner approvals
The owner sets both values. Critical: the owner's "merge N". Filing this issue authorises nothing (A25).
