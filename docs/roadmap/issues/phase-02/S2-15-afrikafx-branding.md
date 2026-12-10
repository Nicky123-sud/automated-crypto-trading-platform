# [S2-15] AfrikaFX brand identity and design system for the dashboard

| Field | Value |
|---|---|
| ID | S2-15 (epic), split into S2-15a to S2-15g below |
| Phase | 2: Backend and owner dashboard (frontend track, A59) |
| State | **SPEC, for owner review.** Not READY. After the owner approves this spec and answers the conflicts in section 4, Claude Web refines each sub-ticket and marks it READY |
| GitHub | Not published yet. Publish with `.github/scripts/publish_phase_issues.sh 2` after this spec merges |
| Labels | `priority:medium`, `type:feature`, `area:frontend` |
| Depends on | S2-09 (DONE, PR #160). S2-10 (#44, PR #170, held for the owner's screenshot review): every sub-ticket that touches the Overview lands after #170 merges. S2-11 (#181, held) for the Playwright screenshot job |
| Requirements | Owner's brand direction, 10 Dec 2026 (16 sections, project thread): approves the design direction, not implementation or merge. A40 (every value labelled live, testnet, simulated or unavailable). A51 (chart stylesheet hash in the CSP). WCAG 2.2 AA |

## 1. Assessment of the existing frontend (VERIFIED on `main` at `14058f8` and on PR #170's branch `feat/44-overview`)
- **Stack:** Next.js 16.5.1, React 19.3.1, TypeScript 5.9.3, Vitest. No CSS framework, no component library, no icon set. Three runtime dependencies (`next`, `react`, `react-dom`); PR #170 adds `lightweight-charts` 5.3.0 (A51).
- **Pages on `main`:** `/login`, `/logout`, `/` (shell: header with the text "Trading platform", account-context badge, account switcher, sign-out). #170 adds the Overview: halt banner (account and platform, `role="alert"` when halted or unknown), price tiles with stale warnings, portfolio value, key metrics, candlestick chart with timeframe buttons.
- **Styling:** one `web/src/app/globals.css` (94 lines on `main`, +191 in #170) with five tokens (`--bg`, `--fg`, `--muted`, `--line`, `--accent`) for light and dark via `prefers-color-scheme`; system font stack; no spacing, radius or type scale. The chart sets its colours in JavaScript (`CandleChart.tsx`, hard-coded hex values for light and dark).
- **Assets:** `web/public/` does not exist. No favicon, app icon or logo.
- **Security:** a strict nonce-based CSP in `web/src/proxy.ts`: `style-src 'self' 'nonce-…' '<chart hash>'`, `font-src 'self'`, `img-src 'self' data:`, `connect-src 'self'`; no `unsafe-inline`. `chart-csp.test.ts` (#170) recomputes the chart hash from the installed library.
- **Data rules already in code:** source labels with the fail-closed mapping (TD-13), `lib/money.ts` for Decimal-string formatting, halt state shown as unavailable when unknown.
- **Name elsewhere:** `api/src/tradeapi/app.py` (OpenAPI title), `api/src/tradeapi/auth/totp.py` (`ISSUER`, shown in authenticator apps), `api/src/tradeapi/settings.py` (`WEBAUTHN_RP_NAME` default).
- **Backend data that exists** (`api/openapi.json`): prices, candles, portfolio (with `source`), halt (account and platform: `halted`, `level`, `reason`, `set_at`, `source`), health and ready, strategies and configs, capital (POST only), auth and WebAuthn. **Not served:** a trading-environment field, equity, drawdown and daily P&L reads, exposure, recent orders, trade events, alerts, notifications, audit-event reads, protective-exit confirmation.

Conclusion: the frontend is small and clean, so the brand can be applied as tokens and a few shared components without a rewrite. Most of the 18 screens in the brief do not exist yet: this epic sets the system and brands what exists, and later screen tickets adopt it.

## 2. Business objective
Give the invite-only platform a consistent, original and credible identity (AfrikaFX) so users recognise the real site and read its risk and data states without ambiguity, without changing any behaviour, API, risk control or security control.

## 3. Brand facts given by the owner (10 Dec 2026, design direction)
- **Name:** AfrikaFX. **Taglines:** "Trade with clarity. Built with discipline." (primary); "Intelligent trading. Disciplined execution." (secondary).
- **Positioning:** automated trading technology with disciplined execution and strong risk controls. Not a broker, exchange or adviser; no claims of profit, returns, regulation or performance.
- **Logo direction:** original geometric "A" monogram with a subtle movement or network cue, navy and gold, plus a wordmark. Avoid Bitcoin symbols, candlestick logos, continent outlines, flags, emblems, heavy gradients, illustrations and resemblance to existing institutions.
- **Palette, type, UI, risk-state, chart, component, responsive, accessibility and governance rules:** sections 3 to 15 of the owner's message, applied in section 5 below.

## 4. Conflicts with existing decisions and open points (owner to answer)
| # | Conflict or gap | Recommendation |
|---|---|---|
| C1 | **"FX" in the name.** "FX" usually means foreign exchange, which is regulated separately in Kenya and elsewhere. The platform is crypto spot only. Links to O22 (legal opinion, not approved) | Use the name internally now. Before any non-owner user sees it, get the legal view under O22 and a trademark search. The spec makes no regulatory claim |
| C2 | **Proposed colours fail contrast as text.** Measured with the WCAG formula: on white, gold #D6A84B 2.20:1, positive #20A88A 2.99:1, negative #D9534F 3.96:1, info #3985C6 3.93:1, muted #8A99A8 2.92:1 (all below 4.5:1). On navy #101D2B: negative 4.30:1 and info 4.34:1; on #1B2B3A, negative 3.65:1 | Keep the owner's hex values for fills, icons, chart marks and large text. Add text variants (section 5.2) that pass. Owner approves the variants |
| C3 | **"Negative #D9534F" covers losses, warnings and errors.** A warning would look like a loss, and the brand gold is close to the usual warning amber | A separate **warning** token, distinct from the gold, always with an icon and a word. Gold is never a status colour |
| C4 | **Status label "PROTECTED"** can read as a guarantee. The constitution says never present a limit as a guarantee | Show PROTECTED only when the backend confirms exchange-side stops, with the tooltip "Exchange-side stops confirmed. Not a guarantee against loss." Until that field exists (S4-11, S4-10), the state shows UNVERIFIED. The owner may prefer "STOPS CONFIRMED" |
| C5 | **Environment indicator** (Development / Binance Spot Testnet / Paper trading): the API serves no trading-environment field (`settings.env` is local, test or production and is not exposed) | A small backend ticket outside branding adds a read-only `trading_environment` to `/api/v1/auth/context` or `/api/v1/health`. Until then the indicator shows "ENVIRONMENT UNVERIFIED", never a guess. "Paper trading" uses A40's "SIMULATED (dry-run)" wording, so only one term is used |
| C6 | **"Delayed" data label** (brief section 8) is not in A40's set (`live`, `testnet`, `simulated`, `unavailable`); TD-13 maps any unknown label to unavailable | Do not add it in branding. Staleness is already shown as STALE DATA with the time. A new label needs an API change and a decision |
| C7 | **Dashboard sections C, E, F and G** need data the API does not serve (equity, drawdown, daily P&L, exposure, strategy status, recent orders, alerts, audit events, notifications) | Brand the layout slots and show each missing value as "UNAVAILABLE: not provided by the service yet". No placeholder figures. The reads come in S4-xx, S6-04 and later tickets |
| C8 | **Logo artwork.** The owner has not supplied files; the brief asks for original artwork | S2-15a: Claude Code drafts original SVGs from the construction rules in section 5.1, as a proposal. The owner approves them visually before any other sub-ticket uses them. Nothing is final until approved |
| C9 | **Public repository.** Logo and font files committed here can be copied by anyone | Accept, and protect the name and mark by trademark rather than secrecy (owner's choice). Inter and Space Grotesk are under the SIL Open Font License 1.1, which permits self-hosting; the licence text is committed with them |
| C10 | **Fonts and the CSP.** `font-src 'self'` forbids Google Fonts' CDN, and `next/font/google` downloads at build time (CI network dependency) | Vendor the WOFF2 files under `web/src/app/fonts/` and load them with `next/font/local` (part of Next, no new npm dependency). Record them in `docs/tooling-inventory.md` and `web/NOTICE`; the owner approves them as third-party assets |
| C11 | **Chart CSP (A51).** Lightweight Charts injects one fixed stylesheet whose hash is allowed; its attribution logo must stay (licence) | Theme the chart only through its JavaScript options. Do not hide or restyle the attribution. The hash test stays green; no new CSP source |
| C12 | **Authenticator and passkey labels.** Changing the TOTP issuer and WebAuthn RP name is auth code (critical). Existing TOTP entries keep the old label until re-enrolled. The RP **ID** must not change | Separate, optional sub-ticket S2-15g: critical, owner's individual "merge N" |
| C13 | **Accessibility tooling.** An automated axe scan needs `@axe-core/playwright` (a new dependency) | Without approval: contrast unit test plus keyboard and ARIA e2e checks. With approval: add axe in S2-15f |
| C14 | **#170 is held.** Theming the Overview before it merges would invalidate the owner's screenshot review | S2-15d and S2-15e start only after #170 merges |

## 5. Visual design specification
### 5.1 Logo construction (for the S2-15a drafts)
- **Monogram:** an "A" built from two straight strokes meeting at an apex on a 24-unit square grid, stroke weight 3 units. The crossbar is replaced by a short rising line segment that ends in a small node (a 3-unit dot), suggesting movement and a connected system. No candlestick, coin, continent or flag forms.
- **Colours:** strokes navy #101D2B and node gold #D6A84B on light; strokes near-white #E8EDF2 and node gold on dark; single-colour versions in navy, white and black.
- **Wordmark:** "AfrikaFX" in Space Grotesk Medium (500), tracking 0; "FX" in the same weight and colour (no colour split, to avoid a forex-badge look).
- **Lockups:** horizontal (mark left, wordmark right, gap 0.5 × mark height) and stacked (mark above, centred). Clear space: twice the node diameter on every side. Minimum size: mark 16 px, horizontal lockup 96 px wide.
- **Variations:** (1) horizontal, (2) stacked, (3) monogram, (4) white for dark backgrounds, (5) dark for light backgrounds, (6) single colour, (7) favicon/app icon (monogram on a navy rounded square; the node may be dropped below 24 px if illegible).
- **Formats:** SVG (hand-written, `viewBox` set, no embedded raster, no `<script>`, no external references) and PNG exports with transparent background (icons on navy).

### 5.2 Colour tokens
| Token | Light | Dark | Use |
|---|---|---|---|
| `--brand-primary` | #101D2B | #101D2B | Navy: header, primary buttons (light), dark background |
| `--brand-secondary` | #1B2B3A | #1B2B3A | Panels in dark; secondary surfaces |
| `--brand-accent` | #D6A84B | #D6A84B | Gold: logo node, selected-tab underline, focus ring on dark. Never body text on light, never a status |
| `--bg` | #F4F6F8 | #101D2B | Page background |
| `--surface` | #FFFFFF | #1B2B3A | Cards |
| `--fg` | #101D2B (15.7:1 on bg) | #E8EDF2 (14.5:1) | Primary text |
| `--fg-muted` | #5E6B78 (5.0:1) *proposed* | #9FB0C0 (7.7:1; 6.5:1 on surface) *proposed* | Secondary text (replaces #8A99A8 for text) |
| `--line` | #D9DEE4 | #2A3A4A | Borders, grid |
| `--positive` (fill) | #20A88A | #20A88A | Up candles, success icons |
| `--positive-text` | #167A64 (4.8:1 on bg) *proposed* | #2BBF9D (7.3:1) *proposed* | Gains as text |
| `--negative` (fill) | #D9534F | #D9534F | Down candles, error icons |
| `--negative-text` | #B83A36 (5.2:1) *proposed* | #EC7A76 (6.2:1; 5.2:1 on surface) *proposed* | Losses and errors as text |
| `--info` (fill) | #3985C6 | #3985C6 | Info icons, chart crosshair |
| `--info-text` | #2A6DA8 (5.0:1) *proposed* | #66A8DE (6.7:1) *proposed* | Links, info text |
| `--warning` | text #8A6418 (5.0:1) on #FFF4DB *proposed* | text #F0C36A on #2E2614 *proposed* | Warnings, STALE DATA |
| `--focus` | #2A6DA8, 2 px outline, 2 px offset | #D6A84B, 2 px outline | Visible focus on every control |

Ratios use the WCAG 2.x relative-luminance formula against `--bg` unless stated. "Proposed" values are new and need the owner's approval (C2, C3); S2-15b's contrast test re-measures every pair, including the warning pair.

### 5.3 Typography
- **Inter** (400, 500, 600) for the interface; **Space Grotesk** (500, 600) for page titles, the wordmark and brand-led headings only.
- `font-variant-numeric: tabular-nums` on every price, quantity, percentage and table number; numbers right-aligned in tables.
- Scale (rem at 16 px): page title 1.75 (Space Grotesk 600); section heading 1.25 (Space Grotesk 500); card heading 1.0 (Inter 600); body 1.0 (Inter 400); label 0.875 (Inter 500); table 0.875; large financial figure 1.5 (Inter 600, tabular); tooltip and supporting text 0.75 (Inter 400, never below 12 px). Line height 1.5 for body, 1.25 for headings.
- Fallback stack: `Inter, system-ui, -apple-system, "Segoe UI", sans-serif`.

### 5.4 Layout, components and states
- **Spacing:** 4 px base (4, 8, 12, 16, 24, 32, 48). **Radii:** 4 (inputs, badges), 8 (cards, buttons), 12 (modals). **Shadows:** one card shadow in light (`0 1px 2px rgb(16 29 43 / 8%)`); none in dark (borders instead).
- **Breakpoints:** phone < 640 px, tablet 640 to 1023, laptop 1024 to 1439, desktop ≥ 1440 (primary target). No horizontal page overflow; tables become stacked rows below 640 px.
- **Components** (CSS classes plus small React components, no library): Button (primary navy, secondary outline, danger), Input, Select, Card, MetricCard, Table, Tabs, Badge, StatusIndicator, Alert, Tooltip (keyboard-reachable), Modal (native `<dialog>`), ChartPanel, EmptyState, Skeleton (CSS only, respects `prefers-reduced-motion`), ErrorMessage. States: hover, focus-visible, active and disabled (never colour-only: also `aria-disabled` and cursor).
- **Top bar:** logo, environment indicator (C5), system status from `/api/v1/ready`, notifications slot (shows unavailable until an API exists, C7), account menu (the existing switcher and sign-out).

### 5.5 Status and risk design (brief section 7)
- **Status labels:** each a badge with an icon, a word and an accessible name, never colour alone: PROTECTED (C4), WARNING, HALTED, UNVERIFIED, STALE DATA, REQUIRES OWNER ACTION. The data-source labels LIVE, TESTNET, SIMULATED and UNAVAILABLE stay exactly as A40 and TD-13 define them, in their own neutral style, so they cannot be mistaken for risk states.
- **Halted:** a full-width banner above all content on every page (not only the Overview), with a stop icon, a red-tint background and navy text, `role="alert"`, the text "Trading halted. New entries are disabled.", the backend `reason`, `level` and `set_at` (in UTC) when present, and "Protective exits: UNVERIFIED" until the backend reports confirmation. It never collapses on phones.
- **Unknown halt state:** the banner shows "Halt state UNVERIFIED" in the warning style. The UI never says "not halted" unless the backend says so.
- **No frontend control** clears or bypasses a halt; this epic adds no buttons for the step-up-protected halt endpoints.

### 5.6 Charts
Keep Lightweight Charts 5.3.0. Set through options only: up candles `--positive`, down `--negative` (wicks the same), grid `--line`, crosshair `--info`, axis text `--fg-muted`, price-label background `--brand-secondary` (dark) or `--surface` (light), volume at 40% opacity of the candle colour. A source label and an "as of" time sit above each chart. The library's attribution stays visible.

## 6. Scope
**In:** sub-tickets S2-15a to S2-15g below: branding of the existing screens (login, logout, shell, and the Overview after #170), shared tokens and components, brand guidelines, assets and screenshots.

**Out:** any change to trading logic, strategies, order paths, risk calculations or limits (0.5% / 2% / 10%), halt semantics, or authentication and authorisation logic (S2-15g changes display labels only); API contracts (C5 and C7 are separate backend tickets); new data labels (C6); new chart or UI libraries; a marketing site; renaming the repository, packages, Python modules or Docker images; screens that do not exist yet (they adopt the system in their own tickets: S2-05b, S2-13b, S2-14b, S3-11, S4-xx, S6-04, S6-05).

## 7. Task breakdown (one PR each, in this order)
| Sub-ticket | Content | Critical? | Depends on |
|---|---|---|---|
| **S2-15a** Brand assets and guidelines | Draft logo set (section 5.1) as SVG and PNG; favicon and icons; `docs/brand/BRAND_GUIDELINES.md` (logo use, clear space, misuse examples, colours, type, voice, claims to avoid). **The owner approves the artwork in this PR before S2-15c uses it** | No | Spec approved |
| **S2-15b** Tokens and typography | Token file, vendored Inter and Space Grotesk WOFF2 with OFL, `next/font/local`, tabular numerals, contrast unit test, tooling-inventory and NOTICE entries | No (the fonts need the owner's approval as third-party assets) | Spec approved |
| **S2-15c** Shell and auth screens | `web/src/lib/brand.ts`; header with logo; environment indicator showing UNVERIFIED (C5); login and logout pages; page titles; favicon via `app/icon.svg` and `app/apple-icon.png`; OpenAPI title | No | S2-15a approved, S2-15b |
| **S2-15d** Status and halt components | `StatusBadge`, `SourceBadge`, global halt banner per section 5.5, unit tests for every state including unknown | No (display only; the reviewer checks that no logic changed) | S2-15b, #170 merged |
| **S2-15e** Overview and chart theming | Metric cards, price tiles, chart options, responsive layout, missing values as UNAVAILABLE (C7) | No | S2-15c, S2-15d, #170 merged |
| **S2-15f** Accessibility and screenshots | Keyboard and focus e2e, ARIA status checks, the screenshots in section 10, axe only if approved (C13) | No | S2-15e, S2-11 (#181) merged |
| S2-15g *(optional)* Authenticator labels | TOTP issuer and WebAuthn RP name become "AfrikaFX" via settings; RP ID unchanged | **Yes** (auth) | Owner decision C12 |

Backend prerequisites raised by this spec (separate tickets, not branding): the trading-environment field (C5); equity, drawdown, daily P&L and exposure reads; notifications and alerts; audit-event reads; protective-exit confirmation (S4-11).

## 8. Proposed file and asset structure (no duplicate asset folders)
```
web/public/brand/                  # new; Next's standard static folder (none exists today)
  afrikafx-horizontal.svg  afrikafx-horizontal-white.svg  afrikafx-horizontal-dark.svg
  afrikafx-stacked.svg  afrikafx-monogram.svg  afrikafx-mono.svg
  afrikafx-icon-192.png  afrikafx-icon-512.png  afrikafx-icon-maskable-512.png
web/src/app/icon.svg               # favicon (Next metadata file convention)
web/src/app/apple-icon.png         # 180 px
web/src/app/fonts/                 # Inter-*.woff2, SpaceGrotesk-*.woff2, OFL.txt
web/src/app/tokens.css             # design tokens (imported by globals.css)
web/src/lib/brand.ts               # name, short name, taglines, title format
web/src/components/                # StatusBadge, SourceBadge, HaltBanner (moved), MetricCard, ...
docs/brand/BRAND_GUIDELINES.md     # usage rules; links to the asset files
```
Files likely changed (hypotheses until each sub-ticket is refined): `web/src/app/layout.tsx`, `web/src/app/login/page.tsx`, `web/src/app/logout/page.tsx`, `web/src/features/shell/Shell.tsx`, `web/src/app/globals.css`, `web/src/features/overview/*` (after #170), `web/NOTICE`, `docs/tooling-inventory.md`, `api/src/tradeapi/app.py`, `api/openapi.json`, `README.md`.

## 9. Security and technical constraints
CSP unchanged (no new source, no `unsafe-inline`, and no inline `style` attributes in server-rendered markup); no new npm or Python package (the fonts are vendored assets, C10); a test checks the SVGs for scripts and external references; no secret or account data in assets or screenshots; screenshots use the throwaway local test user and SIMULATED fixtures only. The frontend displays backend state and is never the source of truth for risk, trading or security.

## 10. Acceptance criteria and test plan
**Acceptance criteria** (the owner's section 15, made checkable):
1. All seven logo variations and the icons exist, are original, and the owner approved them in S2-15a.
2. `docs/brand/BRAND_GUIDELINES.md` documents the logo, colours (with measured ratios), typography and voice, including the claims the product must not make.
3. No literal "Trading platform" remains in web output; the name comes from `brand.ts` (test).
4. Every colour pair used for text passes WCAG 2.2 AA (4.5:1 normal text, 3:1 large text and UI parts) in both themes (unit test over the token table).
5. Every price, quantity and percentage uses tabular numerals and the existing Decimal-string formatting (`lib/money.ts`).
6. The environment indicator never shows a value the backend did not provide (test: no field means "ENVIRONMENT UNVERIFIED").
7. Halted, unknown and not-halted states render as section 5.5 on every page and breakpoint, with `role="alert"` when halted or unknown (tests).
8. Source labels are unchanged in wording and logic (the TD-13 tests pass untouched).
9. The chart renders with the new palette; `chart-csp.test.ts` passes unchanged; the attribution is visible.
10. No horizontal overflow at 360, 768, 1280 and 1440 px (e2e).
11. Every control is reachable by keyboard with a visible focus indicator (e2e).
12. No backend behaviour, API schema (except the OpenAPI title string) or risk file changes (reviewer's diff check).
13. All CI checks green; screenshots attached.

**Tests:** Vitest unit tests (brand constants, contrast table, badge and banner states, SVG safety); the existing Overview, money, proxy and CSP tests unchanged and green; Playwright after S2-11: login, Overview and halted state at 360, 768, 1280 and 1440 px in light and dark, keyboard tab order, no overflow. Commands: `pnpm --filter web lint`, `pnpm --filter web typecheck`, `pnpm --filter web test`, `pnpm --filter web build`, the e2e job and the standard security jobs (exact script names confirmed against `web/package.json` at refinement).

**Required screenshots** (S2-15f; throwaway local user, SIMULATED fixtures): login (light, dark, phone); Overview on desktop and phone (light, dark); halted state with reason and time; halt UNVERIFIED state; a stale price tile; UNAVAILABLE metric cards; the focus ring on a button.

## 11. Implementation sequence
1. The owner reviews this spec and answers C1 to C14 (at least C2, C3, C4, C5, C10 and C12).
2. Claude Web refines S2-15a and S2-15b; they can run in parallel on the frontend track (A59).
3. The owner approves the artwork in S2-15a's PR, then gives "merge N".
4. S2-15c. Then, once #170 has merged, S2-15d and S2-15e (stacked if needed; at most three unmerged per track under A59).
5. S2-15f after S2-11 (#181) merges. S2-15g only if the owner chooses it.
6. Every PR: a dedicated branch, tests, lint, types and security scans, a draft PR, Claude Web's review, corrections, and the owner's explicit merge authorisation (a bulk "merge N, N" is allowed for these non-critical PRs under A59; S2-15g individually).

## 12. Dependencies and risks
| Risk | Mitigation |
|---|---|
| The name is challenged or misleading (C1) | Legal view and trademark search before other users see it; `brand.ts` makes a rename a one-file change |
| The logo resembles an existing mark | Simple original construction; the owner's visual review and a reverse-image check before publication |
| A brand colour weakens status reading | Status and source labels have fixed styles with words and icons; tests |
| CSP regression from fonts or inline styles | `next/font/local`; the CSP test unchanged |
| Screens built later ignore the system | Add "uses the S2-15 tokens and components" to the ticket standard for frontend tickets |
| The visual review is invalidated by later changes | S2-15d and S2-15e wait for #170 |

## 13. Documentation and register updates
`docs/brand/BRAND_GUIDELINES.md`, `README.md` (product name), `docs/progress-register.md`, `docs/tooling-inventory.md` (fonts), `web/NOTICE` (font licences), and a decision-register entry recording the owner's brand direction and the answers to section 4.

## 14. Definition of done
The global definition in docs/quality/DEFINITION_OF_DONE.md, every acceptance criterion above with evidence, and the owner's sign-off on the S2-15a artwork and the S2-15f screenshots.

## 15. Rollback
Each sub-ticket is its own PR and reverts on its own; `brand.ts` and the tokens fall back to the previous name and colours.
