# [S2-10] Overview screens, phone-first

| Field | Value |
|---|---|
| ID | S2-10 |
| Phase | 2: Backend and owner dashboard |
| State | REFINED (8 Dec 2026). READY only when the owner names it in the Claude Code prompt or Claude Web marks it |
| GitHub | #44 (published 3 Dec 2026, A25; Phase 2 approved, A26) |
| Labels | `priority:high`, `type:feature`, `area:frontend` |
| Depends on | S2-09 (#43, PR #160); TD-10 (#161, current-session endpoint). Stack on the TD-10 PR while it is unmerged (A38) |
| Requirements | FR-07, FR-08 (view, partial), NFR-08, NEW-8 |

## Ticket control (full standard, EXECUTION_PROTOCOL.md section 6)

Refined by Claude Web on 8 Dec 2026 against `main` at `4d7f874` plus PRs #158 (`b302604`) and #160 (`6483fd0`).

| Item | Value |
|---|---|
| Branch | `feat/44-overview` |
| Owner approvals | **Chart library approved by the owner, 8 Dec 2026, 01:36 UTC:** TradingView Lightweight Charts, pinned and licence-verified, with dependency and advisory checks; candlesticks, zoom, pan, crosshair inspection, and room for volume, indicators and trade markers later; no trading permission or execution path. Before merging: **critical** (new dependency, #125): the owner's "merge N" |
| New dependencies | `lightweight-charts` **5.3.0** exactly (Apache-2.0, released 10 Nov 2026, latest on 8 Dec) and its one dependency `fancy-canvas` 2.1.0 (MIT). The npm advisory database lists no advisory for either (checked 8 Dec 2026). Re-check both at implementation time and record the result in `docs/tooling-inventory.md`. Keep the library's NOTICE attribution (its `attributionLogo` default stays on) |
| Not allowed | Any other new package (a second chart library, a state library, a UI kit) without a new owner approval; any order, trade or control action from the chart |
| Data contracts (from PR #158) | `GET /api/v1/prices` and `WS /api/v1/ws/prices` (`source`, `stale`, `exchange_ts`), `GET /api/v1/candles?symbol&timeframe&from&to` (max 5,000 rows, `next_from`), `GET /api/v1/portfolio` (`source` simulated or unavailable, `total_in_stake`, balances), `GET /api/v1/halt` (account and platform rows separately), `GET /api/v1/metrics?scope=simulated`, `GET /api/v1/auth/session` (TD-10). Amounts are Decimal strings |
| Files (hypotheses) | `web/src/app/page.tsx` or `web/src/app/(dashboard)/page.tsx`, `web/src/features/overview/{PriceTile,CandleChart,PortfolioCard,HaltBanner,MetricsStrip}.tsx`, `web/src/lib/money.ts`, `web/src/api/client.ts`, tests; possibly `api/src/tradeapi/account/routes.py` and `market/routes.py` for plain-notation Decimals |

### Decisions (refinement)
1. **Decimals reach the chart as numbers only inside the chart.** The chart library needs JavaScript numbers to draw. Convert with `Number(string)` only in `CandleChart` for plotting, never for a value shown as text, a total or a calculation; every displayed number goes through `formatDecimal`. Record this exception beside the ESLint no-float rule with its reason.
2. **Plain notation.** The API must send Decimals in plain notation (`format(d, "f")`), or `formatDecimal` must accept exponents; a test with a value such as `0.00000001` proves it is shown, not "unavailable".
3. **CSP unchanged.** The chart must work under the existing nonce CSP on the built app; no `unsafe-inline` or `unsafe-eval` is added. If the library needs one, stop and report.
4. **Session from TD-10.** The page reads the active account and context from `GET /api/v1/auth/session`, not from browser storage.

### Failure modes
| Failure | Behaviour |
|---|---|
| Price feed down or stale | Tile shows "stale since <time>" or "unavailable"; never the last price as fresh |
| Candles empty or `unavailable` | Chart shows a "no data" state; no sample candles |
| Portfolio or metrics `unavailable` | Card shows UNAVAILABLE with the reason; no zero |
| Halt read fails | Banner shows "halt state unavailable" (never "running") |

### Test commands
```sh
pnpm --filter web lint && pnpm --filter web typecheck && pnpm --filter web test && pnpm --filter web build
uv run pytest -q api/tests   # if the API serialisation changes
```
Playwright screenshots at 375 x 812 and 1440 x 900 are evidence on the owner's machine until S2-11 adds Playwright to CI.

### Evidence artefacts
CI run link; component test names; screenshots in the PR; the advisory check output for `lightweight-charts` and `fancy-canvas`.

### Rollback
Revert the PR; remove the package from `web/package.json` and the lock file.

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
- Candle chart with TradingView Lightweight Charts (owner approval, 8 Dec 2026) for 1m, 5m, 1h and 1d: candlesticks, zoom, pan and crosshair inspection; built so volume, indicators and trade markers can be added later.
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
