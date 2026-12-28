# [TD-67] An account can choose stricter risk limits than the platform

| Field | Value |
|---|---|
| ID | TD-67 |
| Phase | 4: Risk and execution |
| State | **SPEC**, filed 28 Dec 2026 after the owner asked what is still missing. Not READY: Claude Web refines it against the code and marks it READY |
| GitHub | #447 |
| Labels | `priority:high`, `type:feature`, `area:risk`, `area:backend`, `area:frontend` |
| Depends on | S4-03 to S4-05 (DONE), S4-17 (#297) |
| Requirements | ADR-012, FR-21, FR-22, FR-23, A27 |

## Objective
An account owner can lower their own risk per trade, daily loss and drawdown. The platform's 0.5%, 2% and 10% stay the most that is ever allowed.

## Business justification
ADR-012 promises this to every user, and it is the simplest way to start more carefully.

## Background
VERIFIED on 28 Dec 2026: no table, route or check holds a limit per account. The risk page answers `null` and says that none is set.

## Detailed instructions
1. Migration: limits per account with forced row-level security, history kept, and a database check that refuses any value looser than the platform's.
2. The risk service takes the stricter of the two for every decision, and refuses the entry if it cannot read them.
3. Stricter counts at once. Back toward the platform's value counts as more risk: security key and the 24-hour wait of A15.
4. Show both values on the risk page and let the account owner change them.

## Scope
**In:** The three limits above for practice and testnet accounts.
**Out:** Any change to 0.5%, 2%, 10% or to the 30% and 60% caps; looser values; live accounts. Any live mode, production credential or host, real money, risk-limit change or cloud spend.

## Files or components (hypotheses until refined)
A migration, `risk/src/riskengine/`, `api/src/tradeapi/risk_read/`, `web/src/features/risk/`

## Dependencies
S4-03 to S4-05 (DONE), S4-17 (#297).

## Security considerations
Row-level security with a cross-account test. The database, not only the API, refuses a looser value. Every change is audited.

## Testing requirements
- Stricter, equal, looser, missing and unreadable values, at each exact edge.
- Property test: the value used is never above the platform's.
- Another account's limits are never read or changed.

## Acceptance criteria
- [ ] No path stores or uses a value looser than the platform's.
- [ ] A stricter value refuses an entry the platform's value would allow, in the practice run.
- [ ] Unreadable limits refuse entries, and exits stay possible.

## Definition of done
`docs/quality/DEFINITION_OF_DONE.md`, with evidence from real runs and a progress register entry.

## Documentation updates
RISK_ENGINE_ARCHITECTURE, FINANCIAL_SAFETY_SPEC, ADR-012 note.

## Deliverables
The change, its tests and the documents above.

## Pull request requirements
Its own small draft PR from the template, every section filled.

## Risks and rollback
High: it is part of every decision. Without rows the platform's values apply as today.

## Owner approvals
Critical: risk engine and access policy. Individual review and the owner's "merge N". The refined ticket goes to the owner before code. Filing this issue authorises nothing (A25).
