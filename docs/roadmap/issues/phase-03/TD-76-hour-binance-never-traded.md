# [TD-76] The hour of 24 March 2023 that Binance never traded

| Field | Value |
|---|---|
| ID | TD-76 |
| Phase | 3: Trading research and backtesting |
| State | **IN REVIEW** (29 Dec 2026). Written that day from a finding of the owner's laptop runs (PR #459). The code is on `main` (PR #481, `1a57675`). The issue stays open until both 1h runs have started on the owner's computer |
| GitHub | #463 (filed 29 Dec 2026) |
| Labels | `priority:high`, `type:feature`, `area:trading` |
| Depends on | S3-04 (#50), S3-05 (#51), S3-14 (#323) |
| Requirements | ADR-005, FR-16, FR-17 |

## Objective
A backtest on 1h candles can cover the years that G1 asks for, without a guessed price.

## Business justification
Two of the four declared runs of #424 use 1h candles. As the code stands, both are refused before they start.

## Background
Every missing candle refuses a run (S3-04, decision 4). On 24 March 2023 Binance halted trading, and its own data has no candle for that time. VERIFIED on 29 Dec 2026 at Binance's public host for BTC/USDT, and on the owner's laptop for all three pairs:

| Candle | Missing | Effect |
|---|---|---|
| 4h | none | runs are possible |
| 1h | one, 13:00 UTC | every run over that hour is refused |
| 15m, 5m | 12:45 to 13:45 UTC on 15m | refused as well |
| 1m | 80, from 12:40 to 13:59 UTC | an order in that time is `no_data`, and one such order fails G1 and G2 |

No choice of dates avoids it: G1 needs all of 2022 and at least three years.

## Choices for the owner
**Answered:** choice 1 (owner, 29 Dec 2026, 06:27:38 UTC, on a decision card: "4h first, up to today; 1h later"; A80).

1. **Judge the two 4h runs now, and allow this one named hour for the 1h runs later (recommended).** A short list in the repository names the exact candles that Binance itself does not have. A run passes over those and refuses any other gap, as today. The four declarations stay as they are.
2. **Drop the two 1h runs.** The declaration is then changed before any run, with the reason.
3. **Wait with all four until the 1h question is solved.**

Not proposed: filling the hour with a made-up candle in our own data, or judging 1h on two separate periods, because neither part alone meets G1.

## Detailed instructions (for choice 1)
1. A committed list: pair, candle size, first and last missing candle, and the source. The loader accepts a gap only if it equals an entry exactly.
2. No entry is taken in or straight after a missing candle, and no order is filled in it. A stop that was passed meanwhile fills at the first price afterwards, or at the stop if that is worse.
3. Freqtrade puts a flat candle without volume in such a place by itself. State its effect on the indicators in the report, and test that no signal comes from it.
4. Equity, Sharpe ratio, the daily pause and the regimes treat the hour as passed time without a trade.
5. Both reports name the hour that was passed over.

## Scope
**In:** `backtest/src/backtest/{candles,fills,report,run,walkforward,walkforward_run}.py`, the list, tests. **Out:** any other gap, any grid, period or gate criterion. Any live mode, production credential or host, real money, testnet order, risk-limit change or cloud spend.

## Files or components (hypotheses until refined)
As in the scope.

## Dependencies
None that is open.

## Security considerations
Public market data only. Results stay outside the repository (A32).

## Testing requirements
- The named hour passes; the same hour on a pair or candle size that is not listed, one candle more, and any other gap are refused.
- A position held through the hour with its stop passed is charged the worse price.
- No entry comes from the flat candle, in the pinned Freqtrade.
- A run without a gap gives the same report as before, byte for byte except the new line.

## Acceptance criteria
- [ ] Both 1h runs start on the owner's laptop.
- [ ] Every other missing candle still refuses the run.

## Definition of done
`docs/quality/DEFINITION_OF_DONE.md`, with evidence from real runs and a progress register entry.

## Documentation updates
ADR-005, TESTING_STRATEGY, the tickets S3-04 and S3-16.

## Deliverables
The list, the change, its tests and the documents above.

## Pull request requirements
Critical (it decides which trades feed G1 and G2): a draft PR that waits for the owner's "merge N".

## Risks and rollback
A list that grows would hide bad data. So an entry needs a source at the exchange and the owner's "merge N". Rollback: revert the PR; 1h runs are refused again.

## Owner approvals
The choice above, because it changes decision 4 of S3-04, and later "merge N". Writing this ticket authorises nothing (A25).
