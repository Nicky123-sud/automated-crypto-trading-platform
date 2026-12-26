# [S2-15] AfrikaFX brand identity and design system for the dashboard

| Field | Value |
|---|---|
| ID | S2-15 (epic), split into S2-15a to S2-15g below |
| Phase | 2: Backend and owner dashboard (frontend track, A59) |
| State | **SPEC, updated 25 Dec 2026 for A74. Earlier state: owner decisions: C2 to C5 (10 Dec 2026, 14:50 UTC); C1, C9, C10 and the C5 refinement (10 Dec 2026, 18:47 UTC). Asset commits (S2-15a, S2-15b) are DEFERRED: the repository stays public (owner, 18:48 UTC: "not right now" to making it private), so no logo or font file is committed until the repository is private or the owner separately approves public assets.** (The owner approved it on 15 Dec 2026, D3.) Not READY and not authorised for implementation: the owner's separate approval is needed before Claude Code starts. Then Claude Web refines each sub-ticket and marks it READY |
| GitHub | #276 (epic); sub-tickets #278 to #289 |
| Labels | `priority:medium`, `type:feature`, `area:frontend` |
| Depends on | S2-16a (authoritative environment read, new backend ticket) before the environment indicator in S2-15d. S2-09 (DONE, PR #160). S2-10 (#44, PR #170, held for the owner's screenshot review): every sub-ticket that touches the Overview lands after #170 merges. S2-11 (#181, held) for the Playwright screenshot job |
| Requirements | Owner's brand direction, 10 Dec 2026 (16 sections, project thread): approves the design direction, not implementation or merge. Owner's decisions on C2 to C5, 10 Dec 2026, 14:50 UTC, and on C1, C9, C10 and C5 (refined), 10 Dec 2026, 18:47 UTC (section 4). These approve documentation and design only, not implementation or merge. A40 (every value labelled live, testnet, simulated or unavailable). A51 (chart stylesheet hash in the CSP). WCAG 2.2 AA |

> **Updated by the owner's decisions of 15 Dec 2026 (decision register A74; S2-15h, #278).** The current references are [BRAND_GUIDELINES.md](../../../brand/BRAND_GUIDELINES.md) (name, logo, wording), [DESIGN_SYSTEM.md](../../../brand/DESIGN_SYSTEM.md) (colours, type, status words, components, screens) and [ASSET_REGISTER.md](../../../brand/ASSET_REGISTER.md). Where this spec differs, they win. In short:
> - **Logo:** Concept 2 (Africa symbol with gold, gold and teal bars, "Afrika" navy and "FX" teal) replaces the "A" monogram of section 5.1 and the "avoid continent outlines" line of section 3. The continent appears in the logo only, never as decoration.
> - **Colours:** the 15 Dec palette replaces section 5.2. Dark is the default theme.
> - **Files:** the original logo files and the Inter and Space Grotesk font files may now be committed to the public repository, so the deferral in C9 no longer applies to them.
> - **Sub-tickets:** the published issues #278 to #289 replace the table in section 7.
> - **Unchanged:** C1 (no public marketing use before trademark and legal clearance), C4, C5, C6, C7, C11 and the acceptance criteria in section 10, read with the new logo family and palette.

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
- **Logo direction (superseded on 15 Dec 2026 by Concept 2):** original geometric "A" monogram with a subtle movement or network cue, navy and gold, plus a wordmark. Avoid Bitcoin symbols, candlestick logos, continent outlines, flags, emblems, heavy gradients, illustrations and resemblance to existing institutions.
- **Palette, type, UI, risk-state, chart, component, responsive, accessibility and governance rules:** sections 3 to 15 of the owner's message, applied in section 5 below.

## 4. Conflicts with existing decisions: resolutions
Status key: **Decided** (owner's decision), **Resolved** (handled as recommended within existing decisions; no owner action), **Owner** (still needs the owner).

| # | Conflict or gap | Status and resolution |
|---|---|---|
| C1 | **"FX" in the name.** "FX" usually means foreign exchange, which is regulated separately in Kenya and elsewhere. The platform is crypto spot only. Links to O22 (legal opinion, not approved) | **Decided (owner, 18:47 UTC): provisional internal project name.** AfrikaFX is not legally or commercially cleared. **Pre-launch requirement** (before public launch or commercial use): official trademark search through Kenya's KIPI; WIPO international trademark database check; relevant fintech and financial-software trademark classes; company-name, domain and existing-brand conflicts; legal review. Until all are done, no document, page or asset may claim that AfrikaFX is registered, trademark-cleared or legally available, and no ™/® mark is used |
| C2 | *(10 Dec palette, replaced on 15 Dec by D2; the rule on readable text variants stays.)* **Proposed colours fail contrast as text.** Measured with the WCAG formula: on white, gold #D6A84B 2.20:1, positive #20A88A 2.99:1, negative #D9534F 3.96:1, info #3985C6 3.93:1, muted #8A99A8 2.92:1 (all below 4.5:1). On navy #101D2B: negative 4.30:1 and info 4.34:1; on #1B2B3A, negative 3.65:1 | **Decided (owner, C2 approved).** The palette is kept. Original colours for decorative fills, icons beside a text label, decorative borders and accents; darker text variants (section 5.2) for all foreground text, meaningful chart labels and interactive states. Every text pair meets WCAG 2.2 AA (4.5:1; 3:1 for large text and for UI component boundaries and focus indicators, WCAG 1.4.11) |
| C3 | **"Negative #D9534F" covers losses, warnings and errors.** A warning would look like a loss, and the brand gold is close to the usual warning amber | **Decided (owner, C3 approved).** A separate amber warning colour. Red: errors, losses, critical failures, dangerous conditions. Amber: warnings, caution, approaching limits. Teal: positive information only where justified. Blue: neutral information. Gold is never a status colour. Every status has a text label and an icon. **Changed by D2 (15 Dec 2026):** the owner's warning colour #E5AD35 is the same value as brand gold, so a warning is told apart by its icon, word and tinted background, never by colour |
| C4 | **Status label "PROTECTED"** can read as a guarantee. The constitution says never present a limit as a guarantee | **Decided (owner, C4 approved with modification).** No standalone PROTECTED label. STOPS CONFIRMED only when the backend has verified the required exchange-side stops, with the backend's timestamp and the note "Not a guarantee against loss"; UNVERIFIED when unknown, missing or unconfirmable; STALE DATA; WARNING; HALTED. The frontend never declares protection itself or infers it from an order request. Until the backend serves stop verification (S4-11, S4-10), the state is always UNVERIFIED |
| C5 | **Environment indicator** (Development / Binance Spot Testnet / Paper trading): the API serves no trading-environment field (`settings.env` is the deployment level local, test or production and is not exposed) | **Decided (owner, 14:50 UTC; refined 18:47 UTC).** New backend ticket [S2-16](S2-16-trading-environment-source.md) comes first: the backend is the authoritative, server-side-verified source of mode (development, Binance Spot Testnet, paper). ENVIRONMENT UNVERIFIED blocks every **exposure-increasing** action (new entries and order placement, increases to existing exposure, strategy actions that start additional risk) and **never blocks safe risk-reducing actions** (closing or reducing positions, cancelling unwanted or stale entry orders where safe, emergency risk reduction, protective actions on existing positions). Confirmed protective stops are never cancelled automatically, and no cancellation is treated as safe without checking the order's state and its effect on existing protection. The backend enforces this and audits every action; the frontend never bypasses it and never infers the environment from a URL, browser setting or selected label. The indicator is built in S2-15d only after S2-16a merges. "Paper trading" data keeps A40's SIMULATED label |
| C6 | **"Delayed" data label** (brief section 8) is not in A40's set (`live`, `testnet`, `simulated`, `unavailable`); TD-13 maps any unknown label to unavailable | **Resolved.** No "delayed" label in branding; staleness is shown as STALE DATA with its time. A new label would need an API change and a decision |
| C7 | **Dashboard sections C, E, F and G** need data the API does not serve (equity, drawdown, daily P&L, exposure, strategy status, recent orders, alerts, audit events, notifications) | **Resolved.** Layout slots are branded and each missing value shows "UNAVAILABLE: not provided by the service yet". No placeholder figures. The reads come in later backend tickets (section 7) |
| C8 | **Logo artwork.** The owner has not supplied files; the brief asks for original artwork | **Resolved (process).** S2-15a drafts original SVGs from section 5.1 as a proposal; the owner approves the artwork in that PR before any other sub-ticket uses it |
| C9 | **Public repository.** Logo and font files committed here can be copied by anyone | **Superseded for the original logo and the two OFL font families (D3, owner, 15 Dec 2026, 15:14 UTC): they may be committed here, each with an asset-register row. Any other asset still needs the owner's approval.** Earlier text: **Decided with restrictions (owner, 18:47 UTC); asset files DEFERRED while the repository is public.** Original logo assets and properly licensed font files are committed to the repository and served locally (no external CDN); not published externally without separate owner approval; source, version, licence and required attribution recorded (`docs/brand/ASSET_REGISTER.md`); no third-party logos or assets without permission. **Conflict:** the owner's decision assumes "the existing private GitHub repository", but the repository is **public** (A24, verified 10 Dec 2026: GitHub reports `visibility: public`). Committing the files would publish them, which the decision forbids. Raised with the owner, who answered "not right now" to making it private (10 Dec 2026, 18:48 UTC). **Deferred:** S2-15a and S2-15b commit no logo or font file until the repository is private (a change to A24) or the owner separately approves public assets. Work that commits no asset (tokens, components, `brand.ts`, guidelines text) is not blocked by this |
| C10 | **Fonts and the CSP.** `font-src 'self'` forbids Google Fonts' CDN, and `next/font/google` downloads at build time (CI network dependency) | **Decided (owner, 18:47 UTC).** Inter (body and application UI) and Space Grotesk (headings and display), from their original releases under the SIL Open Font License 1.1, vendored as WOFF2 under `web/src/app/fonts/` with `OFL.txt`, loaded with `next/font/local` (no new npm dependency). Versions, source URLs and licences recorded in `docs/brand/ASSET_REGISTER.md`, `docs/tooling-inventory.md` and `web/NOTICE`. Commit deferred under C9 while the repository is public |
| C11 | **Chart CSP (A51).** Lightweight Charts injects one fixed stylesheet whose hash is allowed; its attribution logo must stay (licence) | **Resolved.** The chart is themed only through Lightweight Charts' JavaScript options; the attribution stays; `chart-csp.test.ts` stays green; no new CSP source |
| C12 | **Authenticator and passkey labels.** Changing the TOTP issuer and WebAuthn RP name is auth code (critical). Existing TOTP entries keep the old label until re-enrolled. The RP **ID** must not change | **Owner (optional).** Whether S2-15g renames the TOTP issuer and WebAuthn RP name (auth, critical; RP ID unchanged; existing TOTP entries keep the old label until re-enrolled). Default if not chosen: not done |
| C13 | **Accessibility tooling.** An automated axe scan needs `@axe-core/playwright` (a new dependency) | **Owner (optional).** Whether to add `@axe-core/playwright` (new dependency) for automated accessibility scans. Default if not chosen: contrast unit test plus keyboard and ARIA e2e checks only |
| C14 | **#170 is held.** Theming the Overview before it merges would invalidate the owner's screenshot review | **Resolved.** S2-15d and S2-15e start only after #170 merges |

## 5. Visual design specification
### 5.1 Logo construction (superseded: kept as a record)
The current construction is in [BRAND_GUIDELINES.md](../../../brand/BRAND_GUIDELINES.md), sections 2 to 4.

- **Monogram:** an "A" built from two straight strokes meeting at an apex on a 24-unit square grid, stroke weight 3 units. The crossbar is replaced by a short rising line segment that ends in a small node (a 3-unit dot), suggesting movement and a connected system. No candlestick, coin, continent or flag forms.
- **Colours:** strokes navy #101D2B and node gold #D6A84B on light; strokes near-white #E8EDF2 and node gold on dark; single-colour versions in navy, white and black.
- **Wordmark:** "AfrikaFX" in Space Grotesk Medium (500), tracking 0; "FX" in the same weight and colour (no colour split, to avoid a forex-badge look).
- **Lockups:** horizontal (mark left, wordmark right, gap 0.5 × mark height) and stacked (mark above, centred). Clear space: twice the node diameter on every side. Minimum size: mark 16 px, horizontal lockup 96 px wide.
- **Variations:** (1) horizontal, (2) stacked, (3) monogram, (4) white for dark backgrounds, (5) dark for light backgrounds, (6) single colour, (7) favicon/app icon (monogram on a navy rounded square; the node may be dropped below 24 px if illegible).
- **Formats:** SVG (hand-written, `viewBox` set, no embedded raster, no `<script>`, no external references) and PNG exports with transparent background (icons on navy).

### 5.2 Colour tokens (superseded: kept as a record)
The current values are in [DESIGN_SYSTEM.md](../../../brand/DESIGN_SYSTEM.md), sections 2 to 5 and 8.

Brand colours (owner, kept as given): navy #101D2B, secondary navy #1B2B3A, gold #D6A84B, positive teal #20A88A, negative red #D9534F, information blue #3985C6, muted grey #8A99A8. They are used for decorative fills, icons that sit beside a text label, decorative borders and accents. **All foreground text, meaningful chart labels and interactive-state indicators use the text or UI variants below**, which pass WCAG 2.2 AA.

| Token | Light | Dark | Use |
|---|---|---|---|
| `--brand-primary` | #101D2B | #101D2B | Navy: header, primary buttons (white text 17.0:1), dark background |
| `--brand-secondary` | #1B2B3A | #1B2B3A | Panels in dark; secondary surfaces |
| `--brand-accent` | #D6A84B | #D6A84B | Gold: logo node, selected-tab underline, focus ring on dark (7.8:1 on navy). Never text on light (2.2:1), never a status |
| `--bg` | #F4F6F8 | #101D2B | Page background |
| `--surface` | #FFFFFF | #1B2B3A | Cards |
| `--fg` | #101D2B (15.7:1 on bg) | #E8EDF2 (14.5:1) | Primary text |
| `--fg-muted` | #5E6B78 (5.0:1 on bg) | #9FB0C0 (7.7:1; 6.5:1 on surface) | Secondary text, chart axis and price-scale labels (brand muted #8A99A8 stays for decorative dividers and icons) |
| `--line` | #D9DEE4 | #2A3A4A | Decorative borders and chart grid (not required to meet 3:1) |
| `--line-strong` | #6B7A89 (4.1:1 on bg) | #8A99A8 (5.8:1 on bg; 5.0:1 on surface) | Boundaries of inputs, selects, checkboxes and outline buttons (WCAG 1.4.11, 3:1) |
| `--positive` (fill) | #20A88A | #20A88A | Up-candle bodies, decorative success marks |
| `--positive-text` | #167A64 (4.8:1 on bg) | #2BBF9D (7.3:1) | Gains as text; up-candle borders and wicks on light (so the mark reaches 3:1) |
| `--negative` (fill) | #D9534F | #D9534F | Down-candle bodies, decorative error marks |
| `--negative-text` | #B83A36 (5.2:1) | #EC7A76 (6.2:1; 5.2:1 on surface) | Errors, losses, critical failures, dangerous conditions as text; danger buttons |
| `--warning` (fill) | #E8912D | #E8912D | Amber: warning icons beside a label, approaching-limit bars |
| `--warning-text` | #8F5400 (5.6:1 on bg; 5.6:1 on #FFF4E0) | #F2A541 (8.3:1; 7.0:1 on surface) | Warnings, caution, approaching limits, STALE DATA, UNVERIFIED |
| `--warning-tint` | #FFF4E0 | #2E2210 | Warning badge and banner background |
| `--danger-tint` | #FBE7E6 (navy text 14.3:1) | #3A1A1A | Halt banner background |
| `--info` (fill) | #3985C6 | #3985C6 | Neutral info icons, chart crosshair |
| `--info-text` | #2A6DA8 (5.0:1) | #66A8DE (6.7:1) | Links, neutral information text |
| `--focus` | #2A6DA8, 2 px outline, 2 px offset (5.0:1) | #D6A84B, 2 px outline (7.8:1) | Visible focus on every control |

**Meaning of colour (C3):** red = errors, losses, critical failures, dangerous conditions; amber = warnings, caution, approaching limits; teal = positive information only where justified (for example a gain), never "safe"; blue = neutral information; gold = brand accent only. Colour is never the only signal: every status has a text label and an icon.

Ratios use the WCAG 2.x relative-luminance formula against `--bg` unless stated (computed 10 Dec 2026). The exact variant values are Claude Code's proposal within the owner's C2 decision; S2-15b's contrast test re-measures every pair in both themes and fails the build below the thresholds, and a value may be adjusted only to pass that test.

### 5.3 Typography (superseded: see DESIGN_SYSTEM.md, section 6)
- **Inter** (400, 500, 600) for the interface; **Space Grotesk** (500, 600) for page titles, the wordmark and brand-led headings only.
- `font-variant-numeric: tabular-nums` on every price, quantity, percentage and table number; numbers right-aligned in tables.
- Scale (rem at 16 px): page title 1.75 (Space Grotesk 600); section heading 1.25 (Space Grotesk 500); card heading 1.0 (Inter 600); body 1.0 (Inter 400); label 0.875 (Inter 500); table 0.875; large financial figure 1.5 (Inter 600, tabular); tooltip and supporting text 0.75 (Inter 400, never below 12 px). Line height 1.5 for body, 1.25 for headings.
- Fallback stack: `Inter, system-ui, -apple-system, "Segoe UI", sans-serif`.

### 5.4 Layout, components and states
Where these differ from [DESIGN_SYSTEM.md](../../../brand/DESIGN_SYSTEM.md) (radii, breakpoints, component list), that document wins.

- **Spacing:** 4 px base (4, 8, 12, 16, 24, 32, 48). **Radii:** 4 (inputs, badges), 8 (cards, buttons), 12 (modals). **Shadows:** one card shadow in light (`0 1px 2px rgb(16 29 43 / 8%)`); none in dark (borders instead).
- **Breakpoints:** phone < 640 px, tablet 640 to 1023, laptop 1024 to 1439, desktop ≥ 1440 (primary target). No horizontal page overflow; tables become stacked rows below 640 px.
- **Components** (CSS classes plus small React components, no library): Button (primary navy, secondary outline, danger), Input, Select, Card, MetricCard, Table, Tabs, Badge, StatusIndicator, Alert, Tooltip (keyboard-reachable), Modal (native `<dialog>`), ChartPanel, EmptyState, Skeleton (CSS only, respects `prefers-reduced-motion`), ErrorMessage. States: hover, focus-visible, active and disabled (never colour-only: also `aria-disabled` and cursor).
- **Top bar:** logo, environment indicator from `GET /api/v1/environment` (S2-16a; shows ENVIRONMENT UNVERIFIED for `unverified`, an error, a timeout or a missing answer), system status from `/api/v1/ready`, notifications slot (shows unavailable until an API exists, C7), account menu (the existing switcher and sign-out).

### 5.5 Status and risk design (brief section 7; C4 decided)
- **Risk and protection labels** (badges with an icon, a word and an accessible name; never colour alone):

| Label | Shown only when | Style |
|---|---|---|
| STOPS CONFIRMED | The backend reports that the required exchange-side protective stops are verified; the backend's verification time is shown beside it, with the tooltip "Exchange-side stops confirmed at <time UTC>. Not a guarantee against loss." | Neutral (blue text), never teal or green, so it does not read as "safe" |
| UNVERIFIED | Stop status is unknown, missing, unreadable or not provided by the backend (the default until S4-11/S4-10 serve verification) | Amber |
| STALE DATA | The latest exchange information is older than the backend's freshness limit (time of the last update shown) | Amber |
| WARNING | The backend reports a defined risk or operational warning | Amber |
| HALTED | The backend reports an account or platform halt | Red |
| REQUIRES OWNER ACTION | The backend reports a state that needs the owner (from the brief, section 7) | Red outline |
| ENVIRONMENT UNVERIFIED | `GET /api/v1/environment` is `unverified`, fails or is missing (C5) | Amber |

  There is no standalone PROTECTED label. The frontend never declares protection itself and never infers it from an order request, a button press or a local state; it only renders the backend's verified state and timestamp.
- **Environment indicator** (C5): DEVELOPMENT, BINANCE SPOT TESTNET or PAPER TRADING exactly as the backend's verified `mode` says; otherwise ENVIRONMENT UNVERIFIED. Never derived from the URL, hostname, browser setting, build variable or a user-selected label. No "LIVE" environment value exists.
- **Data-source labels** LIVE, TESTNET, SIMULATED and UNAVAILABLE stay exactly as A40 and TD-13 define them, in their own neutral style, so they cannot be mistaken for risk states.
- **Halted:** a full-width banner above all content on every page (not only the Overview), with a stop icon, `--danger-tint` background and navy text, `role="alert"`, the text "Trading halted. New entries are disabled.", the backend `reason`, `level` and `set_at` (UTC) when present, and "Protective stops: UNVERIFIED" unless the backend reports STOPS CONFIRMED with its time. It never collapses on phones.
- **Unknown halt state:** the banner shows "Halt state UNVERIFIED" in the amber style. The UI never says "not halted" unless the backend says so.
- **No frontend control** clears or bypasses a halt; this epic adds no buttons for the step-up-protected halt endpoints.

### 5.6 Charts
Keep Lightweight Charts 5.3.0. Set through options only: up candles `--positive` bodies with `--positive-text` borders and wicks on light, down candles `--negative` bodies with `--negative-text` borders and wicks on light (dark theme: fills only, both above 3:1 on navy), grid `--border`, crosshair `--info`, axis and price-scale text `--text-muted` (AA), price-label background `--surface-raised` (dark) or `--surface` (light), volume at 40% opacity of the candle colour. A source label and an "as of" time sit above each chart. The library's attribution stays visible.

## 6. Scope
**In:** sub-tickets S2-15a to S2-15g below: branding of the existing screens (login, logout, shell, and the Overview after #170), shared tokens and components, brand guidelines, assets and screenshots.

**Out:** the backend environment work (S2-16, its own ticket); any change to trading logic, strategies, order paths, risk calculations or limits (0.5% / 2% / 10%), halt semantics, or authentication and authorisation logic (S2-15g changes display labels only); API contracts (C5 is S2-16; C7 reads are later backend tickets); new data labels (C6); new chart or UI libraries; a marketing site; renaming the repository, packages, Python modules or Docker images; screens that do not exist yet (they adopt the system in their own tickets: S2-05b, S2-13b, S2-14b, S3-11, S4-xx, S6-04, S6-05).

## 7. Task breakdown (one PR each, in this order)
| Sub-ticket | Content | Critical? | Depends on |
|---|---|---|---|
| **S2-15a** Brand assets and guidelines | Draft logo set (section 5.1) as SVG and PNG; favicon and icons; `docs/brand/BRAND_GUIDELINES.md` (logo use, clear space, misuse examples, colours, type, voice, claims to avoid, the C1 pre-launch clearance rule); `docs/brand/ASSET_REGISTER.md` (every asset: origin, author, version, licence, attribution). **The owner approves the artwork in this PR before S2-15c uses it** | No | Spec approved; asset files **deferred** (C9): until the repository is private or public assets are approved, only the guidelines and asset register (no files) can merge |
| **S2-15b** Tokens and typography | Token file, vendored Inter and Space Grotesk WOFF2 (original releases) with `OFL.txt`, `next/font/local`, tabular numerals, contrast unit test, ASSET_REGISTER, tooling-inventory and NOTICE entries with versions | No (fonts approved, C10) | Spec approved; font files **deferred** (C9): tokens and the contrast test can merge with the system font stack; the WOFF2 files follow once the repository is private or public assets are approved |
| **S2-16a** *(backend, first)* Environment read | Authoritative, server-side-verified `GET /api/v1/environment` ([S2-16](S2-16-trading-environment-source.md)) | No | S2-08 |
| **S2-16b** *(backend)* Environment refusal | Backend refuses exposure-increasing actions with `environment_unverified`; safe risk-reducing actions stay possible; no automatic cancel of confirmed stops; audited | **Yes** (risk engine) | S2-16a |
| **S2-15c** Shell and auth screens | `web/src/lib/brand.ts`; header with logo and a reserved environment slot (no indicator yet); login and logout pages; page titles; favicon via `app/icon.svg` and `app/apple-icon.png`; OpenAPI title | No | S2-15a approved, S2-15b |
| **S2-15d** Status, environment and halt components | `StatusBadge` (the seven labels of section 5.5), `SourceBadge`, `EnvironmentIndicator` reading `GET /api/v1/environment`, global halt banner, unit tests for every state including unknown, error and timeout | No (display only; the reviewer checks that no logic changed) | S2-15b, **S2-16a merged**, #170 merged |
| **S2-15e** Overview and chart theming | Metric cards, price tiles, chart options, responsive layout, missing values as UNAVAILABLE (C7) | No | S2-15c, S2-15d, #170 merged |
| **S2-15f** Accessibility and screenshots | Keyboard and focus e2e, ARIA status checks, the screenshots in section 10, axe only if approved (C13) | No | S2-15e, S2-11 (#181) merged |
| S2-15g *(optional)* Authenticator labels | TOTP issuer and WebAuthn RP name become "AfrikaFX" via settings; RP ID unchanged | **Yes** (auth) | Owner decision C12 |

Backend prerequisites raised by this spec (separate tickets, not branding): S2-16 (environment, above, specified); equity, drawdown, daily P&L and exposure reads; notifications and alerts; audit-event reads; protective-exit confirmation (S4-11).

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
docs/brand/ASSET_REGISTER.md       # source, version, licence and attribution of every asset (C9, C10)
```
Files likely changed (hypotheses until each sub-ticket is refined): `web/src/app/layout.tsx`, `web/src/app/login/page.tsx`, `web/src/app/logout/page.tsx`, `web/src/features/shell/Shell.tsx`, `web/src/app/globals.css`, `web/src/features/overview/*` (after #170), `web/NOTICE`, `docs/tooling-inventory.md`, `api/src/tradeapi/app.py`, `api/openapi.json`, `README.md`.

## 9. Security and technical constraints
CSP unchanged (no new source, no `unsafe-inline`, and no inline `style` attributes in server-rendered markup); no new npm or Python package (the fonts are vendored assets, C10); a test checks the SVGs for scripts and external references; no secret or account data in assets or screenshots; screenshots use the throwaway local test user and SIMULATED fixtures only. The frontend displays backend state and is never the source of truth for risk, trading or security.

## 10. Acceptance criteria and test plan
**Acceptance criteria** (the owner's section 15, made checkable):
1. All seven logo variations and the icons exist, are original, and the owner approved them in S2-15a.
2. `docs/brand/BRAND_GUIDELINES.md` documents the logo, colours (with measured ratios), typography and voice, including the claims the product must not make and the C1 pre-launch clearance requirement.
2a. `docs/brand/ASSET_REGISTER.md` lists every logo, icon and font file with source, version, licence and attribution; the font licences are in the repository; no asset is loaded from an external host (CSP unchanged, test).
2b. No text anywhere states or implies that AfrikaFX is registered, trademark-cleared or legally available, and no ™ or ® sign is used (review and a grep test).
3. No literal "Trading platform" remains in web output; the name comes from `brand.ts` (test).
4. Every foreground text pair, meaningful chart label and interactive-state indicator passes WCAG 2.2 AA in both themes: 4.5:1 normal text, 3:1 large text, 3:1 control boundaries and focus indicators (unit test over the token table, plus e2e checks of focus and hover states). The seven brand hex values are unchanged.
5. Every price, quantity and percentage uses tabular numerals and the existing Decimal-string formatting (`lib/money.ts`).
6. The environment indicator shows only the backend's verified mode from S2-16a; `unverified`, an error, a timeout, a missing field or an unknown value shows ENVIRONMENT UNVERIFIED (tests). No code path reads the URL, hostname, browser settings or a user choice to decide the environment (test and review).
6a. Warnings use amber and never the loss/error red; red is used only for errors, losses, critical failures and dangerous conditions; every status has a text label and an icon (tests).
6b. No standalone PROTECTED label exists. STOPS CONFIRMED renders only from a backend-verified field and always with the backend's timestamp and "Not a guarantee against loss"; otherwise UNVERIFIED (tests, including that a submitted or pending order never produces STOPS CONFIRMED).
7. Halted, unknown and not-halted states render as section 5.5 on every page and breakpoint, with `role="alert"` when halted or unknown (tests).
8. Source labels are unchanged in wording and logic (the TD-13 tests pass untouched).
9. The chart renders with the new palette; `chart-csp.test.ts` passes unchanged; the attribution is visible.
10. No horizontal overflow at 360, 768, 1280 and 1440 px (e2e).
11. Every control is reachable by keyboard with a visible focus indicator (e2e).
12. No backend behaviour, API schema (except the OpenAPI title string) or risk file changes (reviewer's diff check).
13. All CI checks green; screenshots attached.

**Tests:** Vitest unit tests (brand constants; contrast table for every token pair in both themes; each of the seven status labels with its icon, text and accessible name; environment indicator for each S2-16a answer plus error, timeout, missing and unknown values; STOPS CONFIRMED only with a verified field and timestamp; amber vs red mapping; SVG safety); the existing Overview, money, proxy and CSP tests unchanged and green; Playwright after S2-11: login, Overview and halted state at 360, 768, 1280 and 1440 px in light and dark, keyboard tab order, no overflow. Commands: `pnpm --filter web lint`, `pnpm --filter web typecheck`, `pnpm --filter web test`, `pnpm --filter web build`, the e2e job and the standard security jobs (exact script names confirmed against `web/package.json` at refinement).

**Required screenshots** (S2-15f; throwaway local user, SIMULATED fixtures): login (light, dark, phone); Overview on desktop and phone (light, dark); halted state with reason and time; halt UNVERIFIED state; ENVIRONMENT UNVERIFIED and each verified environment; a WARNING and a STALE DATA badge; a stale price tile; UNAVAILABLE metric cards; the focus ring on a button.

## 11. Implementation sequence
Nothing starts until the owner separately authorises implementation (owner, 10 Dec 2026: this approval covers design decisions and ticket finalisation only).
1. Owner: approve implementation; asset files are deferred while the repository is public (C9; owner, 18:48 UTC), so S2-15a and S2-15b deliver only their asset-free parts until the repository is private or public assets are approved; C12 and C13 are optional. The C1 trademark clearance is a pre-launch requirement, not a blocker for internal development.
2. Claude Web refines S2-16a (backend track) and S2-15a and S2-15b (frontend track); they can run in parallel (A59).
3. The owner approves the artwork in S2-15a's PR, then gives "merge N"; S2-15c follows.
4. S2-16b (critical, individual "merge N") after S2-16a.
5. Once S2-16a and #170 have merged: S2-15d, then S2-15e (stacked if needed; at most three unmerged per track under A59).
6. S2-15f after S2-11 (#181) merges. S2-15g only if the owner chooses it.
7. Every PR: a dedicated branch, tests, lint, types and security scans, a draft PR, Claude Web's review, corrections, and the owner's explicit merge authorisation (bulk "merge N, N" allowed for the non-critical PRs under A59; S2-16b and S2-15g individually).

## 12. Dependencies and risks
| Risk | Mitigation |
|---|---|
| The name is challenged or misleading (C1) | Provisional internal name; KIPI, WIPO, class, company-name and domain checks plus legal review before public launch or commercial use; no clearance claims; `brand.ts` makes a rename a one-file change |
| Assets published by committing them to a public repository (C9) | Asset commits deferred while the repository is public (owner, 18:48 UTC); asset register records origin and licence |
| The logo resembles an existing mark | Simple original construction; the owner's visual review and a reverse-image check before publication |
| A brand colour weakens status reading | Status and source labels have fixed styles with words and icons; tests |
| CSP regression from fonts or inline styles | `next/font/local`; the CSP test unchanged |
| The indicator shows a mode the backend did not verify | Built only after S2-16a; one component reads one endpoint; tests for every failure path; no client-side inference |
| STOPS CONFIRMED read as a guarantee | Neutral style, timestamp and "Not a guarantee against loss" always shown; UNVERIFIED by default |
| Amber confused with the gold accent | Gold is never a status; amber always paired with a label and icon; separate tokens tested |
| A misconfigured deployment shows ENVIRONMENT UNVERIFIED and refuses entries | Intended fail-closed behaviour (S2-16); the reasons tell the operator what to fix |
| Screens built later ignore the system | Add "uses the S2-15 tokens and components" to the ticket standard for frontend tickets |
| The visual review is invalidated by later changes | S2-15d and S2-15e wait for #170 |

## 13. Documentation and register updates
`docs/brand/BRAND_GUIDELINES.md`, `README.md` (product name), `docs/progress-register.md`, `docs/tooling-inventory.md` (fonts), `web/NOTICE` (font licences), and a decision-register entry recording the owner's brand direction and the owner's decisions of 10 Dec 2026 (C2 to C5 at 14:50 UTC; C1, C9, C10 and C5 refined at 18:47 UTC), in a separate governance PR because the register is a critical document.

## 14. Definition of done
The global definition in docs/quality/DEFINITION_OF_DONE.md, every acceptance criterion above with evidence, and the owner's sign-off on the S2-15a artwork and the S2-15f screenshots.

## 15. Rollback
Each sub-ticket is its own PR and reverts on its own; `brand.ts` and the tokens fall back to the previous name and colours.
