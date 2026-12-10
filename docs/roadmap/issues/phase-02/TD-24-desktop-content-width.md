# [TD-24] Overview: use desktop screen width better

| Field | Value |
|---|---|
| ID | TD-24 |
| Phase | 2 (frontend follow-up to S2-10). Frontend track (A59) |
| State | FILED (10 Dec 2026). Not READY: Claude Web marks READY |
| GitHub | #209 |
| Labels | `priority:low`, `type:feature`, `area:frontend` |
| Depends on | S2-10 (#44, PR #170) merged |
| Requirements | Owner review of the #170 screenshots (10 Dec 2026, 15:04 UTC), item 2 |

## Business outcome
At desktop widths (1440 px and up) the Overview uses the available space, so the chart and metrics are larger and less scrolling is needed.

## Finding
In the accepted #170 screenshot at 1440 px the content sits in a narrow column with wide empty margins.

## Scope
1. Review the content max-width at desktop breakpoints; widen it (for example to about 1280 to 1440 px) or use a multi-column layout (chart beside the key metrics) where it helps reading.
2. Keep line lengths of text readable; widen the chart and tiles rather than paragraphs.
3. Keep the phone layout (and TD-23's two-column metrics) unchanged.

## Out of scope
Mobile metrics (TD-23), chart label (TD-25), data, halt behaviour, trading permissions, new pages.

## Prerequisites
#170 merged. No new dependency.

## Files likely affected (hypotheses until verified)
`web/src/app/globals.css`, `web/src/features/overview/Overview.tsx`, `web/src/features/shell/Shell.tsx`.

## API and data contracts
None.

## Security and financial impact
None. Layout only; the CSP is not changed.

## Failure modes
The chart must resize with its container (lightweight-charts autosize or a resize observer) and never overflow at intermediate widths (1024 px, 1280 px).

## Tests
- Playwright screenshots at 1024, 1440 and 1920 px, with HALTED states shown.
- Existing Overview tests still pass.

## Acceptance criteria
- At 1440 px the content uses noticeably more of the width; no horizontal scroll at 1024 to 1920 px (screenshot evidence).
- HALTED account and platform states stay clearly visible; source labels unchanged.
- web CI green.

## Definition of done
Acceptance criteria met with screenshot and CI evidence; owner reviews the screenshots; progress register updated.

## Docs
Progress register entry.

## Deliverables
Layout change, screenshots.

## PR requirements
Draft PR from `feat/<issue>-desktop-width`, template filled, screenshots attached. Non-critical (UI only).

## Risks and rollback
Low. Revert the PR.
