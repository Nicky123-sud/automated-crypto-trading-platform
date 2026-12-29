# AfrikaFX brand guidelines

Status: approved direction (owner, 15 Dec 2026: D1 logo Concept 2, D2 palette, D3 public logo and font files; [decision register](../decision-register.md), A74). This is the only reference for the name, the logo and the wording. Colours, type, components and accessibility are in [DESIGN_SYSTEM.md](DESIGN_SYSTEM.md); every logo and font file is listed in [ASSET_REGISTER.md](ASSET_REGISTER.md).

> **Not cleared for public marketing (C1).** AfrikaFX is a working name. It is not registered, trademark-cleared or confirmed as legally available, and nothing in this repository may say or suggest that it is. Section 5 lists what must happen before any public or commercial use.

## 1. Identity
| Item | Value | Source |
|---|---|---|
| Name | AfrikaFX: a working brand identity, **not trademark-cleared or legally confirmed** | Owner, 15 Dec 2026; C1 (10 Dec 2026) |
| Product line | AfrikaFX: Automated Cryptocurrency Trading Bot | Owner, 15 Dec 2026 |
| Tagline | Trade with Clarity. Built with Discipline. | Owner, 15 Dec 2026 |
| Personality | Professional, intelligent, precise, financially disciplined, reliable, transparent, African technological identity, security-conscious | Owner, 15 Dec 2026 |
| Not | A licensed broker, financial adviser, investment fund, guaranteed-profit service, crypto gambling or gaming interface | Owner, 15 Dec 2026 |

**Claims never used:** guaranteed returns, risk-free trading, capital protected, always profitable, guaranteed execution, PROTECTED (as a generic claim), regulated, licensed. **Copy must match reality:** nothing trades live and `dry_run` stays true, so no page may say or imply that the bot trades live. What the bot is doing is stated only as the backend reports it (`GET /api/v1/bot`), and the only mode it can confirm today is practice (simulated money).

**African identity rule (owner):** the logo is the main African identity element. No decorative Africa maps elsewhere in the interface (no map backgrounds, watermarks or patterned continents).

## 2. Logo construction (Concept 2)
- **Africa symbol.** Original vector outline drawn from about 100 hand-listed coastline coordinates (well-known coastal places, longitude and latitude), plotted with a plain longitude/latitude projection and smoothed with Catmull-Rom curves. **Not traced from the reference PNG** (the owner asked that the generated image not be used as production art). Madagascar is a separate shape; it is dropped in the small-size variant. Fill: Deep Navy `#102B49` on light, `#F5F8FC` on dark.
- **Data bars.** Three vertical bars inside the continent on a common baseline (latitude 5° S), rising left to right: gold `#E5AD35` (short), gold (medium), teal `#10A99A` (tallest). Equal widths and equal gaps; flat ends, no gradient (the concept's gradients are removed). In single-colour versions the bars are separated from the silhouette by a 1.6-unit knock-out gap so they still read.
- **Divider.** A 3-unit gold vertical rule between symbol and wordmark (horizontal lockup); a short gold horizontal rule in the stacked lockup.
- **Wordmark.** "Afrika" in Deep Navy (`#F5F8FC` on dark) and "FX" in teal, set in **Space Grotesk Bold** and **converted to outlines** in the SVG, so no font file is needed to show the logo. Tracking −1%. Optical kerning, in units of the 64-unit type size: A-f −1.66, k-a −0.64, a-F +1.4, F-X −0.8.
- **Tagline.** "Trade with Clarity. Built with Discipline." in Inter Medium, outlined, Deep Navy (on dark `#B8C6D4`). Omitted when the lockup is under 240 px wide.
- **No effects:** no glow, blur, shadow, gradient, embedded raster, `<script>`, `<style>`, external reference or font dependency. Each SVG has a `viewBox`, `role="img"` and a `<title>`.

## 3. Logo family
| Variation (owner) | SVG file | PNG export |
|---|---|---|
| Primary horizontal, white background | `afrikafx-logo-primary.svg` (also `afrikafx-logo-light.svg`) | n/a |
| Primary horizontal, dark navy background | `afrikafx-logo-dark.svg` | n/a |
| Stacked (extra, for login and loading) | `afrikafx-logo-stacked.svg`, `afrikafx-logo-stacked-dark.svg` | n/a |
| Standalone Africa symbol | `afrikafx-symbol.svg`, `afrikafx-symbol-dark.svg` | n/a |
| Symbol for small sizes (24 px and below) | `afrikafx-symbol-small.svg` (no Madagascar, two bars) | n/a |
| Compact application icon | `afrikafx-app-icon.svg` (symbol on Dark Navy rounded square) | `afrikafx-app-icon-180/192/512.png` |
| Favicon | `afrikafx-favicon.svg` (icon with the small symbol) | `afrikafx-favicon-16/32.png` |
| Monochrome black | `afrikafx-logo-mono-black.svg` | n/a |
| Monochrome white | `afrikafx-logo-mono-white.svg` | n/a |
| Single colour (navy) | `afrikafx-logo-single-colour.svg` | n/a |

**Repository location:** `web/public/branding/` with the filenames above. Pages import them, so the build serves them from `/_next/static`. They are never linked as `/branding/…` or placed as `app/icon.svg`: the sign-in gate redirects those paths, and the sign-in page would have no logo or tab icon.

Version 1.0, approved by the owner on 25 Dec 2026 (S2-15a, #281); hashes in [ASSET_REGISTER.md](ASSET_REGISTER.md).

**Where the logo appears:** login and sign-out (stacked), sidebar (symbol 28 px beside the name as text; collapsed sidebar: symbol alone), browser tab (favicon), documentation (primary), the website's top bar (section 7). Nowhere else.

## 4. Clear space, minimum size, misuse
- **Clear space:** the width of the gold divider gap (the space between symbol and wordmark, about 15% of the symbol height) on all sides.
- **Minimum size:** horizontal lockup 160 px wide (240 px with tagline); symbol 24 px; below 24 px use `afrikafx-symbol-small.svg` or the favicon.
- **Legibility check (made on the draft renders, 15 Dec 2026; S2-15a repeats it on the final files):** the continent outline is recognisable at 24 px; at 16 px only the favicon variant is legible, the bars merge into one coloured mark (accepted for a tab icon).
- **Misuse:** no recolouring outside the palette, no stretching, rotation, outlines, shadows or glow, no placing the full-colour navy symbol on dark navy (use the dark variant), no adding flags or country borders, no reuse of the continent as decoration.

## 5. Before any public or commercial use (C1)
All of these are open, and none of them is done by merging a document, a logo or a screen:
1. Trademark search at Kenya's industrial property office (KIPI).
2. WIPO Global Brand Database search in the relevant classes (for example 9, 36 and 42).
3. Company-name and domain checks, and a search for conflicting brands.
4. Legal review, including whether "FX" suggests a regulated foreign-exchange service and whether a continent outline is distinctive enough to protect.

Until then: no ™ or ® sign, no claim that the name is registered, cleared or available, and no public marketing use of the name or the logo. Showing the name inside the invite-only application is internal use.

## 6. Writing style
- Plain words and short sentences. Say what happened, when, and what the reader can do.
- State a value's source and time, or say UNAVAILABLE. Never a sample or placeholder number.
- A limit is a limit, not a promise: "the bot stops opening trades after a 2% daily loss", never "your loss cannot exceed 2%".
- Status words come only from the list in [DESIGN_SYSTEM.md](DESIGN_SYSTEM.md), section 7.

## 7. The website (S2-27)
- The website is `site/`, apart from the dashboard. It is built and shown on one computer; putting it online is S6-17 (#494) and needs the owner's own approval.
- Colours, fonts and logo files are the dashboard's (`site/build.mjs` copies them). The logo stands in the top bar with its tagline, 240 px wide, and in the browser tab.
- Every sentence about the product has its source in `site/CLAIMS.md`. What is planned is marked "Planned". No results, prices, user counts or testimonials.
- `site/site.test.mjs` reads "Claims never used" in section 1 and fails when one of them appears on a page. So no page uses those words at all, not even to deny them.
- How a person gets in is one sentence, `ACCESS` in `site/build.mjs`. It changes only when public applications (S2-28, #500) are switched on.
