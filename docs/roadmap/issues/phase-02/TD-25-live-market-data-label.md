# [TD-25] Overview chart: replace the ambiguous "LIVE" label with "LIVE MARKET DATA"

| Field | Value |
|---|---|
| ID | TD-25 |
| Phase | 2 (frontend follow-up to S2-10). Frontend track (A59) |
| State | FILED (10 Dec 2026). Not READY: Claude Web marks READY |
| GitHub | #210 |
| Labels | `priority:high`, `type:feature`, `area:frontend` |
| Depends on | S2-10 (#44, PR #170) merged |
| Requirements | Owner review of the #170 screenshots (10 Dec 2026, 15:04 UTC), item 3; CLAUDE.md "every displayed value is labelled live, testnet, simulated (dry-run) or unavailable" |

## Business outcome
Nobody reading the chart can mistake a public market-data feed for live trading. The market-data status is shown apart from the trading environment (testnet / dry-run) and the execution status.

## Finding
In #170 the chart's source badge reads `LIVE` when public prices are streaming (`Overview.tsx`, `SourceBadge label={view.state === "ready" ? "LIVE" : "UNAVAILABLE"}`). Next to testnet or dry-run balances, `LIVE` can be read as "live trading".

## Scope
1. The chart badge reads `LIVE MARKET DATA` (or an equally precise label agreed in review) when public prices are current, and `MARKET DATA UNAVAILABLE` (or keeps `UNAVAILABLE`) otherwise.
2. Market-data status, trading environment (TESTNET / SIMULATED dry-run) and execution status (for example HALTED, not trading) are three separate, separately labelled indicators; none reuses another's wording.
3. Review every other place the bare `LIVE` source label is shown for market data and apply the same wording; balances and orders keep their own labels (testnet / simulated / unavailable).

## Out of scope
Any change to the data source, halt behaviour, trading permissions or live mode (live mode stays forbidden). Layout (TD-23, TD-24).

## Prerequisites
#170 merged. No new dependency.

## Files likely affected (hypotheses until verified)
`web/src/features/overview/Overview.tsx`, `web/src/features/overview/view.ts` (`SourceLabel`), `web/src/features/overview/*.test.ts(x)`.

## API and data contracts
None (display labels only). If `SourceLabel` changes, the API's stored source label (TD-13) is unchanged; only the display text changes.

## Security and financial impact
Reduces the risk of a user mistaking market data for live trading. No CSP change.

## Failure modes
A label change must not make a stale or missing feed look current: stale prices still show as unavailable.

## Tests
- Unit/component tests: the chart badge says `LIVE MARKET DATA` when ready and the unavailable label otherwise; the environment badge and the HALTED banner are separate elements with their own text.
- A test that no market-data element renders the bare text `LIVE`.

## Acceptance criteria
- The chart never shows the bare label `LIVE`; it shows `LIVE MARKET DATA` (or the agreed precise label).
- Market-data, environment and execution statuses are distinct and visible; HALTED stays clearly visible.
- web CI green; screenshots at 375 and 1440 px attached.

## Definition of done
Acceptance criteria met with test, screenshot and CI evidence; progress register updated.

## Docs
Progress register entry; update the label list in `view.ts`'s header comment and any dashboard doc that names the labels.

## Deliverables
Label change, tests, screenshots.

## PR requirements
Draft PR from `feat/<issue>-market-data-label`, template filled. Non-critical (UI labels only).

## Risks and rollback
Low. Revert the PR.
