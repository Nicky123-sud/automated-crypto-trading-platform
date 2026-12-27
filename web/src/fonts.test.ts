/**
 * S2-15b-2 (#280): the font files are exactly the ones in the asset register, each beside its
 * licence, and nothing asks another host for a font. Every sign the pages use is in Inter (S2-15f):
 * a sign from a fallback font has another shape and width on each computer.
 */

import { createHash } from "node:crypto";
import { readdirSync, readFileSync } from "node:fs";
import { dirname, join, relative } from "node:path";
import { fileURLToPath } from "node:url";
import { brotliDecompressSync } from "node:zlib";

import { describe, expect, it } from "vitest";

import { securityHeaders } from "./proxy";

const SRC = fileURLToPath(new URL(".", import.meta.url));
const REPO = join(SRC, "../..");
const REGISTER = readFileSync(join(REPO, "docs/brand/ASSET_REGISTER.md"), "utf8");
const FILES = (readdirSync(SRC, { recursive: true }) as string[]).map((f) => join(SRC, f));
const FONTS = FILES.filter((f) => /\.(woff2?|ttf|otf|eot)$/i.test(f));

/** The characters of a WOFF2 file: its table directory (W3C WOFF2, section 4.1), then `cmap` format 12. */
function characters(file: string): (code: number) => boolean {
  const data = readFileSync(file);
  let at = 48;
  const base128 = () => {
    let value = 0;
    let byte: number;
    do {
      byte = data.readUInt8(at++);
      value = value * 128 + (byte & 127);
    } while (byte & 128);
    return value;
  };
  let start = 0;
  let cmap = -1;
  for (let table = data.readUInt16BE(12); table > 0; table--) {
    const flags = data.readUInt8(at++);
    const known = flags & 63;
    if (known === 63) at += 4;
    let length = base128();
    // glyf (10) and loca (11) are stored in another form unless their version is 3; others if not 0.
    if (known === 10 || known === 11 ? flags >> 6 !== 3 : flags >> 6 !== 0) length = base128();
    if (known === 0) cmap = start;
    start += length;
  }
  const tables = brotliDecompressSync(data.subarray(at, at + data.readUInt32BE(20)));
  const subtables = Array.from({ length: tables.readUInt16BE(cmap + 2) }, (_, i) => cmap + tables.readUInt32BE(cmap + 8 + i * 8));
  const full = subtables.find((offset) => tables.readUInt16BE(offset) === 12);
  if (full === undefined) throw new Error("no cmap of format 12");
  const groups = Array.from({ length: tables.readUInt32BE(full + 12) }, (_, i) => full + 16 + i * 12);
  return (code) => groups.some((g) => code >= tables.readUInt32BE(g) && code <= tables.readUInt32BE(g + 4));
}

describe("self-hosted fonts", () => {
  it("are only the two approved files", () => {
    expect(FONTS.map((f) => relative(SRC, f)).sort()).toEqual([
      "app/fonts/inter/InterVariable.woff2",
      "app/fonts/space-grotesk/SpaceGrotesk-Variable.woff2",
    ]);
  });

  it.each(FONTS)("%s has its hash in the asset register and its licence beside it", (file) => {
    const hash = createHash("sha256").update(readFileSync(file)).digest("hex");
    const row = REGISTER.split("\n").find((line) => line.includes(relative(REPO, file)));
    expect(row).toContain(hash);
    const licence = readFileSync(join(dirname(file), "OFL.txt"), "utf8");
    expect(licence).toContain("SIL OPEN FONT LICENSE Version 1.1");
  });

  it("hold every sign that a page can show", () => {
    const has = characters(join(SRC, "app/fonts/inter/InterVariable.woff2"));
    const missing = (text: string) => [...new Set(text)].filter((c) => c > "~" && !has(c.codePointAt(0) ?? 0));
    expect(missing("●■▲◆✓↺")).toEqual([]);
    expect(missing("◷")).toEqual(["◷"]);
    const pages = FILES.filter((f) => /\.(css|ts|tsx)$/.test(f) && !/\.test\.tsx?$/.test(f));
    expect(pages.flatMap((f) => missing(readFileSync(f, "utf8")).map((c) => `${relative(SRC, f)}: ${c}`))).toEqual([]);
  });

  it("no source file names a font service, and the CSP allows only this site's fonts", () => {
    const text = FILES.filter((f) => /\.(css|ts|tsx)$/.test(f) && !/\.test\.tsx?$/.test(f));
    const remote = /fonts\.googleapis|fonts\.gstatic|next\/font\/google|rsms\.me/;
    expect(text.filter((f) => remote.test(readFileSync(f, "utf8")))).toEqual([]);
    expect(securityHeaders("n", "production")["Content-Security-Policy"]).toContain("; font-src 'self';");
  });
});
