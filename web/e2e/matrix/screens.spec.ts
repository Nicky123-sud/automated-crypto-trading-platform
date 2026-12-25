// The screenshot matrix (S2-15f, #288). A changed picture fails until its baseline is updated in a
// commit of its own: docs/development/BROWSER_TESTS.md.
import { expect, test } from "@playwright/test";

import { STATES } from "../fixtures/answers";
import { openLogin, openScreen, SCREENS } from "./open";

const WIDTHS = [375, 768, 1024, 1440];

for (const scheme of ["dark", "light"] as const) {
  test.describe(scheme, () => {
    test.use({ colorScheme: scheme });

    test("login", async ({ page }) => {
      for (const width of WIDTHS) {
        await page.setViewportSize({ width, height: 900 });
        await openLogin(page);
        await expect.soft(page).toHaveScreenshot(`login-${width}-${scheme}.png`);
      }
    });

    for (const screen of SCREENS) {
      for (const state of STATES) {
        test(`${screen.name}, ${state}`, async ({ page }) => {
          for (const width of WIDTHS) {
            await page.setViewportSize({ width, height: 900 });
            await openScreen(page, screen, state);
            await expect
              .soft(page)
              .toHaveScreenshot(`${screen.name}-${state}-${width}-${scheme}.png`, { fullPage: true });
          }
        });
      }
    }
  });
}
