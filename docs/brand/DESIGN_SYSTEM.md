# AfrikaFX design system

Status: approved palette and theme (owner, 15 Dec 2026: D1, D2; [decision register](../decision-register.md), A74). Values in **bold** are the owner's. The others fill gaps or make text readable, and were measured with the WCAG 2.x relative-luminance formula. This is the only reference for frontend tickets; it replaces the 10 Dec 2026 colours and logo in the [S2-15 spec](../roadmap/issues/phase-02/S2-15-afrikafx-branding.md), sections 5.1 to 5.3.

## 1. One source of truth
- `web/src/app/tokens.css` holds every token as a CSS custom property; no hex value anywhere else in `web/src` (a test enforces it, except the brand SVGs and the chart adapter).
- `CandleChart.tsx` reads tokens through one adapter and re-applies options when the theme changes.
- **Dark is the default theme** (owner). Light follows the operating-system setting (`prefers-color-scheme: light`). There is no manual switch (D4 default): it would have to remember the choice, and browser storage is forbidden by `no-browser-storage.test.ts`, so it would need a server-side preference in its own ticket.

## 2. Brand palette
| Token | Hex | Purpose | Rule |
|---|---|---|---|
| `--brand-deep-navy` | **#102B49** | Primary brand identity | Logo, light-theme primary button, light focus ring |
| `--brand-dark-navy` | **#0B1B30** | Dark backgrounds | App icon background, text on light |
| `--brand-teal` | **#10A99A** | FX identity and positive accents | "FX", logo bar, technology accents. Never implies guaranteed profit |
| `--brand-gold` | **#E5AD35** | Brand highlights | Logo bars and divider, active-nav marker, dark primary button, dark focus ring |
| `--white` / `--soft-white` | **#FFFFFF** / **#F5F8FA** | Light backgrounds | Light surface / light page |

## 3. Semantic colours
| Meaning | Owner value | As text on dark surfaces | As text on white | Text variant proposed (dark / light) |
|---|---|---|---|---|
| Positive | **#16A58F** | 4.88 on main surface, **4.16 on raised (fails 4.5)** | 3.08 (fails) | #2CC4AB / #0B7566 |
| Negative | **#E46D70** | 4.81, **4.11 on raised (fails)** | 3.12 (fails) | #F08C8E / #B3373C |
| Warning | **#E5AD35** | 7.42 | 2.03 (fails) | #F0BE55 / #875A00 |
| Information | **#69A9E8** | 6.04 | 2.49 (fails) | #8CC0F0 / #1F62A3 |
| Neutral | **#8FA2B5** | 5.73, **4.06 on hover surface (fails)** | 2.62 (fails) | use `--text-muted-raised` #9DB0C2 on raised/hover / #566A80 |

**Two rules that follow from these values:**
1. **Warning #E5AD35 is the same hex as brand Gold.** Warning is therefore never shown by colour alone: every warning carries the ▲ icon and the word (WARNING, STALE DATA, UNVERIFIED) on a tinted background, while gold appears only in the logo, the 3 px active-nav marker, the primary button and the focus ring.
2. **Positive #16A58F and brand Teal #10A99A are almost the same colour.** Profit is therefore never shown by colour alone either: P&L always carries a sign, ▲/▼ and, in tables, the column name.

## 4. Dark theme (default)
| Token | Value | Use |
|---|---|---|
| `--bg` | **#0B1420** | App background |
| `--sidebar` | **#102238** | Navigation background |
| `--surface` | **#14283B** | Main cards and panels |
| `--surface-raised` | **#1B344A** | Elevated components, nested cards, table header |
| `--surface-hover` | **#244158** | Hover |
| `--border` | **#30475B** | Borders and dividers (decorative) |
| `--border-strong` | #6F87A0 | Input, select, checkbox and outline-button boundaries (≥ 3:1) |
| `--text` | **#F5F8FC** | Primary text |
| `--text-secondary` | **#B8C6D4** | Supporting text |
| `--text-muted` | **#8FA2B5** | Metadata on bg, sidebar and surface |
| `--text-muted-raised` | #9DB0C2 | Metadata on raised and hover surfaces (owner's muted fails there) |
| `--text-disabled` | #5E7389 | Disabled (exempt; always with `aria-disabled`) |
| `--focus` | #E5AD35 | 2 px outline, 2 px offset |
| `--btn-primary` / `--on-btn-primary` | #E5AD35 / #0B1B30 | Primary action |
| `--positive-text`, `--negative-text`, `--warning-text`, `--info-text` | #2CC4AB, #F08C8E, #F0BE55, #8CC0F0 | Status text and meaningful status graphics |
| `--positive-tint`, `--danger-tint`, `--warning-tint`, `--info-tint` | #0F3533, #3A1D26, #33290F, #16304A | Badge and banner backgrounds |
| `--overlay` | rgb(4 9 15 / 72%) | Behind dialogs |

## 5. Light theme (designed separately, not an inversion)
| Token | Value | Why it differs from dark |
|---|---|---|
| `--bg` | **#F5F8FA** (Soft White) | Page |
| `--sidebar`, `--surface` | **#FFFFFF** | Sidebar is white with a border, not navy, so the light theme reads as its own theme |
| `--surface-raised` / `--surface-hover` | #EDF2F6 / #E3EAF1 | |
| `--border` / `--border-strong` | #D3DCE5 / #7A8C9E | |
| `--text` / `--text-secondary` / `--text-muted` | #0B1B30 / #34475C / #566A80 | Dark Navy text instead of white |
| `--text-muted-raised` | #4F6378 | Metadata on raised and hover surfaces |
| `--focus` | #102B49 | Deep Navy ring (gold fails 3:1 on white) |
| `--btn-primary` / `--on-btn-primary` | #102B49 / #FFFFFF | Deep Navy button, gold kept for the nav marker and logo only |
| `--positive-text`, `--negative-text`, `--warning-text`, `--info-text`, `--teal-text`, `--gold-text` | #0B7566, #B3373C, #875A00, #1F62A3, #0B7566, #80590C | Darker shades, since the owner's semantic colours all fail as text on white |
| tints | #E6F5F2, #FBEBEB, #FCF3E0, #E8F1FB | |
| `--shadow-1` | `0 1px 2px rgb(11 27 48 / 8%)` | Light uses one subtle shadow; dark uses none |

**Raw owner colours on light:** gold, teal, warning and information fail even the 3:1 graphics minimum on white, so on light they are decorative only (logo, tints, the nav marker beside a text label); meaningful light-theme graphics, such as candle borders, use the `-text` shades.

## 6. Spacing, type and motion
### Spacing and layout
Spacing 4 px base (4, 8, 12, 16, 24, 32, 48, 64). Radius 4 (badges, inputs), 6 (buttons, cards), 10 (dialogs): restrained. Layout: sidebar 248 px expanded, 64 px collapsed; top bar 56 px; content max 1440 px. Control heights 32 / 40 / 44 (touch). Motion 120 ms and 200 ms, all 0 under `prefers-reduced-motion`.

### Typography
| Style | Font | Size / line height (rem) | Weight |
|---|---|---|---|
| Display (login, empty states) | Space Grotesk | 2.25 / 1.15 | 600 |
| Page title (top bar and `h1`) | Space Grotesk | 1.5 / 1.2 | 600 |
| Section heading | Space Grotesk | 1.125 / 1.3 | 500 |
| Card heading, labels | Inter | 0.8125 / 1.4 | 600 |
| Body | Inter | 0.9375 / 1.5 | 400 |
| Table | Inter | 0.8125 / 1.4 | 400; numbers 500 |
| Caption, timestamps | Inter | 0.75 / 1.4 | 400 (never below 12 px) |
| Badge | Inter | 0.6875 / 1 | 700, tracking +6%, uppercase words |
| Large financial figure | Inter | 1.5 / 1.25 | 600, `tnum` |

Both fonts are served by the application ([ASSET_REGISTER.md](ASSET_REGISTER.md)); the fallback is `system-ui, -apple-system, "Segoe UI", sans-serif`.

**Numbers:** `tabular-nums` everywhere; right-aligned numeric columns; `,` thousands, `.` decimal; prices at the pair's tick precision from the backend; quote amounts 2 dp with unit after (`12,450.20 USDT`); percentages 2 dp with sign and true minus (`+0.42%`, `−1.10%`); P&L with sign, ▲/▼ and its kind (realised, unrealised, estimated, pending or settled); times `2026-12-15 14:02:05 UTC`; missing values are the word UNAVAILABLE (or an em dash in a table cell with the reason in accessible text). Built on `lib/money.ts` with no floats.

## 7. Status words and when each may appear
| Label | Shown only when | Style |
|---|---|---|
| RUNNING | `GET /api/v1/bot` reports `running` in confirmed practice mode. A placeholder strategy is said in words beside it ("not trading: no strategy is loaded"), and so is an unknown one ("strategy unknown") | Positive tint, ● |
| STOPPED | `GET /api/v1/bot` reports `stopped` | Neutral, ■ |
| HALTED | `GET /api/v1/halt` reports an account or platform halt | Danger tint, ■ |
| WARNING | The backend reports a defined warning, for example bot state `paused` | Warning tint, ▲ |
| UNVERIFIED | The value cannot be confirmed: unknown, missing, error or timeout. Also the bot state `unknown`. Default for stops today | Warning tint, ? |
| STALE DATA | The backend marks data stale (prices `stale`) or it is older than the backend's limit | Warning tint, ↺ |
| STOPS CONFIRMED | The backend has verified exchange-side stops (S4-10/S4-11, not served yet), with its time; tooltip "Not a guarantee against loss" | Information tint, ✓ |
| ENVIRONMENT UNVERIFIED | Environment read missing or unverified (`GET /api/v1/environment` arrives with S2-16a, #277) | Warning tint, ▲ |

Data-source labels LIVE, TESTNET, SIMULATED, UNAVAILABLE (A40) use a dashed neutral style so they never look like a risk state. No PROTECTED label exists.

## 8. Contrast results
Thresholds: text 4.5:1; UI boundaries, focus and meaningful graphics 3:1. **103 of 108 pairs pass.** The 5 failures are known and allowed only as decoration: the owner's muted text on the hover surface (use `--text-muted-raised`), and four raw owner colours on white (decorative only on light).

| Theme | Foreground | Background | Use | Needs | Ratio | Result |
|---|---|---|---|---|---|---|
| dark | `--text` #F5F8FC | `--bg` #0B1420 | text | 4.5:1 | 17.37:1 | PASS |
| dark | `--text` #F5F8FC | `--sidebar` #102238 | text | 4.5:1 | 15.07:1 | PASS |
| dark | `--text` #F5F8FC | `--surface` #14283B | text | 4.5:1 | 14.12:1 | PASS |
| dark | `--text` #F5F8FC | `--surface-raised` #1B344A | text | 4.5:1 | 12.05:1 | PASS |
| dark | `--text` #F5F8FC | `--surface-hover` #244158 | text | 4.5:1 | 10.00:1 | PASS |
| dark | `--text-secondary` #B8C6D4 | `--bg` #0B1420 | text | 4.5:1 | 10.63:1 | PASS |
| dark | `--text-secondary` #B8C6D4 | `--sidebar` #102238 | text | 4.5:1 | 9.23:1 | PASS |
| dark | `--text-secondary` #B8C6D4 | `--surface` #14283B | text | 4.5:1 | 8.64:1 | PASS |
| dark | `--text-secondary` #B8C6D4 | `--surface-raised` #1B344A | text | 4.5:1 | 7.37:1 | PASS |
| dark | `--text-secondary` #B8C6D4 | `--surface-hover` #244158 | text | 4.5:1 | 6.12:1 | PASS |
| dark | `--text-muted` #8FA2B5 | `--bg` #0B1420 | text | 4.5:1 | 7.05:1 | PASS |
| dark | `--text-muted` #8FA2B5 | `--sidebar` #102238 | text | 4.5:1 | 6.12:1 | PASS |
| dark | `--text-muted` #8FA2B5 | `--surface` #14283B | text | 4.5:1 | 5.73:1 | PASS |
| dark | `--text-muted` #8FA2B5 | `--surface-raised` #1B344A | text | 4.5:1 | 4.89:1 | PASS |
| dark | `--text-muted` #8FA2B5 | `--surface-hover` #244158 | text | 4.5:1 | 4.06:1 | **FAIL** |
| dark | `--text-muted-raised` #9DB0C2 | `--surface-raised` #1B344A | text | 4.5:1 | 5.76:1 | PASS |
| dark | `--text-muted-raised` #9DB0C2 | `--surface-hover` #244158 | text | 4.5:1 | 4.78:1 | PASS |
| dark | `--positive-text` #2CC4AB | `--bg` #0B1420 | text | 4.5:1 | 8.45:1 | PASS |
| dark | `--positive-text` #2CC4AB | `--surface` #14283B | text | 4.5:1 | 6.87:1 | PASS |
| dark | `--positive-text` #2CC4AB | `--surface-raised` #1B344A | text | 4.5:1 | 5.86:1 | PASS |
| dark | `--negative-text` #F08C8E | `--bg` #0B1420 | text | 4.5:1 | 7.79:1 | PASS |
| dark | `--negative-text` #F08C8E | `--surface` #14283B | text | 4.5:1 | 6.34:1 | PASS |
| dark | `--negative-text` #F08C8E | `--surface-raised` #1B344A | text | 4.5:1 | 5.41:1 | PASS |
| dark | `--warning-text` #F0BE55 | `--bg` #0B1420 | text | 4.5:1 | 10.75:1 | PASS |
| dark | `--warning-text` #F0BE55 | `--surface` #14283B | text | 4.5:1 | 8.74:1 | PASS |
| dark | `--warning-text` #F0BE55 | `--surface-raised` #1B344A | text | 4.5:1 | 7.46:1 | PASS |
| dark | `--info-text` #8CC0F0 | `--bg` #0B1420 | text | 4.5:1 | 9.61:1 | PASS |
| dark | `--info-text` #8CC0F0 | `--surface` #14283B | text | 4.5:1 | 7.82:1 | PASS |
| dark | `--info-text` #8CC0F0 | `--surface-raised` #1B344A | text | 4.5:1 | 6.67:1 | PASS |
| dark | `--teal-text` #2CC4AB | `--bg` #0B1420 | text | 4.5:1 | 8.45:1 | PASS |
| dark | `--teal-text` #2CC4AB | `--surface` #14283B | text | 4.5:1 | 6.87:1 | PASS |
| dark | `--teal-text` #2CC4AB | `--surface-raised` #1B344A | text | 4.5:1 | 5.86:1 | PASS |
| dark | `--positive-text` #2CC4AB | `--positive-tint` #0F3533 | text | 4.5:1 | 6.08:1 | PASS |
| dark | `--text` #F5F8FC | `--positive-tint` #0F3533 | text | 4.5:1 | 12.50:1 | PASS |
| dark | `--negative-text` #F08C8E | `--danger-tint` #3A1D26 | text | 4.5:1 | 6.39:1 | PASS |
| dark | `--text` #F5F8FC | `--danger-tint` #3A1D26 | text | 4.5:1 | 14.25:1 | PASS |
| dark | `--warning-text` #F0BE55 | `--warning-tint` #33290F | text | 4.5:1 | 8.33:1 | PASS |
| dark | `--text` #F5F8FC | `--warning-tint` #33290F | text | 4.5:1 | 13.46:1 | PASS |
| dark | `--info-text` #8CC0F0 | `--info-tint` #16304A | text | 4.5:1 | 7.01:1 | PASS |
| dark | `--text` #F5F8FC | `--info-tint` #16304A | text | 4.5:1 | 12.67:1 | PASS |
| dark | `--border-strong` #6F87A0 | `--bg` #0B1420 | UI boundary | 3.0:1 | 4.98:1 | PASS |
| dark | `--focus` #E5AD35 | `--bg` #0B1420 | focus | 3.0:1 | 9.13:1 | PASS |
| dark | `--border-strong` #6F87A0 | `--surface` #14283B | UI boundary | 3.0:1 | 4.05:1 | PASS |
| dark | `--focus` #E5AD35 | `--surface` #14283B | focus | 3.0:1 | 7.42:1 | PASS |
| dark | `--border-strong` #6F87A0 | `--surface-raised` #1B344A | UI boundary | 3.0:1 | 3.45:1 | PASS |
| dark | `--focus` #E5AD35 | `--surface-raised` #1B344A | focus | 3.0:1 | 6.33:1 | PASS |
| dark | `--on-btn-primary` #0B1B30 | `--btn-primary` #E5AD35 | text | 4.5:1 | 8.54:1 | PASS |
| dark | `--positive` #16A58F | `--surface` #14283B | raw colour as graphic | 3.0:1 | 4.88:1 | PASS |
| dark | `--negative` #E46D70 | `--surface` #14283B | raw colour as graphic | 3.0:1 | 4.81:1 | PASS |
| dark | `--warning` #E5AD35 | `--surface` #14283B | raw colour as graphic | 3.0:1 | 7.42:1 | PASS |
| dark | `--info` #69A9E8 | `--surface` #14283B | raw colour as graphic | 3.0:1 | 6.04:1 | PASS |
| dark | `--gold` #E5AD35 | `--surface` #14283B | raw colour as graphic | 3.0:1 | 7.42:1 | PASS |
| dark | `--teal` #10A99A | `--surface` #14283B | raw colour as graphic | 3.0:1 | 5.13:1 | PASS |
| light | `--text` #0B1B30 | `--bg` #F5F8FA | text | 4.5:1 | 16.22:1 | PASS |
| light | `--text` #0B1B30 | `--sidebar` #FFFFFF | text | 4.5:1 | 17.30:1 | PASS |
| light | `--text` #0B1B30 | `--surface` #FFFFFF | text | 4.5:1 | 17.30:1 | PASS |
| light | `--text` #0B1B30 | `--surface-raised` #EDF2F6 | text | 4.5:1 | 15.35:1 | PASS |
| light | `--text` #0B1B30 | `--surface-hover` #E3EAF1 | text | 4.5:1 | 14.26:1 | PASS |
| light | `--text-secondary` #34475C | `--bg` #F5F8FA | text | 4.5:1 | 8.94:1 | PASS |
| light | `--text-secondary` #34475C | `--sidebar` #FFFFFF | text | 4.5:1 | 9.54:1 | PASS |
| light | `--text-secondary` #34475C | `--surface` #FFFFFF | text | 4.5:1 | 9.54:1 | PASS |
| light | `--text-secondary` #34475C | `--surface-raised` #EDF2F6 | text | 4.5:1 | 8.46:1 | PASS |
| light | `--text-secondary` #34475C | `--surface-hover` #E3EAF1 | text | 4.5:1 | 7.86:1 | PASS |
| light | `--text-muted` #566A80 | `--bg` #F5F8FA | text | 4.5:1 | 5.22:1 | PASS |
| light | `--text-muted` #566A80 | `--sidebar` #FFFFFF | text | 4.5:1 | 5.57:1 | PASS |
| light | `--text-muted` #566A80 | `--surface` #FFFFFF | text | 4.5:1 | 5.57:1 | PASS |
| light | `--text-muted` #566A80 | `--surface-raised` #EDF2F6 | text | 4.5:1 | 4.94:1 | PASS |
| light | `--text-muted` #566A80 | `--surface-hover` #E3EAF1 | text | 4.5:1 | 4.59:1 | PASS |
| light | `--text-muted-raised` #4F6378 | `--surface-raised` #EDF2F6 | text | 4.5:1 | 5.50:1 | PASS |
| light | `--text-muted-raised` #4F6378 | `--surface-hover` #E3EAF1 | text | 4.5:1 | 5.11:1 | PASS |
| light | `--positive-text` #0B7566 | `--bg` #F5F8FA | text | 4.5:1 | 5.25:1 | PASS |
| light | `--positive-text` #0B7566 | `--surface` #FFFFFF | text | 4.5:1 | 5.60:1 | PASS |
| light | `--positive-text` #0B7566 | `--surface-raised` #EDF2F6 | text | 4.5:1 | 4.97:1 | PASS |
| light | `--negative-text` #B3373C | `--bg` #F5F8FA | text | 4.5:1 | 5.58:1 | PASS |
| light | `--negative-text` #B3373C | `--surface` #FFFFFF | text | 4.5:1 | 5.95:1 | PASS |
| light | `--negative-text` #B3373C | `--surface-raised` #EDF2F6 | text | 4.5:1 | 5.28:1 | PASS |
| light | `--warning-text` #875A00 | `--bg` #F5F8FA | text | 4.5:1 | 5.64:1 | PASS |
| light | `--warning-text` #875A00 | `--surface` #FFFFFF | text | 4.5:1 | 6.01:1 | PASS |
| light | `--warning-text` #875A00 | `--surface-raised` #EDF2F6 | text | 4.5:1 | 5.33:1 | PASS |
| light | `--info-text` #1F62A3 | `--bg` #F5F8FA | text | 4.5:1 | 5.91:1 | PASS |
| light | `--info-text` #1F62A3 | `--surface` #FFFFFF | text | 4.5:1 | 6.30:1 | PASS |
| light | `--info-text` #1F62A3 | `--surface-raised` #EDF2F6 | text | 4.5:1 | 5.59:1 | PASS |
| light | `--teal-text` #0B7566 | `--bg` #F5F8FA | text | 4.5:1 | 5.25:1 | PASS |
| light | `--teal-text` #0B7566 | `--surface` #FFFFFF | text | 4.5:1 | 5.60:1 | PASS |
| light | `--teal-text` #0B7566 | `--surface-raised` #EDF2F6 | text | 4.5:1 | 4.97:1 | PASS |
| light | `--positive-text` #0B7566 | `--positive-tint` #E6F5F2 | text | 4.5:1 | 4.99:1 | PASS |
| light | `--text` #0B1B30 | `--positive-tint` #E6F5F2 | text | 4.5:1 | 15.41:1 | PASS |
| light | `--negative-text` #B3373C | `--danger-tint` #FBEBEB | text | 4.5:1 | 5.15:1 | PASS |
| light | `--text` #0B1B30 | `--danger-tint` #FBEBEB | text | 4.5:1 | 14.98:1 | PASS |
| light | `--warning-text` #875A00 | `--warning-tint` #FCF3E0 | text | 4.5:1 | 5.45:1 | PASS |
| light | `--text` #0B1B30 | `--warning-tint` #FCF3E0 | text | 4.5:1 | 15.68:1 | PASS |
| light | `--info-text` #1F62A3 | `--info-tint` #E8F1FB | text | 4.5:1 | 5.52:1 | PASS |
| light | `--text` #0B1B30 | `--info-tint` #E8F1FB | text | 4.5:1 | 15.17:1 | PASS |
| light | `--border-strong` #7A8C9E | `--bg` #F5F8FA | UI boundary | 3.0:1 | 3.24:1 | PASS |
| light | `--focus` #102B49 | `--bg` #F5F8FA | focus | 3.0:1 | 13.45:1 | PASS |
| light | `--border-strong` #7A8C9E | `--surface` #FFFFFF | UI boundary | 3.0:1 | 3.46:1 | PASS |
| light | `--focus` #102B49 | `--surface` #FFFFFF | focus | 3.0:1 | 14.35:1 | PASS |
| light | `--border-strong` #7A8C9E | `--surface-raised` #EDF2F6 | UI boundary | 3.0:1 | 3.07:1 | PASS |
| light | `--focus` #102B49 | `--surface-raised` #EDF2F6 | focus | 3.0:1 | 12.73:1 | PASS |
| light | `--on-btn-primary` #FFFFFF | `--btn-primary` #102B49 | text | 4.5:1 | 14.35:1 | PASS |
| light | `--positive` #16A58F | `--surface` #FFFFFF | raw colour as graphic | 3.0:1 | 3.08:1 | PASS |
| light | `--negative` #E46D70 | `--surface` #FFFFFF | raw colour as graphic | 3.0:1 | 3.12:1 | PASS |
| light | `--warning` #E5AD35 | `--surface` #FFFFFF | raw colour as graphic | 3.0:1 | 2.03:1 | **FAIL** |
| light | `--info` #69A9E8 | `--surface` #FFFFFF | raw colour as graphic | 3.0:1 | 2.49:1 | **FAIL** |
| light | `--gold` #E5AD35 | `--surface` #FFFFFF | raw colour as graphic | 3.0:1 | 2.03:1 | **FAIL** |
| light | `--teal` #10A99A | `--surface` #FFFFFF | raw colour as graphic | 3.0:1 | 2.93:1 | **FAIL** |
| light | `--gold-text` #80590C | `--surface` #FFFFFF | text | 4.5:1 | 6.26:1 | PASS |
| light | `--gold-text` #80590C | `--bg` #F5F8FA | text | 4.5:1 | 5.87:1 | PASS |

## 9. Navigation and screens
### Sidebar (13 items, owner's order)
| Item | State when this was written (25 Dec 2026) | Built by |
|---|---|---|
| Overview | Live (`/`): the active account in the account view, "The platform" in the admin view | S2-15e #285 restyles it, S2-26 #492 (admin view) |
| Markets | Live (`/markets`) | S2-18 #291 |
| Strategies | Live (`/strategies`) | S2-20 #293 (read), S3-09b #55 (propose, approve, cancel, withdraw) |
| Research & backtests (under Strategies) | Live (`/backtests`) | S2-15k #286 restyles it |
| Orders | Live (`/orders`) | S2-15k #286 restyles it |
| Positions | Live (`/positions`) | S4-18 #298 |
| Performance | Live (`/performance`) | S2-19 #292 |
| Risk Management | Live (`/risk`) | S4-17 #297 |
| Capital Management | Live (`/capital`, read only) | S4-13 Part C #71 |
| Activity Logs | Live (`/activity`) | S2-21 #294 |
| Notifications | Live (`/notifications`) | S6-12 #302 |
| System Health | Live (`/system-health`) | S2-17 #290, TD-66 #446 |
| Settings | Live (`/settings`, with `/read-only-access`) | S2-23 #380, TD-68 #448 |

A PLANNED item shows a PLANNED tag, is not a link, and is announced as "Markets, planned, unavailable". It becomes a link only in the PR that ships its page with real backend data. No page exists only to show a placeholder. The "Why is the bot not trading?" page (`/not-trading`) is live and is reached from the link in the header today; S2-15j (#283) keeps it reachable.

"Not trading because" sits below the 13 items. Orders belongs to the account view and Research & backtests to the admin view, as the API enforces; in the other view the item stays visible, is not a link and names its view. The list is `web/src/features/shell/nav.ts`.

### Overview figures
| KPI | Source today | Shown as |
|---|---|---|
| Total allocated capital | not served | omitted until served (D6 default) |
| Available balance | `portfolio.balances[].free` for the stake currency asset (for example USDT) | value + currency + "free balance" + as-of; UNAVAILABLE if that asset is missing |
| Current portfolio value | `portfolio.total_in_stake` | value + stake currency + as-of + source |
| Realised P&L | `metrics.net_pnl` (closed trades; `basis` and `scope` shown) | "Realised, closed trades" + currency |
| Unrealised P&L | not served | omitted (D6) |
| Active positions | not served | omitted (D6) |
| Total trades | `metrics.trade_count` | count |
| Win rate | `metrics.win_rate` | % with basis |

Dashboard sections without data (equity curve, recent activity beyond orders, open positions, risk status beyond halt, daily performance, alerts, system health summary) appear with their tickets. Bot status comes from `GET /api/v1/bot`; an error or a missing answer shows UNVERIFIED.

### Top bar
Page title · **environment indicator** (S2-15d, #287: LOCAL DRY-RUN, PAPER TRADING or TESTNET, only when `GET /api/v1/environment` names that mode and calls it verified; read every 60 s; an error, a timeout or anything else is ENVIRONMENT UNVERIFIED; there is no LIVE label, because the backend cannot answer it) · bot state (from `GET /api/v1/bot`; UNVERIFIED on an error or an unknown answer) · data freshness (from price `stale` and `exchange_ts`; STALE DATA or UNAVAILABLE) · the bell with the number of alerts that nobody has marked as seen (S6-12, #302, read every 60 s; "!" when nobody is watching the bot, "?" when the count cannot be read; account view only) · account menu (existing switcher, sign-out). The outlined red **Emergency stop** link (S6-05) stands beside the title on every other page, at every width, for an account's owner and in the admin view.

**Halt banner (S2-15j, #283).** On every signed-in page from `GET /api/v1/halt`, read every 15 s. The Overview and the Emergency stop page always show their own banner. The other pages show it when anything is halted or the state cannot be read. The API answers in the account view only, so the admin view says where the halt state is shown.

## 10. Components
| Component | On 15 Dec 2026 | Design |
|---|---|---|
| Primary, secondary, destructive, icon button | native only | new `Button` variants; destructive only where the backend allows the action and with confirmation |
| Metric card | `.tile`, `.card` | new `MetricCard`: label, value, unit, kind (realised etc.), source, as-of, state |
| Financial value display | `lib/money.ts` | new `Amount`, `Percent`, `Pnl` |
| Status badge | no (source badge only) | new `StatusBadge` (section 7 labels only) + `SourceBadge` moved to shared |
| Data table | `table.runs` | new `DataTable`: right-aligned numbers, caption, sticky header, responsive columns |
| Chart container | `ChartPanel` | shared `ChartContainer`: title, timeframe, units, source, as-of, loading/empty/error/stale, text summary |
| Filter controls, search field, date range selector | none | new; state in the URL query, never browser storage |
| Tooltip, modal, confirmation dialog | none | native `<dialog>`; confirmation requires typing or a second deliberate step for critical actions |
| Notification (toast), alert banner | `.halt` only | new; toasts only for the user's own action results |
| Empty, loading skeleton, error, stale-data indicator | ad hoc text | new, one each |
| Environment banner, risk status panel | none | new; fed only by backend reads |
| Pagination | orders page | tokenised, keeps one-request-at-a-time |
| Navigation item | two links | new `NavItem` with live, active and PLANNED states |

Built in `web/src/components/` by S2-15i (#282); the table above keeps the state of 15 Dec 2026 for reference. `DataState` in `state.ts` lists the eight states and `DataView` draws those without data, so a component cannot forget one.

Every data component handles eight states, each unit-tested: loading, ready, empty, unavailable, error, stale, halted (where relevant), not permitted.

## 11. Responsive layout
| Band | Width | Shell | Content |
|---|---|---|---|
| Mobile | 375 to 767 px | Top bar: symbol, environment pill, halt and bot state as words, menu button; sidebar becomes a drawer (`<dialog>`) | KPI cards 1 per row below 640 px, then 2, so an amount always fits beside its unit; tables use priority columns (for orders: side, pair and source, state, quantity) with a row-detail disclosure that names every other value, or a contained horizontal scroll with a visible hint; chart 280 px; controls ≥ 44 × 44 px |
| Tablet | 768 to 1023 | Collapsed sidebar (64 px) with tooltips and accessible names | 2 columns |
| Desktop | 1024 to 1439 | Expanded sidebar (280 px, so names and PLANNED tags fit), collapsible by the user (state not remembered across reloads unless D4 provides a store) | 4 KPI cards per row |
| Large desktop | ≥ 1440 | Expanded sidebar | Content max 1440 px; chart 420 to 480 px |

Rules: no page-level horizontal overflow from 320 px; environment, halt and bot state visible in the first screen on a 375 × 812 phone; reflow at 400% zoom; a number never separates from its unit.

## 12. Accessibility checklist (WCAG 2.2 AA)
- [ ] Contrast per section 8 in both themes, enforced by test; no status by colour alone (icon + word; P&L sign and ▲/▼).
- [ ] Keyboard: every control reachable in order; skip link; sidebar is `<nav aria-label="Main">` with `aria-current="page"`; PLANNED items announced as "Markets, planned, unavailable"; drawer traps focus and returns it.
- [ ] Visible focus: 2 px ring (gold on dark, Deep Navy on light), never hidden under the sticky top bar (2.4.11).
- [ ] Labels and validation: visible labels, errors in text linked with `aria-describedby`, meaningful messages; password managers and passkeys allowed (3.3.8).
- [ ] Live regions: halt and environment worsening in `role="alert"`; freshness and loading in `role="status"`; no repeat announcements on each poll.
- [ ] Charts: accessible name plus a visible text summary and a table alternative; no misleading scales (y-axis never hides negative values; P&L charts include zero).
- [ ] Reduced motion: no transitions, shimmer or chart animation.
- [ ] Targets ≥ 24 px (≥ 44 px on mobile); text resizes to 200%; reflow at 320 px.
- [ ] Tables: caption, `th scope`, right-aligned numbers with units.
- [ ] Automated: Vitest role-query tests per state; Playwright keyboard walk; axe with S2-15f (D7; the new dev dependency is approved in that PR). Manual: NVDA + Firefox, VoiceOver + iOS Safari.
