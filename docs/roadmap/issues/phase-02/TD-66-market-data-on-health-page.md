# [TD-66] The System Health page shows whether market data is current

| Field | Value |
|---|---|
| ID | TD-66 |
| Phase | 2: Backend and owner dashboard |
| State | **SPEC**, filed 28 Dec 2026 after the owner asked what is still missing. Not READY: Claude Web refines it against the code and marks it READY |
| GitHub | #446 |
| Labels | `priority:medium`, `type:feature`, `area:backend`, `area:frontend` |
| Depends on | S3-15 (#324) |
| Requirements | FR-25, NFR-01 |

## Objective
The owner sees for each pair and candle size when it was last complete, and what was missed.

## Business justification
Old or missing candles make every signal and measurement unavailable. Today this is visible only in a log.

## Background
VERIFIED on 28 Dec 2026: migration 0038 stores `market_data_status` and `market_data_gaps` and lets the API read both, but no route and no page uses them.

## Detailed instructions
1. Add one read for signed-in users with the last complete time per pair and size, and the open gaps.
2. Show it on the System Health page, with a plain word for current, late, off and unknown.
3. If the read fails, say that it is unknown; never show it as current.

## Scope
**In:** The read, the page part, tests.
**Out:** Starting or stopping the service from the browser; deleting data. Any live mode, production credential or host, real money, risk-limit change or cloud spend.

## Files or components (hypotheses until refined)
`api/src/tradeapi/system/`, `web/src/features/system/`

## Dependencies
S3-15 (#324).

## Security considerations
Public market data, no account data. No host name or address in the answer.

## Testing requirements
- Current, late, never filled, service off, database down.
- Playwright and accessibility checks of the page.

## Acceptance criteria
- [ ] Every approved pair and size has a line with a time or an honest "unknown".
- [ ] A stopped service is shown as late within the stated time.

## Definition of done
`docs/quality/DEFINITION_OF_DONE.md`, with evidence from real runs and a progress register entry.

## Documentation updates
SYSTEM_ARCHITECTURE endpoint table.

## Deliverables
The change, its tests and the documents above.

## Pull request requirements
Its own small draft PR from the template, every section filled.

## Risks and rollback
Low. Revert.

## Owner approvals
The owner's "merge N". Filing this issue authorises nothing (A25).
