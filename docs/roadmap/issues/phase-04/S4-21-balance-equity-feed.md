# [S4-21] Balance and equity feed: write the snapshots the risk service needs

| Field | Value |
|---|---|
| ID | S4-21 |
| Phase | 4: Risk and execution |
| State | **SPEC**, filed 24 Dec 2026 (owner's completion directive). Not READY: Claude Web refines it against the code and marks it READY |
| GitHub | #326 (filed 24 Dec 2026 on the owner's completion directive) |
| Labels | `priority:critical`, `type:feature`, `area:risk`, `area:trading` |
| Depends on | S4-03 (#61, DONE), S4-20 (#325), S2-07 (#41), S2-14 (#111) |
| Requirements | FR-22, FR-23, A5, A44, ADR-011 R1 |

## Objective
The account's equity is computed and stored on time, so the 2% daily loss stop, the 10% floor and position sizing work on real inputs.

## Business justification
These three controls are built, but nothing gives them an equity value, so the risk service can only refuse.

## Background
VERIFIED at `c2bd319`: `riskengine.snapshots.take_snapshot` has no caller outside tests. S4-03's register entry names the missing balance reader as a known limitation, and its issue is closed. Equity older than 90 seconds counts as unknown.

## Detailed instructions
1. Read balances for one account: testnet through the read-only calls of `TestnetClient`; dry-run through the interface S4-20 approves.
2. Take best-bid marks from the price relay, refusing marks older than 30 seconds.
3. Call `take_snapshot` more often than the 90-second limit, and promptly after 00:00 UTC for the start of day.
4. On any failure write nothing, count it and surface it. Never repeat an old value as new.
5. Specify the deposit and withdrawal rule with S4-13 Part B (#71): an external transfer must not read as profit or loss.

## Implementation scope
**In:** the steps above, their tests and documentation.
**Out:** Limits, placing or cancelling orders, live accounts. Any live mode, production credential or host, real money, risk-limit change or cloud spend.

## Files or components (hypotheses until refined)
New `engine/accountfeed/` (hypothesis), `risk/src/riskengine/snapshots.py`, `infra/compose/compose.yaml`

## Dependencies
S4-03 (#61, DONE), S4-20 (#325), S2-07 (#41), S2-14 (#111)

## Security considerations
Holds a testnet key without withdrawal permission, checked by the key checker first. One account per run; a cross-account test. Money is `Decimal`.

## Testing requirements
- Stale, missing and future marks; partial balance answers; midnight; restart across midnight.
- Boundary tests at 1.99%, 2.00% and 2.01% loss and at the floor, through the running service.
- Fault injection: exchange, Redis and database down.

## Acceptance criteria
- [ ] With fresh inputs the risk service no longer answers `equity_unknown` or `start_of_day_unknown`.
- [ ] With any input missing it still refuses.
- [ ] Coverage at least 95% on the feed.
- [ ] No order is placed by any test.

## Definition of done
The general definition of done (`docs/quality/DEFINITION_OF_DONE.md`), with evidence from real runs and a progress register entry.

## Documentation updates
RISK_ENGINE_ARCHITECTURE, RUNBOOK.

## Deliverables
Feed, tests, evidence from a running stack.

## Pull request expectations
One draft PR on its own branch from the template, split if it cannot be reviewed in detail. It waits for the owner's "merge N" (A47).

## Risks and rollback
A wrong value mis-sizes trades. Stop the feed: the service refuses again within 90 seconds.

## Owner approvals
Critical: a draft PR with evidence, individual review and the owner's "merge N". Reading the testnet account needs the owner's testnet key on the owner's machine. Filing this issue authorises nothing (A25).
