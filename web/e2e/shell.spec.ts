// The shell around every signed-in page (S2-15j, #283): menu, phone drawer and halt banner.
import { expect, test, type Page } from "@playwright/test";

import { authRoom, stateFile } from "./session";

test.use({ storageState: stateFile({ label: "A" }) });

async function open(page: Page): Promise<void> {
  await page.goto("/");
  await expect(page.getByRole("heading", { name: /^Overview/ })).toBeVisible();
}

test("menu: every page is a link, or says which view it belongs to", async ({ page }) => {
  await page.setViewportSize({ width: 1280, height: 800 });
  await open(page);
  const menu = page.getByRole("navigation", { name: "Main" });
  await expect(menu.getByRole("link", { name: "Overview" })).toHaveAttribute("aria-current", "page");
  await expect(menu.getByRole("link", { name: "Capital Management" })).toHaveAttribute("href", "/capital");
  await expect(menu.getByText("Research & backtests", { exact: true })).toBeVisible();
  await expect(menu.getByRole("link", { name: /Research & backtests/ })).toHaveCount(0);
  await expect(menu.getByText("planned", { exact: false })).toHaveCount(0);
});

test("halt: the banner is on the other pages too", async ({ page }) => {
  await page.setViewportSize({ width: 1280, height: 800 });
  await open(page);
  const menu = page.getByRole("navigation", { name: "Main" });
  await authRoom(page, 3); // orders, fills and the "not trading" reasons
  for (const name of ["Orders", "Not trading because"]) {
    await menu.getByRole("link", { name }).click();
    await expect(menu.getByRole("link", { name })).toHaveAttribute("aria-current", "page");
    await expect(page.getByRole("alert", { name: "Halt state" })).toContainText("Account: HALTED");
  }
});

test("phone: the menu drawer keeps the focus, closes on Escape and gives the focus back", async ({ page }) => {
  await page.setViewportSize({ width: 320, height: 700 });
  await open(page);
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true);

  const opener = page.getByRole("button", { name: "Open the menu" });
  await opener.focus();
  await page.keyboard.press("Enter");
  const drawer = page.getByRole("dialog", { name: "Menu" });
  await expect(drawer).toBeVisible();
  for (let i = 0; i < 12; i++) {
    await page.keyboard.press("Tab");
    // The browser's own toolbar may take a turn (then the body is active); the page behind may not.
    expect(
      await page.evaluate(() => document.activeElement === document.body || !!document.activeElement?.closest("dialog")),
    ).toBe(true);
  }
  await page.keyboard.press("Escape");
  await expect(drawer).toBeHidden();
  await expect(opener).toBeFocused();
});
