/**
 * S2-15b (#279): `app/tokens.css` is the only place with a colour value, it equals the table in
 * docs/brand/DESIGN_SYSTEM.md, and every pair in that table has the contrast the table says.
 */

import { readdirSync, readFileSync } from "node:fs";
import { join, relative } from "node:path";
import { fileURLToPath } from "node:url";

import { describe, expect, it } from "vitest";

const SRC = fileURLToPath(new URL(".", import.meta.url));
const TOKENS = readFileSync(join(SRC, "app/tokens.css"), "utf8").replace(/\/\*[\s\S]*?\*\//g, "");
const GLOBALS = readFileSync(join(SRC, "app/globals.css"), "utf8");
const ALL_CSS = (readdirSync(SRC, { recursive: true }) as string[])
  .filter((f) => f.endsWith(".css") && !f.endsWith("tokens.css"))
  .map((f) => readFileSync(join(SRC, f), "utf8").replace(/\/\*[\s\S]*?\*\//g, ""))
  .join("\n");
const DESIGN = readFileSync(join(SRC, "../../docs/brand/DESIGN_SYSTEM.md"), "utf8");

/** The five pairs that miss their threshold. They are allowed as decoration only. */
const DECORATIVE_ONLY = [
  "dark --text-muted on --surface-hover",
  "light --warning on --surface",
  "light --info on --surface",
  "light --gold on --surface",
  "light --teal on --surface",
];

function declarations(css: string): Map<string, string> {
  return new Map([...css.matchAll(/(--[\w-]+):\s*([^;]+);/g)].map((m) => [m[1] ?? "", m[2] ?? ""]));
}

const LIGHT_AT = TOKENS.indexOf("@media (prefers-color-scheme: light)");
const MOTION_AT = TOKENS.indexOf("@media (prefers-reduced-motion: reduce)");
const dark = declarations(TOKENS.slice(0, LIGHT_AT));
const light = new Map([...dark, ...declarations(TOKENS.slice(LIGHT_AT, MOTION_AT))]);

/** The table names the raw brand colours without their prefix. */
const ALIASES: Record<string, string> = { "--gold": "--brand-gold", "--teal": "--brand-teal" };

function luminance(hex: string): number {
  const channel = (at: number) => {
    const c = parseInt(hex.slice(at, at + 2), 16) / 255;
    return c <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4;
  };
  return 0.2126 * channel(1) + 0.7152 * channel(3) + 0.0722 * channel(5);
}

function contrast(a: string, b: string): number {
  const [low, high] = [luminance(a), luminance(b)].sort((x, y) => x - y) as [number, number];
  return (high + 0.05) / (low + 0.05);
}

const ROW =
  /^\| (dark|light) \| `(--[\w-]+)` (#\w{6}) \| `(--[\w-]+)` (#\w{6}) \| [^|]+ \| ([\d.]+):1 \| ([\d.]+):1 \| \**(PASS|FAIL)\** \|$/gm;
const PAIRS = [...DESIGN.matchAll(ROW)].map((m) => ({
  theme: m[1] as "dark" | "light",
  fg: m[2] ?? "",
  fgHex: m[3] ?? "",
  bg: m[4] ?? "",
  bgHex: m[5] ?? "",
  needs: parseFloat(m[6] ?? ""),
  ratio: parseFloat(m[7] ?? ""),
  result: m[8],
}));

describe("contrast of every token pair", () => {
  it("covers all 108 pairs of the design system", () => {
    expect(PAIRS).toHaveLength(108);
  });

  it.each(PAIRS)("$theme $fg on $bg", ({ theme, fg, fgHex, bg, bgHex, needs, ratio, result }) => {
    const tokens = theme === "dark" ? dark : light;
    expect(tokens.get(ALIASES[fg] ?? fg)).toBe(fgHex.toLowerCase());
    expect(tokens.get(bg)).toBe(bgHex.toLowerCase());
    const measured = contrast(fgHex, bgHex);
    expect(measured).toBeCloseTo(ratio, 1);
    const allowedToFail = DECORATIVE_ONLY.includes(`${theme} ${fg} on ${bg}`);
    expect(measured >= needs).toBe(!allowedToFail);
    expect(result).toBe(allowedToFail ? "FAIL" : "PASS");
  });
});

describe("the five failing pairs stay decorative", () => {
  const rules = [...ALL_CSS.matchAll(/([^{}]+)\{([^{}]*)\}/g)].map((m) => ({
    selector: (m[1] ?? "").trim(),
    body: m[2] ?? "",
  }));

  it("no raw status or brand colour is used as text, a border or an outline", () => {
    const raw = /(?:^|[\s;])(?:color|border[\w-]*|outline[\w-]*|fill|stroke):[^;]*var\(--(?:positive|negative|warning|info|brand-gold|brand-teal)\)/;
    expect(rules.filter((r) => raw.test(r.body)).map((r) => r.selector)).toEqual([]);
  });

  it("muted text is not set on the hover surface", () => {
    const both = rules.filter(
      (r) => r.body.includes("var(--surface-hover)") && r.body.includes("var(--text-muted)"),
    );
    expect(both.map((r) => r.selector)).toEqual([]);
  });
});

describe("one source of truth", () => {
  it("has no colour value outside tokens.css", () => {
    const files = (readdirSync(SRC, { recursive: true }) as string[])
      .map((f) => join(SRC, f))
      .filter((f) => /\.(css|ts|tsx)$/.test(f) && !/\.test\.tsx?$/.test(f))
      .filter((f) => relative(SRC, f) !== join("app", "tokens.css"));
    expect(files.length).toBeGreaterThan(20); // the walk found the sources
    const hex = /["'\s:(,]#(?:[0-9a-f]{8}|[0-9a-f]{6}|[0-9a-f]{3,4})\b(?!\))|\b(?:rgba?|hsla?|oklch)\(/i;
    const code = (f: string) => readFileSync(f, "utf8").replace(/\/\*[\s\S]*?\*\/|\/\/.*$/gm, "");
    expect(files.filter((f) => hex.test(code(f))).map((f) => relative(SRC, f))).toEqual([]);
  });

  it("uses only tokens that exist", () => {
    const used = [...`${ALL_CSS}${TOKENS}`.matchAll(/var\((--[\w-]+)/g)].map((m) => m[1] ?? "");
    const fonts = ["--font-inter", "--font-space-grotesk"]; // set by next/font in layout.tsx
    expect(used.filter((name) => !dark.has(name) && !fonts.includes(name))).toEqual([]);
  });

  it("every light colour also exists in the dark default", () => {
    expect([...light.keys()].filter((name) => !dark.has(name))).toEqual([]);
  });
});

describe("theme and motion", () => {
  it("is dark by default and light only when the system asks for it", () => {
    expect(TOKENS.slice(0, LIGHT_AT)).toContain("color-scheme: dark;");
    expect(TOKENS.slice(LIGHT_AT)).toContain("color-scheme: light;");
  });

  it("switches motion off when the user asks for less", () => {
    expect(TOKENS.slice(MOTION_AT)).toMatch(/--motion-fast: 0ms;[\s\S]*--motion-slow: 0ms;/);
    expect(GLOBALS).toMatch(/prefers-reduced-motion: reduce\)[\s\S]*transition: none !important;/);
  });

  it.each([".tile .value", ".metrics dd", ".data-table .num", ".facts dd"])("%s uses tabular figures", (selector) => {
    const own = ALL_CSS.split("}").filter((rule) => {
      const names = rule.split("{").at(-2)?.split(",") ?? [];
      return names.some((name) => name.trim() === selector);
    });
    expect(own.join("")).toContain("font-variant-numeric: tabular-nums");
  });
});
