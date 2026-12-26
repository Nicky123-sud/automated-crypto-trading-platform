// TD-31 (#254): user C changes their password in one browser, which ends the other one. The old
// password is put back at the end, because the next browser's run signs in with it.
import { randomBytes } from "node:crypto";

import { expect, test, type Page } from "@playwright/test";

import { authRoom, freshCode, signIn, submitPassword } from "./session";
import { passwordUser } from "./users";

const user = passwordUser();

async function change(page: Page, current: string, next: string): Promise<void> {
  await page.getByLabel("Current password").fill(current);
  await page.getByLabel(/^New password \(/).fill(next);
  await page.getByLabel("New password again").fill(next);
  await page.getByLabel("Authenticator code").fill(await freshCode(page, user));
  await authRoom(page, 2);
  await page.getByRole("button", { name: "Change password" }).click();
}

test("changing the password ends the other sessions, and the old password stops working", async ({ browser }) => {
  test.setTimeout(240_000); // five authenticator codes, each usable once
  const next = randomBytes(12).toString("hex");
  const here = await (await browser.newContext()).newPage();
  const there = await (await browser.newContext()).newPage();
  await signIn(here, user);
  await signIn(there, user);
  await here.goto("/settings");
  let changed = false;
  try {
    await change(here, "not the current password", next);
    await expect(here.getByText("The current password or the code is not right.")).toBeVisible();

    await change(here, user.password, next);
    await expect(here.getByText(/^Your password is changed\./)).toBeVisible();
    changed = true;
    await there.goto("/");
    await expect(there).toHaveURL(/\/login$/);
    await submitPassword(there, user.email, user.password);
    await expect(there.getByText("Email or password is incorrect.")).toBeVisible();
    await submitPassword(there, user.email, next);
    await expect(there.getByLabel("Authenticator code")).toBeVisible();
  } finally {
    if (changed) {
      await change(here, next, user.password);
      await expect(here.getByText("Your password is changed.")).toBeVisible();
    }
  }
  await here.context().close();
  await there.context().close();
});
