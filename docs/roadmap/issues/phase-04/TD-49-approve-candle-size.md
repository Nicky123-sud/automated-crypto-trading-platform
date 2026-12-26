# [TD-49] Name the candle size in a strategy approval

| Field | Value |
|---|---|
| ID | TD-49 |
| Phase | 4: Risk and execution |
| State | **SPEC**, filed 25 Dec 2026 from S4-23 (#328, PR #358). Not READY |
| GitHub | #361 |
| Labels | `priority:medium`, `type:feature`, `area:backend`, `area:trading` |
| Depends on | S4-23 (#328), TD-46 (#353), S3-14 (#323) |
| Requirements | FR-11, A15 |

## Objective
The bot trades on the candle size the backtest used and the owner approved.

## Business justification
The research covers five candle sizes. A strategy that passes on 1 hour must not run on 5 minutes.

## Background
VERIFIED on PR #358: both candidate strategies fix `timeframe = "5m"` in code, and an approval does not name one. The hash of an approval does not cover it.

## Detailed instructions
1. Add the candle size to a configuration and to its content hash, one of the five stored (5m, 15m, 1h, 4h, 1d; S3-14, #323).
2. A change of candle size counts as a risk increase, so it waits 24 hours.
3. The launcher sets it, and its check compares it with what Freqtrade loaded.
4. Decide how approvals made before this are read. INFERRED: as 5m.

## Scope
**In:** migration, API, risk service answer, launcher, tests. **Out:** choosing a candle size for any strategy.

## Security considerations
The hash must cover the new field, or a changed row would pass.

## Testing requirements
- Each size reaches Freqtrade; an unknown one is refused.
- A tampered size makes the row invalid.
- An older approval is read as decided.

## Acceptance criteria
- [ ] The running bot uses the approved candle size.
- [ ] A change waits 24 hours.

## Definition of done
The general definition of done (`docs/quality/DEFINITION_OF_DONE.md`).

## Documentation updates
ADR-018, DATABASE_ARCHITECTURE, progress register.

## Deliverables
The change, its tests and the documents above.

## Pull request expectations
Critical: a draft PR that waits for the owner's "merge N".

## Risks and rollback
A changed hash format would make old approvals invalid; then the bot stays in cash until a new approval.
