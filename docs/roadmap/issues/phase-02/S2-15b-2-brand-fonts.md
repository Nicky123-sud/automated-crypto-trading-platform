# [S2-15b-2] Inter and Space Grotesk fonts (OFL) served locally

| Field | Value |
|---|---|
| ID | S2-15b-2 |
| Phase | 2: Backend and owner dashboard (Sprint 2) |
| State | **SPEC**: filed 15 Dec 2026 in the phase and issue sync (A62). Not READY: Claude Web refines it against the code and marks it READY; the owner's approvals below still apply |
| GitHub | #280 (filed 15 Dec 2026 in the phase and issue sync, #275) |
| Labels | `priority:medium`, `type:feature`, `area:frontend` |
| Depends on | S2-15b; D3 (approved 15 Dec 2026, 15:14 UTC) |
| Requirements | D3: only the original OFL font files, with `OFL.txt` and an asset-register entry; the AfrikaFX design-system proposal pack of 15 Dec 2026 (project files, `proposals/2026-12-15-afrikafx-design-system/`, sections B, G.2) |

## Objective
Serve the brand fonts from the repository through `next/font/local`, with licence files and verified hashes.

## Business justification
The wordmark and numerals depend on these fonts; serving them locally avoids a third-party font host and keeps the CSP strict.

## Detailed instructions
1. Take WOFF2 files from the official Inter and Space Grotesk releases; record version and SHA-256.
2. Add `OFL.txt`, NOTICE and `docs/tooling-inventory.md` entries; check the Reserved Font Name rule.
3. Load through `next/font/local`; no external font request.

## Implementation scope
**In:** the steps above, their tests and documentation.
**Out:** anything not listed; any live mode, production credential or host, real-money action, risk-limit change or cloud spend.

## Files or components (hypotheses until refined)
`web/src/app/fonts/` (new), `web/src/app/layout.tsx`, `docs/brand/ASSET_REGISTER.md`, `docs/tooling-inventory.md`, NOTICE

## Dependencies
S2-15b; D3 (approved 15 Dec 2026, 15:14 UTC)

## Security considerations
Frontend only: no change to `web/src/proxy.ts`, `web/src/api/client.ts`, session or role logic, or any backend file (a diff check in the PR). No browser storage. No marketing claim, no returns claimed, nothing presented as live that is not confirmed live. No font is fetched from a third-party host at runtime (CSP unchanged).

## Testing requirements
- Vitest unit tests for every new component or helper; the existing Vitest files, the CSP hash test and the no-browser-storage test pass unchanged.
- `pnpm --dir web lint`, `pnpm --dir web exec tsc --noEmit`, `pnpm --dir web test`.
- Every displayed value carries its label (live, testnet, simulated or unavailable, A40); a test feeds an unavailable response and asserts no number is invented.
- A test checks the font file hashes against the asset register.

## Acceptance criteria
- [ ] Fonts load locally; no external font request (CSP test).
- [ ] Licence, version and hash recorded for each file.
- [ ] No other binary asset type committed.

## Definition of done
The general definition of done (`docs/quality/DEFINITION_OF_DONE.md`): every acceptance criterion met with evidence from real runs, CI green, documentation updated, progress register entry written.

## Documentation updates
Asset register, tooling inventory.

## Deliverables
Font files, licence files, register entries.

## Pull request expectations
Draft PR on its own branch `feat/<issue>-<slug>` using the PR template; before/after screenshots at 375 px and 1440 px in dark and light themes, including halted and unavailable states; empty dependency diff unless the ticket names an approved dependency; waits for the owner's "merge N" (A47).

## Risks and rollback
Revert; system fonts return.

## Owner approvals
Asset files in a public repository: the owner's "merge N"; D3 covers only these file types. Filing this issue authorises nothing (A25, A62).
