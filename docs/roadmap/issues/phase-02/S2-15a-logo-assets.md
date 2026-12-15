# [S2-15a] AfrikaFX logo, favicon and app-icon assets

| Field | Value |
|---|---|
| ID | S2-15a |
| Phase | 2: Backend and owner dashboard (Sprint 2) |
| State | **SPEC**: filed 15 Dec 2026 in the phase and issue sync (A62). Not READY: Claude Web refines it against the code and marks it READY; the owner's approvals below still apply |
| GitHub | #281 (filed 15 Dec 2026 in the phase and issue sync, #275) |
| Labels | `priority:medium`, `type:feature`, `area:frontend` |
| Depends on | S2-15h; D3 (approved); the owner's sign-off on the final artwork after an optical-kerning pass |
| Requirements | D1 (Concept 2), D3; the AfrikaFX design-system proposal pack of 15 Dec 2026 (project files, `proposals/2026-12-15-afrikafx-design-system/`, sections B, G.2, H.3) |

## Objective
Commit the approved Concept 2 logo family to the web app: SVG logos, favicon, app icons and PNG exports.

## Business justification
The product name AfrikaFX needs its approved mark in the dashboard; the files must be original and safe to serve.

## Detailed instructions
1. Copy the `concept-2/svg` files after the owner signs off the artwork to `web/public/branding/`; favicon to `web/src/app/icon.svg`.
2. Add PNG exports for app icons.
3. Register every file in `docs/brand/ASSET_REGISTER.md`.

## Implementation scope
**In:** the steps above, their tests and documentation.
**Out:** anything not listed; any live mode, production credential or host, real-money action, risk-limit change or cloud spend.

## Files or components (hypotheses until refined)
`web/public/branding/` (new), `web/src/app/icon.svg`, `docs/brand/ASSET_REGISTER.md`

## Dependencies
S2-15h; D3 (approved); the owner's sign-off on the final artwork after an optical-kerning pass

## Security considerations
A test parses every brand SVG and rejects `<script>`, `<image>`, external `href`, `filter`, gradients and a missing `viewBox` or `<title>`. No trademark claim (C1).

## Testing requirements
- The SVG safety test above.
- Each SVG renders at 16, 24, 32, 48 and 160 px on light and dark (Playwright screenshots once #181 merges).

## Acceptance criteria
- [ ] Every asset registered with origin, author, version and licence.
- [ ] The SVG safety test passes.
- [ ] The owner's artwork sign-off is quoted in the PR.

## Definition of done
The general definition of done (`docs/quality/DEFINITION_OF_DONE.md`): every acceptance criterion met with evidence from real runs, CI green, documentation updated, progress register entry written.

## Documentation updates
Asset register.

## Deliverables
Logo, favicon and icon files.

## Pull request expectations
Draft PR on its own branch `feat/<issue>-<slug>` using the PR template; before/after screenshots at 375 px and 1440 px in dark and light themes, including halted and unavailable states; empty dependency diff unless the ticket names an approved dependency; waits for the owner's "merge N" (A47).

## Risks and rollback
Revert; the text wordmark remains.

## Owner approvals
Owner's artwork sign-off, then "merge N". Filing this issue authorises nothing (A25, A62).
