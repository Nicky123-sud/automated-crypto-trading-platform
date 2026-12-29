# [TD-69] Notice when Binance changes the order rules of a pair

| Field | Value |
|---|---|
| ID | TD-69 |
| Phase | 4: Risk and execution |
| State | **READY** (marked by Claude Web on 28 Dec 2026) |
| GitHub | #449 |
| Labels | `priority:medium`, `type:feature`, `area:trading`, `area:risk` |
| Depends on | S4-28 step 2 (#426) |
| Requirements | FR-19, NEW-6 |

## Objective
Practice trading uses the exchange's order rules as they are today, or stops.

## Business justification
With an old step size or minimum the practice results are wrong, and later a real order would be refused.

## Background
VERIFIED on 28 Dec 2026: the price step, quantity step and minimums came from `config/practice_filters.toml`, copied from the exchange on 9 Dec 2026, and nothing compared them with the exchange again. The practice feed asks Binance for `exchangeInfo` each round, but read only whether a pair is trading.

**It had already happened.** On 28 Dec 2026 Binance's public answer gives BNB/USDT a price step of 0.1. The file said 0.01. BTC/USDT and ETH/USDT were unchanged.

## Detailed instructions
1. The feed reads the four rules that the platform applies (`tick_size`, `step_size`, `min_qty`, `min_notional`) from the answer it already gets, and stores them per pair in `market_rules` with the time of the question. It makes no extra request.
2. The risk service compares them with our file at each decision (`riskengine.exchange_rules`). Entries for a pair are refused with `exchange_rules_changed` if a value differs or is missing in the answer, and with `exchange_rules_unknown` if nothing was read in the last 30 seconds.
3. The monitor raises one alert, `exchange_rules_changed`, that names the pair and the first rule. The log names all of them. It ends when the values are equal again.
4. The owner accepts new rules by a small pull request that changes the file and its test. The steps are in MONITORING_AND_ALERTING.
5. The file takes the new price step of BNB/USDT.

**Decided:** a rule that became looser stops entries too, because nobody decided to use it. "When last seen equal" is not stored apart: the row holds the newest answer and its time, and the alert holds when the difference was first seen.

## Scope
**In:** Practice accounts; the four rules the platform applies.
**Out:** Taking over new rules without a person; Binance's other filters, for example the largest quantity or the price band; the snapshot of 9 Dec that the backtest uses; testnet and live rules (#326, #428). Any live mode, production credential or host, real money, risk-limit change or cloud spend.

## Files or components
`engine/practicefeed/market.py`, `risk/src/riskengine/{exchange_rules,app,pipeline,monitor}.py`, `db/migrations/versions/0044_exchange_rules.py`, `config/practice_filters.toml`, the words of the alert in the API, the dashboard and `afrikafx.py`, `risk/e2e/practice_run.py`

## Dependencies
S4-28 step 2 (#426).

## Security considerations
Public data. A changed answer may only stop trading, never loosen a rule.

## Testing requirements
- Equal, one changed value, a missing rule, a malformed answer, no answer.
- Exits stay possible in every case: in the practice run a position is closed by its stop while its pair's rules differ.

## Acceptance criteria
- [x] A changed rule stops new entries for its pair and raises one alert.
- [x] No answer changes a rule by itself.

## Definition of done
`docs/quality/DEFINITION_OF_DONE.md`, with evidence from real runs and a progress register entry.

## Documentation updates
RISK_ENGINE_ARCHITECTURE, MONITORING_AND_ALERTING.

## Deliverables
The change, its tests and the documents above.

## Pull request requirements
Its own small draft PR from the template, every section filled.

## Risks and rollback
Medium: a harmless change at Binance would stop entries until a person looks. That is the safe side.

## Owner approvals
Critical: risk engine. The owner's "merge N". Filing this issue authorises nothing (A25).
