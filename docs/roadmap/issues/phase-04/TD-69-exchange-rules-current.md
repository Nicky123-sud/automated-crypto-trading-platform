# [TD-69] Notice when Binance changes the order rules of a pair

| Field | Value |
|---|---|
| ID | TD-69 |
| Phase | 4: Risk and execution |
| State | **SPEC**, filed 28 Dec 2026 after the owner asked what is still missing. Not READY: Claude Web refines it against the code and marks it READY |
| GitHub | #449 |
| Labels | `priority:medium`, `type:feature`, `area:trading`, `area:risk` |
| Depends on | S4-28 step 2 (#426) |
| Requirements | FR-19, NEW-6 |

## Objective
Practice trading uses the exchange's order rules as they are today, or stops.

## Business justification
With an old step size or minimum the practice results are wrong, and later a real order would be refused.

## Background
VERIFIED on 28 Dec 2026: the price step, quantity step and minimums come from `config/practice_filters.toml`, copied from the exchange on 9 Dec 2026. Nothing compares them with the exchange again. The practice feed already asks Binance for `exchangeInfo` each round, but reads only whether a pair is trading.

## Detailed instructions
1. Read the rules of the approved pairs from the answer the feed already gets, and store when they were last seen equal.
2. If a rule differs, raise an alert that names the pair and the rule, and refuse new entries for that pair until the file is updated.
3. Document how the owner accepts new rules: a small pull request that changes the file and its test.

## Scope
**In:** Practice accounts.
**Out:** Taking over new rules without a person; testnet and live rules (#326, #428). Any live mode, production credential or host, real money, risk-limit change or cloud spend.

## Files or components (hypotheses until refined)
`engine/practicefeed/market.py`, `risk/src/riskengine/practice.py`, a migration for the stored state

## Dependencies
S4-28 step 2 (#426).

## Security considerations
Public data. A changed answer may only stop trading, never loosen a rule.

## Testing requirements
- Equal, one changed value, a missing rule, a malformed answer, no answer.
- Exits stay possible in every case.

## Acceptance criteria
- [ ] A changed rule stops new entries for its pair and raises one alert.
- [ ] No answer changes a rule by itself.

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
