# [S2-15h] AfrikaFX brand guidelines, design-system and asset-register documents

| Field | Value |
|---|---|
| ID | S2-15h |
| Phase | 2: Backend and owner dashboard (Sprint 2) |
| State | **SPEC**: filed 15 Dec 2026 in the phase and issue sync (A62). Not READY: Claude Web refines it against the code and marks it READY; the owner's approvals below still apply |
| GitHub | #278 (filed 15 Dec 2026 in the phase and issue sync, #275) |
| Labels | `priority:high`, `type:documentation`, `area:frontend`, `governance` |
| Depends on | S2-15 (#206 merged, epic spec), owner decisions D1, D2 (15 Dec 2026, 15:07 UTC) and D3 (15:14 UTC) |
| Requirements | Owner decisions D1 (logo Concept 2), D2 (15 Dec palette), D3 (logo and OFL font files may be committed to the public repository); the AfrikaFX design-system proposal pack of 15 Dec 2026 (project files, `proposals/2026-12-15-afrikafx-design-system/`, sections B, C, D to F, G.2 FE-1) |

## Objective
Put the approved brand and design system into the repository as the single reference every frontend ticket follows, and record that Concept 2 and the 15 Dec palette supersede the 10 Dec C2/C3 decisions and the "avoid continent outlines" line.

## Business justification
Without one written reference each screen ticket would re-decide colours, type and states, and the 10 Dec spec in #206 would contradict the owner's 15 Dec decisions.

## Detailed instructions
1. Write `docs/brand/BRAND_GUIDELINES.md` from pack section B (name, product line, tagline, logo usage, clear space, minimum sizes, misuse).
2. Write `docs/brand/DESIGN_SYSTEM.md` from pack sections C to F (tokens, contrast table with the five known decorative-only failures, components, responsive rules, accessibility).
3. Write `docs/brand/ASSET_REGISTER.md`: planned assets with origin, author, version and licence; D3 recorded with its limits (only the logo SVG/PNG and Inter/Space Grotesk OFL files).
4. Update the S2-15 spec to Concept 2 and the 15 Dec palette; add a decision-register note (governance document: the PR is critical and the owner merges it individually).
5. State the C1 caveat: trademark and legal clearance precede any public marketing use.

## Implementation scope
**In:** the steps above, their tests and documentation.
**Out:** anything not listed; any live mode, production credential or host, real-money action, risk-limit change or cloud spend.

## Files or components (hypotheses until refined)
`docs/brand/` (new), `docs/roadmap/issues/phase-02/S2-15-afrikafx-branding.md`, `docs/decision-register.md`, `docs/README.md`

## Dependencies
S2-15 (#206 merged, epic spec), owner decisions D1, D2 (15 Dec 2026, 15:07 UTC) and D3 (15:14 UTC)

## Security considerations
Docs only. No claim of trademark clearance, live trading or returns. No personal data.

## Testing requirements
- Governance check `python .github/scripts/governance_check.py`.
- A reviewer compares every hex value and contrast ratio with pack section C (listed in the PR).

## Acceptance criteria
- [ ] The three documents exist and their values match the pack exactly.
- [ ] The register note names D1, D2 and D3 with the owner's times and says what each does not approve.
- [ ] The C1 caveat and the D3 limits are stated.

## Definition of done
The general definition of done (`docs/quality/DEFINITION_OF_DONE.md`): every acceptance criterion met with evidence from real runs, CI green, documentation updated, progress register entry written.

## Documentation updates
`docs/README.md` index, progress register.

## Deliverables
Three brand documents, the updated S2-15 spec, one register note.

## Pull request expectations
Draft PR on its own branch `feat/<issue>-<slug>` using the PR template; before/after screenshots at 375 px and 1440 px in dark and light themes, including halted and unavailable states; empty dependency diff unless the ticket names an approved dependency; waits for the owner's "merge N" (A47).

## Risks and rollback
Revert; documents only.

## Owner approvals
Critical because it edits the decision register: the owner's individual "merge N". Filing this issue authorises nothing (A25, A62).
