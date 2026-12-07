# [S2-10] Overview screens, phone-first

| Field | Value |
|---|---|
| ID | S2-10 |
| Phase | 2: Backend and owner dashboard |
| State | SPEC: Phase 2 is approved (A26). Claude Web refines this ticket to the full standard (docs/EXECUTION_PROTOCOL.md, section 6) before it can be READY |
| GitHub | #44 (published 3 Dec 2026, A25; Phase 2 approved, A26) |
| Labels | `priority:high`, `type:feature`, `area:frontend` |
| Depends on | S2-09 |
| Requirements | FR-07, FR-08 (view, partial), NFR-08, NEW-8 |

## Objective
Build the Overview page:
- price tiles, live, with a stale indicator;
- a candlestick chart;
- portfolio value with a data-source badge;
- the halt banner;
- the key metrics.

The key numbers must be visible without scrolling on a phone.

## Business justification
This is the owner's daily window into the system. It must make simulated versus real data, and halted versus running, unmistakable.

## Technical requirements
- Price tiles subscribe to `/ws/prices`; stale values are greyed with "stale since …".
- Candle chart (library approved in the tooling inventory) for 1m, 5m, 1h and 1d.
- Portfolio card shows `source` as a badge: `SIMULATED` (dry-run), `TESTNET`, later `LIVE` in a different colour, and `UNAVAILABLE` when there is no fresh value (never shown as zero). Totals are never mixed.
- Halt banner whenever `halt_state.halted`, showing level and reason.
- Metrics strip: net P&L, max drawdown, profit factor, Sharpe. Win rate is never shown alone (blueprint A5).
- Layout works at 375 px width.


## Multi-user requirements (ADR-012, A27)
- Every number is for the active account only and labelled with it. Platform totals across accounts are never shown on the Overview; that would mix different people's money.
- The halt banner shows the account halt and the platform-wide halt distinctly.

## Implementation scope
**In:** Overview page.
**Out:** controls (Phase 6) and strategy or backtest pages (Phase 3).

## Files or components
`web/src/app/(dashboard)/page.tsx`, `web/src/components/{PriceTile,CandleChart,PortfolioCard,HaltBanner,MetricsStrip}.tsx`, tests.

## Dependencies
S2-09.

## Security considerations
- No fabricated or demonstration values presented as live account data (owner rule, 7 Dec 2026; see Acceptance criteria).
No secrets in the client bundle. All data is rendered through React escaping; no `dangerouslySetInnerHTML`.

## Testing requirements
- Vitest component tests: stale state, halt banner, badge.
- Playwright at 375 × 812 and 1440 × 900, with screenshots attached to the PR.

## Acceptance criteria
- **Owner rule (7 Dec 2026, 15:22 UTC): real data only.** Every metric, balance, price and status shown comes from an actual backend interface. No fabricated or demonstration value is ever shown as live account data. Where no data exists the screen shows an explicit empty or "no data" state; sample data, only where unavoidable, is visibly labelled as sample and never styled or worded as live. Every value carries its source label (live, testnet, simulated/dry-run, unavailable). A test proves that with the backend returning nothing, no number appears.
- At phone width, price, portfolio value, halt state and drawdown are visible without scrolling.
- The stale indicator appears when the feed stops.

## Definition of done
Global definition of done; the owner views it on their own phone and confirms.

## Documentation updates
`docs/architecture/SYSTEM_ARCHITECTURE.md` (frontend), progress register with screenshots.

## Pull request expectations
Branch `feat/<issue>-overview`; screenshots in the PR.

## Risks and rollback
Low. Rollback: revert.
