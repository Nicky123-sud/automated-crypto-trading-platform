# [TD-75] An approval the bot never used stops blocking its pair

| Field | Value |
|---|---|
| ID | TD-75 |
| Phase | 4: Risk and execution |
| State | **READY** (marked by Claude Web on 29 Dec 2026). Written that day from a finding of the owner's laptop runs (PR #459). Built and reviewed; it waits for the owner's "merge N" |
| GitHub | #462 (filed 29 Dec 2026) |
| Labels | `priority:medium`, `type:bug`, `area:risk`, `area:trading` |
| Depends on | ADR-017, S4-09 (#67), S4-21 (#322) |
| Requirements | ADR-017, NFR-05, NFR-06 |

## Objective
A pair is not blocked for 15 minutes by an entry that will never be bought. Exposure is never counted lower than what the bot could still buy.

## Business justification
The bot misses good entries after one slow second. The failure is in the safe direction, so this improves availability, not safety.

## Background
An approval counts as exposure for 15 minutes, or until its order is filled or closed (ADR-017). The bot takes an answer after 1 second as a refusal.

VERIFIED on 29 Dec 2026 with the real risk service, a real PostgreSQL and the bot's own client, the first answer held back for 1.3 s:

| Step | Bot | Risk service |
|---|---|---|
| First request | refused, `risk_unreachable` | recorded **approve**, 2,502 USDT of 10,000 |
| Next request, same pair | refused | `exposure_cap_pair` |
| Next request, 14 minutes later | refused | `exposure_cap_pair` |
| Next request, 16 minutes later | approved | approve |

The laptop's blocked case fits this, but its log no longer holds the first approval, so the cause there is INFERRED.

VERIFIED in the code: the same happens when Freqtrade drops an entry after the approval (`not_ordered`), when the price has risen above the approved one, and when the approval is older than 10 seconds. Nothing tells the risk service that such an approval will not be used.

Also VERIFIED: the same request sent again gets its **first** answer, even if the account has been halted since. The bot's own halt check just before the order is what stops that entry, so it must stay the last step.

## Choices for the owner
**Answered:** choice 1 (owner, 29 Dec 2026, 06:27:49 UTC, on a decision card: "Yes, the bot reports it"; A79).

1. **The bot reports an approval it will not use (recommended).** It first forgets the approval, then sends a signed report that names the request. From then on the service refuses that request for ever and no longer counts it. This covers all four causes. Cost: a new report and a migration.
2. **The bot asks once more with the same request.** Within 10 seconds of its first try it sends the identical request and takes the recorded answer. The reservation keeps its meaning and no migration is needed. It covers a late answer only, and the bot looks again after about 5 seconds, so on a slow computer the 10 seconds may already be over.
3. **Leave it.** A slow moment stops one pair for up to 15 minutes.

Not proposed: a longer wait than 1 second, because the bot also handles exits in that loop; a shorter reservation than 15 minutes, because a late fill would then no longer be covered.

## Detailed instructions (for choice 1)
1. The report names the account and the request id, signed like every other request. It is sent again until it is answered, as fills are.
2. The service takes the account's lock. If the request is not recorded yet, it records a refusal under that id, so an approval still on its way can no longer appear. If an approval is recorded and no order or fill names it, the service records that it is withdrawn. If an order or fill names it, the report is refused and the reservation stays.
3. Reading exposure leaves out withdrawn approvals. The same request sent again is refused.
4. A fill or an order that names a withdrawn approval is booked and halts the account, as a fill after the 15 minutes does today.
5. A report that never arrives changes nothing: the 15 minutes stay the upper bound.

## Scope
**In:** practice accounts; `engine/strategy/{base,risk_http}.py`, `risk/src/riskengine/{app,contracts,practice,store}.py`, one migration, tests. **Out:** the 1 second, the 10 seconds and the 15 minutes; testnet accounts. Any live mode, production credential or host, real money, testnet order, risk-limit change or cloud spend.

## Files or components (hypotheses until refined)
As in the scope, and `practice_fill_record` in the database.

## Dependencies
ADR-017 stands. Its point 5 gets the withdrawn approval, if the owner chooses 1.

## Security considerations
A caller can withdraw only its own account's approvals. The table is append-only and row-level security covers it, with a cross-account test. A bot that withdraws and buys anyway is halted by its own fill.

## Testing requirements
- The answer held back beyond 1 second, with the real client and database: the next request for the pair is approved, and the table above is the test that fails without the change.
- The report arrives before the approval is recorded: the approval never appears.
- An approval with an order, a part fill or a fill is not withdrawn.
- A report and a fill at the same moment: exposure is never lower than what was bought.
- A fill on a withdrawn approval is booked and halts the account.
- A repeated report changes nothing, and another account's request id is refused.

## Acceptance criteria
- [ ] After a late answer the pair is free again at the bot's next try.
- [ ] No order of events lets the exposure count less than what the bot can still buy.
- [ ] The practice run passes with a delayed answer planted in it.

## Definition of done
`docs/quality/DEFINITION_OF_DONE.md`, with evidence from real runs and a progress register entry.

## Documentation updates
ADR-017, RISK_ENGINE_ARCHITECTURE, DATABASE_ARCHITECTURE.

## Deliverables
The change, its migration, its tests and the documents above.

## Pull request requirements
Critical (risk engine, migration): a draft PR from the template that waits for the owner's "merge N".

## Risks and rollback
The one risk is counting too little exposure. The order of steps in the bot (forget first, then report) and the account's lock prevent it, and the tests above try to break it. Rollback: revert the PR; the 15 minutes apply again.

## Owner approvals
The choice above, because it changes what a reservation means, and later "merge N". Writing this ticket authorises nothing (A25).
