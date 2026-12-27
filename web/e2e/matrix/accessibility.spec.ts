// Accessibility checks on every page (S2-15f, #288): axe, the keyboard alone, and 320 px.
import AxeBuilder from "@axe-core/playwright";
import { expect, test, type Page } from "@playwright/test";

import { openLogin, openScreen, OTHER_SCREENS, SCREENS } from "./open";

const ALL = [...SCREENS, ...OTHER_SCREENS];
const WCAG = ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa", "best-practice"];

async function expectNoViolations(page: Page): Promise<void> {
  const { violations } = await new AxeBuilder({ page }).withTags(WCAG).analyze();
  expect.soft(violations.map((v) => `${v.id}: ${v.nodes.map((n) => n.target.join(" ")).join(", ")}`)).toEqual([]);
}

/** Presses Tab through the page and names every stop that shows no focus outline or is off screen. */
async function walk(page: Page): Promise<{ stops: number; expected: number; bad: string[] }> {
  const expected = await page.evaluate(() => {
    const wanted = "a[href], button:not([disabled]), input, select, summary, [tabindex='0']";
    const visible = [...document.querySelectorAll<HTMLElement>(wanted)].filter((e) => e.checkVisibility());
    visible.forEach((e, i) => (e.dataset.walk = String(i)));
    return visible.length;
  });
  // A date field has four stops of its own: month, day, year and the calendar button.
  const presses = expected + 3 * (await page.locator("input[type=date]:visible").count()) + 5;
  const seen = new Set<string>();
  const bad = new Set<string>();
  for (let i = 0; i < presses && seen.size < expected; i++) {
    await page.keyboard.press("Tab");
    const stop = await page.evaluate(() => {
      const e = document.activeElement;
      if (!(e instanceof HTMLElement) || e === document.body) return null;
      const style = getComputedStyle(e);
      const box = e.getBoundingClientRect();
      return {
        id: e.dataset.walk ?? null,
        name: `${e.tagName} ${(e.getAttribute("aria-label") ?? e.textContent ?? "").trim().slice(0, 40)}`,
        outlined: style.outlineStyle !== "none" && Number.parseFloat(style.outlineWidth) >= 2,
        onScreen: box.width > 0 && box.bottom > 0 && box.top < innerHeight && box.right > 0 && box.left < innerWidth,
      };
    });
    if (stop === null) continue;
    if (stop.id !== null) seen.add(stop.id);
    if (!stop.outlined || !stop.onScreen) bad.add(stop.name);
  }
  return { stops: seen.size, expected, bad: [...bad] };
}

for (const scheme of ["dark", "light"] as const) {
  test.describe(`axe, ${scheme}`, () => {
    test.use({ colorScheme: scheme });

    test("login", async ({ page }) => {
      await openLogin(page);
      await expectNoViolations(page);
    });

    for (const screen of ALL) {
      test(screen.name, async ({ page }) => {
        for (const [state, widths] of [["ready", [1440, 375]], ["unavailable", [375]], ["halted", [1440]]] as const) {
          await openScreen(page, screen, state);
          for (const width of widths) {
            await page.setViewportSize({ width, height: 900 });
            await expectNoViolations(page);
          }
        }
      });
    }
  });
}

test.describe("keyboard", () => {
  test("login: every control is reached and shows the focus", async ({ page }) => {
    await openLogin(page);
    const { stops, expected, bad } = await walk(page);
    expect(bad).toEqual([]);
    expect(stops).toBe(expected);
  });

  for (const screen of ALL) {
    test(`${screen.name}: every control is reached and shows the focus`, async ({ page }) => {
      for (const width of [1440, 375]) {
        await page.setViewportSize({ width, height: 900 });
        await openScreen(page, screen, "ready");
        const { stops, expected, bad } = await walk(page);
        expect(bad).toEqual([]);
        expect(stops).toBe(expected);
      }
    });
  }
});

test("320 px: no page scrolls sideways", async ({ page }) => {
  await page.setViewportSize({ width: 320, height: 700 });
  const tooWide: string[] = [];
  for (const screen of ALL) {
    for (const state of ["ready", "halted"] as const) {
      await openScreen(page, screen, state);
      const extra = await page.evaluate(() => document.documentElement.scrollWidth - innerWidth);
      if (extra > 0) tooWide.push(`${screen.name} ${state} by ${extra} px`);
    }
  }
  await openLogin(page);
  if (await page.evaluate(() => document.documentElement.scrollWidth > innerWidth)) tooWide.push("login");
  expect(tooWide).toEqual([]);
});
