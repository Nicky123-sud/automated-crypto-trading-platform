# [S2-15] Apply the AfrikaFX brand to the dashboard

| Field | Value |
|---|---|
| ID | S2-15 |
| Phase | 2: Backend and owner dashboard (frontend track, A59) |
| State | **SPEC, BLOCKED on owner brand inputs** (section "Missing brand specifications"). Not READY. Claude Web marks it READY once the inputs are supplied and approved |
| GitHub | Not published yet. Publish with `.github/scripts/publish_phase_issues.sh 2` after this spec merges |
| Labels | `priority:medium`, `type:feature`, `area:frontend` |
| Depends on | S2-09 (DONE, PR #160) and S2-10 (#44, PR #170 held for the owner's screenshot review). Owner brand inputs. A legal view on the name (see Security and legal) |
| Requirements | Owner's stated intent, 9 Dec 2026: the product/bot name will be AfrikaFX; the owner designs the logo. Not yet a recorded decision. A40 (data labels), WCAG 2.1 AA (NFR, accessibility) |

## Objective
Replace the placeholder name "Trading platform" with the approved AfrikaFX identity in the user-facing dashboard, using approved assets only, without changing any behaviour, data label or security control.

## Business justification
The platform is invite-only and multi-user (A27). A consistent, recognisable name and mark on the login page, header and browser tab helps invited users recognise the real site, which also supports phishing resistance.

## Background (VERIFIED against `main` at `14058f8`)
The placeholder name appears in:
- `web/src/app/layout.tsx` (`metadata.title`), `web/src/app/login/page.tsx` (`Sign in · Trading platform`), `web/src/features/shell/Shell.tsx` (header `.brand`);
- `web/src/app/globals.css`: colour tokens `--bg`, `--fg`, `--muted`, `--line`, `--accent` (light and dark), system font stack;
- `web/public/`: does not exist; there is no favicon or app icon;
- `api/src/tradeapi/app.py` (`Trading platform API`, OpenAPI title);
- `api/src/tradeapi/auth/totp.py` (`ISSUER`, shown in authenticator apps) and `api/src/tradeapi/settings.py` (`WEBAUTHN_RP_NAME` default).
The web CSP allows `img-src 'self' data:` and `font-src 'self'` only (`web/src/proxy.ts`), so fonts and images must be self-hosted.

## Missing brand specifications (owner to supply; nothing below is invented)
| # | Item | What is needed | Why it blocks |
|---|---|---|---|
| B1 | Name and usage | Exact spelling and casing ("AfrikaFX"?); whether it names the company, the product, the bot or all three; legal entity name if different; any tagline; the short name for small screens | Every string change depends on it |
| B2 | Name clearance | Owner confirmation that the name is cleared for use (trademark search, domain), and a legal view on "FX" for a crypto **spot** platform, since "FX" usually means foreign exchange, which is regulated separately (ties to O22 / TD-07 legal review) | A misleading or contested name is costly to undo once users see it |
| B3 | Logo files | Primary logo and mark-only icon as **SVG**, plus monochrome, light-background and dark-background variants; clear-space and minimum-size rules | No logo can be drawn or guessed |
| B4 | Icon set | Favicon (SVG and 32 px PNG), Apple touch icon 180 px, 192 px and 512 px (one maskable) PNGs, generated from B3 | Browser tab and phone home-screen icons |
| B5 | Artwork rights | Written confirmation that the owner holds the rights to the logo and font, and accepts that committing them to this **public** repository lets anyone copy the files (trademark protection, not secrecy, protects a brand) | Public-repo rule in CLAUDE.md |
| B6 | Colour palette | Hex values for primary, secondary, neutrals, and semantic success, warning and danger, for light and dark mode | Replaces the five CSS tokens |
| B7 | Status colours | Whether the brand colours may be used for the LIVE, TESTNET, SIMULATED and UNAVAILABLE badges, or those keep their own fixed colours. Recommendation: keep them fixed and always worded, never colour-only (A40) | Data labels must stay unmistakable |
| B8 | Typography | Typeface name(s), weights, licence that permits self-hosting (WOFF2 files supplied or a named open-licence font), and tabular numerals for prices. Or: keep the system font stack | CSP allows `font-src 'self'` only; no Google Fonts CDN |
| B9 | Voice and wording | Preferred tone; the risk disclaimer text for the login page and footer, if any (no performance promises; owner and legal approve) | User-facing claims about trading need approval |
| B10 | Authenticator and passkey labels | Whether the TOTP issuer and WebAuthn RP name change to AfrikaFX. Existing TOTP entries keep the old label until re-enrolled; the RP **name** is display-only (the RP ID is not changed) | Visible to users in their authenticator apps |

## Technical requirements (once B1 to B10 are supplied)
- One brand module (for example `web/src/lib/brand.ts`) holds the name, short name and title format; no component hard-codes the name.
- Colours become CSS custom properties in `globals.css`; every text and badge pair meets WCAG 2.1 AA contrast (4.5:1 body, 3:1 large text and UI) in both modes.
- Assets live in `web/public/brand/` (self-hosted); the CSP is not loosened.
- The data-source badges (A40) stay worded and distinguishable without colour.
- TOTP issuer and RP name changes, if approved under B10, go through settings with the current value as the fallback, in a separate commit.

## Implementation scope
**In:** web title and metadata, login page, header, favicon and app icons, colour tokens, self-hosted font if approved, OpenAPI title, and the TOTP/RP labels only if B10 says so.
**Out:** inventing or editing any logo, colour or font; a marketing site; renaming the repository, packages, Python modules or Docker images; changing the RP ID; any change to auth logic, data labels, risk or trading code.

## Files or components (hypotheses until refined)
`web/src/app/layout.tsx`, `web/src/app/login/page.tsx`, `web/src/features/shell/Shell.tsx`, `web/src/app/globals.css`, new `web/src/lib/brand.ts`, new `web/public/brand/*`, `api/src/tradeapi/app.py`, `api/openapi.json`; optionally `api/src/tradeapi/auth/totp.py` and `api/src/tradeapi/settings.py` (B10).

## Dependencies
S2-09 (DONE). S2-10: must land after PR #170 merges, so the owner's screenshot review of #170 is not invalidated. No new npm or Python dependency.

## Security considerations
No change to the CSP, cookies, auth flow or headers. Asset files are checked for embedded scripts (SVG `<script>`, external references) before commit; SVGs are served as files, not inlined from untrusted input. Changing the TOTP issuer does not change secrets or codes.

## Testing requirements
Vitest: the name renders from the brand module in the header, title and login page; no component contains the literal old name. Playwright (S2-11): login and Overview screenshots in light and dark mode; badge text still present. A contrast check over the token pairs. Existing CSP test unchanged and green. If B10 applies: API test that the provisioning URI carries the new issuer.

## Acceptance criteria
1. B1 to B10 answered by the owner and recorded in the ticket before work starts.
2. No string "Trading platform" remains in user-facing web output (checked by test).
3. Favicon and icons load from `'self'` with the CSP unchanged.
4. All token pairs pass WCAG AA contrast in both modes.
5. LIVE / TESTNET / SIMULATED / UNAVAILABLE badges are unchanged in wording and remain distinguishable without colour.
6. All web, API, lint, type and security checks green.

## Definition of done
Global definition in docs/quality/DEFINITION_OF_DONE.md, plus the owner's sign-off on light and dark screenshots of the login page and Overview.

## Documentation updates
`README.md` title line, `docs/progress-register.md`, and a decision-register entry recording the approved name and usage (B1, B2).

## Pull request expectations
Branch `feat/<issue>-afrikafx-branding`; draft PR with every template section filled; screenshots attached; waits for the owner's "merge N".

## Risks and rollback
Risk: a name or mark that later needs to change (B2). Risk: a palette that weakens the data-label distinction (B7). Rollback: revert the PR; the brand module falls back to the placeholder name and the previous tokens.
