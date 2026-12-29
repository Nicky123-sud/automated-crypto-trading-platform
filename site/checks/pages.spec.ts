// The website in a real browser (S2-27): it asks nobody else for anything, its own security policy
// blocks nothing it needs, every page passes the accessibility check on a phone and on a desktop,
// and none scrolls sideways. PICTURES=<folder> also keeps a picture of every page for the owner.
import { readdirSync } from "node:fs";
import path from "node:path";

import AxeBuilder from "@axe-core/playwright";
import { expect, test } from "@playwright/test";

const PAGES = readdirSync(path.join(import.meta.dirname, "..", "pages")).map((f) => f.replace(".html", ""));
const WCAG = ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa", "best-practice"];
const SIZES = { desktop: { width: 1280, height: 800 }, phone: { width: 390, height: 844 } };
const pictures = process.env.PICTURES;

for (const colorScheme of ["dark", "light"] as const) {
  test.describe(colorScheme, () => {
    test.use({ colorScheme });
    for (const name of PAGES) {
      test(name, async ({ page, baseURL }) => {
        const outside: string[] = [];
        const complaints: string[] = [];
        page.on("request", (r) => void (r.url().startsWith(`${baseURL}/`) ? null : outside.push(r.url())));
        page.on("console", (m) => void (m.type() === "error" ? complaints.push(m.text()) : null));
        page.on("response", (r) => void (r.ok() ? null : complaints.push(`${r.status()} ${r.url()}`)));
        await page.goto(`/${name}.html`, { waitUntil: "networkidle" });
        await page.evaluate(() => document.fonts.ready);
        expect(await page.evaluate(() => document.fonts.check('16px "Inter"') && document.fonts.check('16px "Space Grotesk"'))).toBe(true);
        for (const [size, viewport] of Object.entries(SIZES)) {
          await page.setViewportSize(viewport);
          const { violations } = await new AxeBuilder({ page }).withTags(WCAG).analyze();
          expect.soft(violations.map((v) => `${v.id}: ${v.nodes.map((n) => n.target.join(" ")).join(", ")}`)).toEqual([]);
          if (pictures) await page.screenshot({ path: path.join(pictures, `${name}-${size}-${colorScheme}.png`), fullPage: true });
        }
        for (const width of [320, 768, 1440]) {
          await page.setViewportSize({ width, height: 800 });
          expect(await page.evaluate(() => document.documentElement.scrollWidth - innerWidth), `${width} px`).toBeLessThanOrEqual(0);
        }
        expect(outside).toEqual([]);
        expect(complaints).toEqual([]);
        expect(await page.context().cookies()).toEqual([]);
      });
    }
  });
}
