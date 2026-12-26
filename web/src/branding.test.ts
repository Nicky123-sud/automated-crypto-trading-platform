/** S2-15a (#281): the logo files are safe to serve, registered, and reachable from the sign-in page. */
import { createHash } from "node:crypto";
import { readdirSync, readFileSync } from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

import { describe, expect, it } from "vitest";

const WEB = fileURLToPath(new URL("..", import.meta.url));
const FOLDER = path.join(WEB, "public/branding");
const REGISTER = readFileSync(path.join(WEB, "../docs/brand/ASSET_REGISTER.md"), "utf8");
const files = readdirSync(FOLDER);
const svgs = files.filter((f) => f.endsWith(".svg"));
const pngs = files.filter((f) => f.endsWith(".png"));

const ELEMENTS = new Set(["svg", "title", "g", "path", "rect", "mask"]);
const ATTRIBUTES = new Set([
  "xmlns", "viewBox", "role", "aria-label", "d", "fill", "transform", "x", "y", "width", "height", "rx",
  "id", "mask", "maskUnits",
]);

/** What makes an SVG unsafe or unregistered here; an allow-list, so an unknown thing is a problem. */
function problems(svg: string): string[] {
  const found: string[] = [];
  if (/<[!?]/.test(svg)) found.push("declaration, comment or CDATA");
  if (!/^<svg [^>]*viewBox="0 0 [\d.]+ [\d.]+"/.test(svg)) found.push("no viewBox");
  if (!/<title>AfrikaFX[^<]*<\/title>/.test(svg)) found.push("no title");
  for (const [, name = "", rest = ""] of svg.matchAll(/<([^\s/>!?]+)([^>]*)>/g)) {
    if (!ELEMENTS.has(name)) found.push(`element ${name}`);
    for (const [, attribute = "", value = ""] of rest.matchAll(/([^\s=/]+)\s*=\s*["']([^"']*)["']/g)) {
      if (!ATTRIBUTES.has(attribute)) found.push(`attribute ${attribute}`);
      // The one-colour logos cut their bars out with a mask defined in the same file.
      if (attribute === "mask" && value === "url(#m)") continue;
      if (attribute !== "xmlns" && /url\(|:/i.test(value)) found.push(`value of ${attribute}`);
    }
  }
  return found;
}

describe("logo files", () => {
  it("are the approved set, and nothing else is in the folder", () => {
    expect([svgs.length, pngs.length, files.length]).toEqual([13, 5, 18]);
  });

  it.each(svgs)("%s is safe", (file) => {
    expect(problems(readFileSync(path.join(FOLDER, file), "utf8"))).toEqual([]);
  });

  it.each([
    ["a script", "<script>x</script>"],
    ["an image", '<image width="1"/>'],
    ["an external link", '<path href="https://example.invalid"/>'],
    ["a namespaced link", '<path xlink:href="#a"/>'],
    ["an event handler", '<path onload="x"/>'],
    ["a filter", '<filter id="a"/>'],
    ["a gradient", "<linearGradient/>"],
    ["a gradient by reference", '<path fill="url(#a)"/>'],
    ["a mask from elsewhere", '<g mask="url(https://example.invalid#m)"/>'],
    ["a style", "<style>a{}</style>"],
    ["embedded metadata", "<metadata/>"],
    ["an entity", "<!DOCTYPE svg>"],
  ])("%s is refused", (_name, part) => {
    expect(problems(`<svg viewBox="0 0 1 1"><title>AfrikaFX</title>${part}</svg>`)).not.toEqual([]);
  });

  it("a missing viewBox or title is refused", () => {
    expect(problems("<svg ><title>AfrikaFX</title></svg>")).toEqual(["no viewBox"]);
    expect(problems('<svg viewBox="0 0 1 1"></svg>')).toEqual(["no title"]);
  });

  it.each(pngs)("%s is a square of the size in its name", (file) => {
    const bytes = readFileSync(path.join(FOLDER, file));
    const size = Number(/-(\d+)\.png$/.exec(file)?.[1]);
    expect(bytes.subarray(1, 4).toString()).toBe("PNG");
    expect([bytes.readUInt32BE(16), bytes.readUInt32BE(20)]).toEqual([size, size]);
  });

  it.each(files)("%s is registered with its hash", (file) => {
    const hash = createHash("sha256").update(readFileSync(path.join(FOLDER, file))).digest("hex");
    expect(REGISTER).toContain(`| \`${file}\` | \`${hash}\` |`);
  });
});

describe("serving", () => {
  it("no page links to /branding or /icon, which the sign-in gate would redirect", () => {
    const source = readdirSync(path.join(WEB, "src"), { recursive: true, encoding: "utf8" });
    expect(source.filter((f) => /^app\/(icon|apple-icon|favicon)\./.test(f))).toEqual([]);
    for (const file of source.filter((f) => /\.(tsx?|css)$/.test(f) && !f.includes(".test."))) {
      expect(readFileSync(path.join(WEB, "src", file), "utf8"), file).not.toMatch(/["'(]\/branding\//);
    }
  });
});
