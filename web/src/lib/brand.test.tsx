/** S2-15c (#284): the product name on every page title, and no claim the brand rules forbid. */
import { readdirSync, readFileSync } from "node:fs";
import { join } from "node:path";
import { fileURLToPath } from "node:url";

import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import { Wordmark } from "@/components/Wordmark";

import { BRAND } from "./brand";

const SRC = fileURLToPath(new URL("..", import.meta.url));
const files = (readdirSync(SRC, { recursive: true }) as string[]).filter((f) => /\.tsx?$/.test(f) && !f.includes(".test."));
const read = (file: string) => readFileSync(join(SRC, file), "utf8");
const pages = files.filter((f) => f.endsWith("page.tsx"));

describe("product name", () => {
  it("the layout adds the name to every page title", () => {
    expect(BRAND.name).toBe("AfrikaFX");
    expect(read("app/layout.tsx")).toContain("template: `%s · ${BRAND.name}`");
  });

  it.each(pages)("%s has its own title", (page) => {
    expect(read(page)).toMatch(/export const metadata = \{ title: "[^"·]+" \};/);
  });

  it("the old working name is gone from the screens", () => {
    for (const file of files) expect(read(file), file).not.toMatch(/trading platform/i);
  });

  it("the wordmark is read as one word", () => {
    expect(renderToStaticMarkup(<Wordmark />)).toContain('<span class="visually-hidden">AfrikaFX</span><span aria-hidden="true">');
  });

  it("no screen makes a claim from the brand guidelines' forbidden list", () => {
    const forbidden = /guaranteed (returns|execution)|risk-free|capital protected|always profitable|\bPROTECTED\b|\bregulated\b|\blicensed\b/i;
    for (const file of files) {
      const words = read(file).replace(/\/\*[\s\S]*?\*\/|\/\/.*$/gm, "");
      expect(words, file).not.toMatch(forbidden);
    }
  });
});
