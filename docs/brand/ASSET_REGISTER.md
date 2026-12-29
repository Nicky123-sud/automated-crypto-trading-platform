# AfrikaFX asset register

Every logo, icon and font file in this repository has a row here with its origin, author, version and licence. A file without a row may not be merged.

**State on 25 Dec 2026:** the two font files and the 18 logo and icon files are in the repository.

## What the owner allowed (D3) and what it does not cover
Owner, 15 Dec 2026, 15:14 UTC: "approve D3" ([decision register](../decision-register.md), A74).
- **Allowed in this public repository:** the original AfrikaFX logo as SVG and PNG, and the Inter and Space Grotesk font files under the SIL Open Font License 1.1, each with a row here and with the licence file (`OFL.txt`).
- **Not allowed by D3:** any other file type, font, icon set, photograph or third-party mark. Those need the owner's separate approval.
- **Not implied:** implementation, any merge, or public marketing use. Trademark and legal clearance (C1) comes first; see [BRAND_GUIDELINES.md](BRAND_GUIDELINES.md), section 5.

Because the repository is public, anyone can copy these files. Publishing them here does not give anyone a licence to use the AfrikaFX name or logo.

## Logo and icons (S2-15a #281)
| Field | Value |
|---|---|
| Folder | `web/public/branding/` |
| Origin | Original vector artwork for logo Concept 2. The Africa outline is plotted from about 100 hand-listed coastline coordinates (public geographic facts), not traced from the reference image |
| Author | Prepared by Claude for the owner, 15 and 25 Dec 2026 |
| Version | 1.0 (25 Dec 2026): draft revision 2 after the optical-kerning pass, with the wordmark of the stacked logo centred |
| Approval | The owner chose "Logo approved" on the question "Approve the final AfrikaFX logo artwork?", 25 Dec 2026, 13:13 UTC |
| Fonts inside the artwork | Space Grotesk Bold 2.000 (wordmark) and Inter Medium 4.001 (tagline), both converted to outlines. The OFL allows this |
| Licence | Owner's brand asset; no licence is granted to others |
| Provenance data | The review copies carried an embedded content-credentials block that names Claude as the provider. It is not in these files, because it is invalid once a file is edited; this table records the origin instead |

`web/src/branding.test.ts` checks each file against this table and refuses scripts, images, links, filters, gradients and embedded data.

| File | SHA-256 |
|---|---|
| `afrikafx-app-icon.svg` | `3d3c2e30aa7099de252cbdc50d6ab4bb223d706f6a11f73fc9c87ccc81c5f3db` |
| `afrikafx-favicon.svg` | `f4025c40888f3cbcc01b417862af0b065103c34f135fec4629c176a5502526a4` |
| `afrikafx-logo-dark.svg` | `4091cbd3567bb47a7f0c354ba447b61531d42883f7e55d2c886db62f6375d9b5` |
| `afrikafx-logo-light.svg` | `0786aea2306c4b39835b1fa1989a81358039ddffd850a7eb10f02b72b37b3134` |
| `afrikafx-logo-mono-black.svg` | `3d75657ba6e71250a7dcbd2e574f15ecbfe14ba0708ceabc306ce7ec180d9a7f` |
| `afrikafx-logo-mono-white.svg` | `c96d1f31414fb3aa8df2349a4aad9894362e554f84229bf56035ee3107ae4f0a` |
| `afrikafx-logo-primary.svg` | `308a8a2cd43d31d36c7f01148a1868df444cd7c807f501f434ea6abade70ee0f` |
| `afrikafx-logo-single-colour.svg` | `e9981d6b85c3c8272d20b58dfdee72842cf13fe56c191aa88464efc92d579633` |
| `afrikafx-logo-stacked-dark.svg` | `7a32b87c0492160b8fb2dad2d65f01af0858371b9a959cdb2d4d39eceb428424` |
| `afrikafx-logo-stacked.svg` | `fe01173953468a38d00671f69f6587b27caacae4128cc92c6db6bb6dcd5e4926` |
| `afrikafx-symbol-dark.svg` | `5bd50fe6d1a31d7f726a7e598494629e15b8d6ec9aa2ac8dbb579c81e0c5f83d` |
| `afrikafx-symbol-small.svg` | `a508c57ed5a031c179f739681cbe494888ba902eb9e01523d1eb03c8dd4e6d0a` |
| `afrikafx-symbol.svg` | `e81d6b2c7e3cdca25bfbc68bd1beaeac170f9d846cdeae072eaa823aaccbac39` |
| `afrikafx-app-icon-180.png` | `cdae89dc0c3a488eef570fdd84e099cc249df32614974554f4d45f9e91ee4b4e` |
| `afrikafx-app-icon-192.png` | `718bef49ec0bca920bcdee19d99f37d1109d5e41970e5536d501d56192abad94` |
| `afrikafx-app-icon-512.png` | `ed137136462eedbf511c49a1a736776ed01ab4ac939df3a20725a26a32da38ac` |
| `afrikafx-favicon-16.png` | `0e88adad5a5685b38657e765023bf5ad3d077966b1e1aaf6f911209ba3d2ca64` |
| `afrikafx-favicon-32.png` | `b2e1ba9b4b7fb18575ebd7b2a4e8209d19240082b139097c5597ee7602db2b8f` |

## Fonts (S2-15b-2 #280)
| Family | Use | File in this repository | Version | SHA-256 | Source |
|---|---|---|---|---|---|
| Inter | Interface text, tables, figures | `web/src/app/fonts/inter/InterVariable.woff2` | 4.1 (name table: 4.001) | `693b77d4f32ee9b8bfc995589b5fad5e99adf2832738661f5402f9978429a8e3` | Release v4.1 of github.com/rsms/inter, `Inter-4.1.zip` (`9883fdd4a49d4fb66bd8177ba6625ef9a64aa45899767dde3d36aa425756b11e`), `web/InterVariable.woff2` |
| Space Grotesk | Page titles and section headings | `web/src/app/fonts/space-grotesk/SpaceGrotesk-Variable.woff2` | 2.0.0 (name table: 2.000) | `8e085aa438094f11487a836652edd5c054fa6a96f63fc7c282105ee3a4b08c07` | Release 2.0.0 of github.com/floriankarsten/space-grotesk, `SpaceGrotesk-2.0.0.zip` (`53b415577d4139248555300710bea0d268c7a5be67b93de53b716a9736cabffd`), `woff2/SpaceGrotesk[wght].woff2` (renamed, bytes unchanged) |

- **Licence:** both SIL Open Font License 1.1. Each family's own licence file is beside it as `OFL.txt`. Copyright 2016 The Inter Project Authors; Copyright 2020 The Space Grotesk Project Authors.
- **Reserved Font Name:** neither licence file declares one (checked 25 Dec 2026). The files are not subset or changed in any way.
- **Tabular figures:** both files contain the `tnum` feature.
- Fonts are served by the application itself; no font is loaded from another host. `web/src/fonts.test.ts` checks the hashes above, the licences and the security policy.
- The website (S2-27) uses four of the logo files, both fonts and their licence files. `site/build.mjs` copies them into `site/dist/`, which is never committed, so no second copy is kept here.
