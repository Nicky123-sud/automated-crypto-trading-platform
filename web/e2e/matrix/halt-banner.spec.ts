// The halt banner while a person moves between pages, with made-up answers: exactly one while an
// account is halted, and none once the halt is lifted. Two parts of <main> once had the same React
// key, so an old banner (or "Checking the halt state…") stayed on screen until a reload.
import { expect, test, type Page } from "@playwright/test";

import { answer, type FixtureState } from "../fixtures/answers";
import { openScreen, SCREENS } from "./open";

const overview = SCREENS.find((s) => s.name === "overview");

async function goTo(page: Page, name: string): Promise<void> {
  const link = page.getByRole("navigation", { name: "Main" }).getByRole("link", { name, exact: true });
  await link.click();
  await expect(link).toHaveAttribute("aria-current", "page");
  // The answers are in, so nothing below passes only because a banner is not there yet.
  await page.waitForLoadState("networkidle");
}

for (const [from, to] of [["halted", "ready"], ["ready", "halted"]] as const) {
  test(`halt banner: ${from}, then ${to}, never shows an old state next to the new one`, async ({ page }) => {
    if (overview === undefined) throw new Error("no overview screen");
    await openScreen(page, overview, from);
    let state: FixtureState = from;
    await page.route("**/api/v1/halt", (route) =>
      route.fulfill({ json: answer(new URL(route.request().url()), state, "viewer") as object }),
    );
    const banner = page.getByRole("main").getByLabel("Halt state");
    const checking = page.getByText("Checking the halt state…");
    const expectBanners = async () => {
      await expect(checking).toHaveCount(0);
      await expect(banner).toHaveCount(state === "halted" ? 1 : 0);
      if (state === "halted") await expect(banner).toContainText("Account: HALTED");
    };

    for (const name of ["Orders", "Strategies"]) {
      await goTo(page, name);
      await expectBanners();
    }
    state = to;
    await goTo(page, "Overview");
    await expect(banner).toHaveCount(1); // the Overview always shows its own
    await expect(banner).toContainText(to === "halted" ? "Account: HALTED" : "Account: not halted");
    for (const name of ["Orders", "Strategies"]) {
      await goTo(page, name);
      await expectBanners();
    }
  });
}
