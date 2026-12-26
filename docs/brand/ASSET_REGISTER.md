# AfrikaFX asset register

Every logo, icon and font file in this repository has a row here with its origin, author, version and licence. A file without a row may not be merged.

**State on 25 Dec 2026:** the two font files are in the repository. The logo and icons are still planned; the PR that adds a file fills in its final path, version and SHA-256.

## What the owner allowed (D3) and what it does not cover
Owner, 15 Dec 2026, 15:14 UTC: "approve D3" ([decision register](../decision-register.md), A74).
- **Allowed in this public repository:** the original AfrikaFX logo as SVG and PNG, and the Inter and Space Grotesk font files under the SIL Open Font License 1.1, each with a row here and with the licence file (`OFL.txt`).
- **Not allowed by D3:** any other file type, font, icon set, photograph or third-party mark. Those need the owner's separate approval.
- **Not implied:** implementation, any merge, or public marketing use. Trademark and legal clearance (C1) comes first; see [BRAND_GUIDELINES.md](BRAND_GUIDELINES.md), section 5.

Because the repository is public, anyone can copy these files. Publishing them here does not give anyone a licence to use the AfrikaFX name or logo.

## Logo and icons (planned, S2-15a #281)
| Field | Value |
|---|---|
| Origin | Original vector artwork for logo Concept 2. The Africa outline is plotted from about 100 hand-listed coastline coordinates (public geographic facts), not traced from the reference image |
| Author | Prepared by Claude for the owner, 15 Dec 2026 |
| Version | Draft, revision 2 (15 Dec 2026). The final version follows the optical-kerning pass and the owner's words "logo approved" |
| Fonts inside the artwork | Space Grotesk Bold 2.000 (wordmark) and Inter Medium 4.001 (tagline), both converted to outlines. The OFL allows this |
| Licence | Owner's brand asset; no licence is granted to others |
| Planned paths | `web/public/branding/`, `web/src/app/icon.svg`, `web/src/app/apple-icon.png` |

Draft files, so that a later change to the artwork is visible. The hashes will change with the kerning pass:

| File | Type | SHA-256 of the draft |
|---|---|---|
| `afrikafx-app-icon.svg` | SVG | `568cf6588b9f14f87ff56cbd6812b5b29b2f5afd06af9af1745c9cddd88fdaeb` |
| `afrikafx-favicon.svg` | SVG | `e920e487b264a4ab26528fbd6119c8b7b81fba432ed09d2d07c4aabdfe2b05bc` |
| `afrikafx-logo-dark.svg` | SVG | `0dd9dedf0f5aa3b26db60a8b7b3023528616241a05cdc0d9d5153d315ee1aa09` |
| `afrikafx-logo-light.svg` | SVG | `674cf37e39cf5401ecb0417c393970690b9625daaaffbc3b5dd8188f8445281c` |
| `afrikafx-logo-mono-black.svg` | SVG | `0441a5fb1600ecc51f1b3e7853aa598d50b2ed950f88343874c49c0d2c33ea29` |
| `afrikafx-logo-mono-white.svg` | SVG | `f8f04e892c16d9bd4853fa4cfd20bf76e0a5e138415146e9985f91374b091b58` |
| `afrikafx-logo-primary.svg` | SVG | `0aa307e90c9247655af15beaf2dd560b30713a12a21ecf8b47ba324bd21ff0dd` |
| `afrikafx-logo-single-colour.svg` | SVG | `72d454f3f639eb678b48bd3d37a637503278831506cd304b7a05639e67a8cbe9` |
| `afrikafx-logo-stacked-dark.svg` | SVG | `148bc03e08e495ddbfde1d5301bd6aedf136cb1a7d761c70057f59f5c1f50c60` |
| `afrikafx-logo-stacked.svg` | SVG | `2fd56487c7e7cef63f42fc4822492ac4b47b3faac1786572351e5eb0cb35b9a7` |
| `afrikafx-symbol-dark.svg` | SVG | `92863e52f6b4ab8397d90f143d3280796433b6bf086a3537d79580f7a1925130` |
| `afrikafx-symbol-small.svg` | SVG | `98895b04f9b37da40911d41131144763b0749f594e3251d7f5f2edcfc2376e4c` |
| `afrikafx-symbol.svg` | SVG | `356bf8f617e38884ec4c9c0b7ebb842d5a95d7c2086e2ff7362f08aaacef2dda` |
| `afrikafx-app-icon-180.png` | PNG | `b0b04290b4723d55534eabf0b9cb218041cf70a39e173f5790661b050b0806a4` |
| `afrikafx-app-icon-192.png` | PNG | `2c61e7dc8ee37e83e283f2264694a4700510256a58324be8dd5600584d7e49cf` |
| `afrikafx-app-icon-512.png` | PNG | `8847f24faf129b5db14f9a0ca44ac8413690174dadc9facec3237debe0b5d430` |
| `afrikafx-favicon-16.png` | PNG | `ac0bb7cf9bbe5549c26763db4d1de0a97c6f1a9ee2d2a1d2fbc64af9f4cbc4f8` |
| `afrikafx-favicon-32.png` | PNG | `310b59fb3cabab17e3b96a1f08780ebf0085031bca264a4cf822291898e6bfcf` |
| `afrikafx-logo-dark-1700.png` | PNG | `a81d54494686fffb3bdfc2b7096288529e13f5ef6f8807fce003d86f6b92c346` |
| `afrikafx-logo-primary-1700.png` | PNG | `f6c3f8c3c7c74e7e38d493f9ee7a127bde6c0fedc08fab76057331d6a3e4d67c` |
| `afrikafx-symbol-512.png` | PNG | `725c99d03595caf765fa6ef07a6aa64d656330c1d3500ac720a23b2f61298dbb` |

## Fonts (S2-15b-2 #280)
| Family | Use | File in this repository | Version | SHA-256 | Source |
|---|---|---|---|---|---|
| Inter | Interface text, tables, figures | `web/src/app/fonts/inter/InterVariable.woff2` | 4.1 (name table: 4.001) | `693b77d4f32ee9b8bfc995589b5fad5e99adf2832738661f5402f9978429a8e3` | Release v4.1 of github.com/rsms/inter, `Inter-4.1.zip` (`9883fdd4a49d4fb66bd8177ba6625ef9a64aa45899767dde3d36aa425756b11e`), `web/InterVariable.woff2` |
| Space Grotesk | Page titles and section headings | `web/src/app/fonts/space-grotesk/SpaceGrotesk-Variable.woff2` | 2.0.0 (name table: 2.000) | `8e085aa438094f11487a836652edd5c054fa6a96f63fc7c282105ee3a4b08c07` | Release 2.0.0 of github.com/floriankarsten/space-grotesk, `SpaceGrotesk-2.0.0.zip` (`53b415577d4139248555300710bea0d268c7a5be67b93de53b716a9736cabffd`), `woff2/SpaceGrotesk[wght].woff2` (renamed, bytes unchanged) |

- **Licence:** both SIL Open Font License 1.1. Each family's own licence file is beside it as `OFL.txt`. Copyright 2016 The Inter Project Authors; Copyright 2020 The Space Grotesk Project Authors.
- **Reserved Font Name:** neither licence file declares one (checked 25 Dec 2026). The files are not subset or changed in any way.
- **Tabular figures:** both files contain the `tnum` feature.
- Fonts are served by the application itself; no font is loaded from another host. `web/src/fonts.test.ts` checks the hashes above, the licences and the security policy.
