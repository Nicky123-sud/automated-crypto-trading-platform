# [TD-23] Overview: mobile key-metrics layout in two columns, no awkward word breaks

| Field | Value |
|---|---|
| ID | TD-23 |
| Phase | 2 (frontend follow-up to S2-10). Frontend track (A59) |
| State | FILED (10 Dec 2026). Not READY: Claude Web marks READY |
| GitHub | #208 |
| Labels | `priority:medium`, `type:feature`, `area:frontend`, `accessibility` |
| Depends on | S2-10 (#44, PR #170) merged |
| Requirements | Owner review of the #170 screenshots (10 Dec 2026, 15:04 UTC), item 1; NFR phone-first (S2-10) |

## Business outcome
On a phone (375 px wide) the owner reads the key metrics at a glance, without long single-column scrolling and without labels such as "unavailable" splitting mid-word.

## Finding
In the accepted #170 screenshots at 375 px, the key-metrics tiles stack one per row, and the word "unavailable" breaks awkwardly inside a tile.

## Scope
1. A responsive two-column grid for the key-metrics tiles on narrow screens, where a tile's content fits; a tile that needs the full width may span both columns.
2. No mid-word breaks for status words ("unavailable", "testnet", "simulated", "halted"): use `white-space: nowrap` or `overflow-wrap: normal` / `hyphens: none` on badges and labels, and shrink or wrap at word boundaries only.
3. Every tile keeps its source label (LIVE / TESTNET / SIMULATED / UNAVAILABLE) visible and readable.

## Out of scope
Desktop width (TD-24), the chart label (TD-25), any change to data, halt behaviour or trading permissions.

## Prerequisites
#170 merged. No new dependency.

## Files likely affected (hypotheses until verified)
`web/src/app/globals.css`, `web/src/features/overview/Overview.tsx`, `web/src/features/overview/Overview.test.tsx`.

## API and data contracts
None.

## Security and financial impact
None. CSS and markup only; the Content Security Policy is not changed.

## Failure modes
A two-column tile too narrow for a Decimal value: the value must wrap at a sensible point or the tile spans both columns; a value is never truncated or rounded for layout.

## Tests
- Component test: the metrics container has the two-column class at the narrow breakpoint; status badges carry the no-break style.
- Playwright screenshots at 375 px and 1440 px (S2-11 tooling), attached to the PR, with HALTED account and platform states shown.

## Acceptance criteria
- At 375 px, key metrics show in two columns where they fit; no status word breaks mid-word (screenshot evidence).
- Every value still shows its source label; UNAVAILABLE stays UNAVAILABLE (no value substituted).
- HALTED account and platform banners stay visible and unchanged.
- web CI green (lint, types, tests, build).

## Definition of done
Acceptance criteria met with screenshot and CI evidence; owner reviews the screenshots; progress register updated.

## Docs
Progress register entry.

## Deliverables
CSS and markup change, tests, screenshots.

## PR requirements
Draft PR from `feat/<issue>-mobile-metrics`, template filled, screenshots attached. Non-critical (UI only).

## Risks and rollback
Low. Revert the PR.
