/**
 * S2-15b-2 (#280): the font files are exactly the ones in the asset register, each beside its
 * licence, and nothing asks another host for a font.
 */

import { createHash } from "node:crypto";
import { readdirSync, readFileSync } from "node:fs";
import { dirname, join, relative } from "node:path";
import { fileURLToPath } from "node:url";

import { describe, expect, it } from "vitest";

import { securityHeaders } from "./proxy";

const SRC = fileURLToPath(new URL(".", import.meta.url));
const REPO = join(SRC, "../..");
const REGISTER = readFileSync(join(REPO, "docs/brand/ASSET_REGISTER.md"), "utf8");
const FILES = (readdirSync(SRC, { recursive: true }) as string[]).map((f) => join(SRC, f));
const FONTS = FILES.filter((f) => /\.(woff2?|ttf|otf|eot)$/i.test(f));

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

  it("no source file names a font service, and the CSP allows only this site's fonts", () => {
    const text = FILES.filter((f) => /\.(css|ts|tsx)$/.test(f) && !/\.test\.tsx?$/.test(f));
    const remote = /fonts\.googleapis|fonts\.gstatic|next\/font\/google|rsms\.me/;
    expect(text.filter((f) => remote.test(readFileSync(f, "utf8")))).toEqual([]);
    expect(securityHeaders("n", "production")["Content-Security-Policy"]).toContain("; font-src 'self';");
  });
});
