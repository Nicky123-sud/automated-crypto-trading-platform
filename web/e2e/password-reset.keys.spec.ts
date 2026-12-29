// TD-54 (#381): the platform owner makes a one-time link; user C sets a new password with it. A
// second link puts C's password back, because later tests sign in with it.
import { randomBytes } from "node:crypto";

import { expect, test, type Page } from "@playwright/test";

import { confirm, keyOf } from "./keys";
import { authRoom, freshCode, signIn, submitPassword } from "./session";
import { passwordUser, platformOwner } from "./users";

const owner = platformOwner();
const user = passwordUser();
const REFUSED = /^That did not work\. Check your email/;

async function makeLink(page: Page): Promise<string> {
  await authRoom(page, 6);
  await page.getByRole("button", { name: `Reset password of ${user.email}` }).click();
  await confirm(page, "platform.user.password_reset", "RESET PASSWORD");
  const url = await page.getByLabel("Password-reset link", { exact: true }).inputValue();
  await page.getByRole("button", { name: "I have copied it" }).click();
  return url;
}

async function useLink(page: Page, url: string, password: string, code: string): Promise<void> {
  await authRoom(page, 2);
  await page.goto("about:blank");
  await page.goto(url);
  await page.getByLabel("Your email").fill(user.email);
  await page.getByLabel(/^New password/).fill(password);
  await page.getByLabel("The same password again").fill(password);
  await page.getByLabel("Authenticator code").fill(code);
  expect(page.url()).toMatch(/\/reset$/);
  await page.getByRole("button", { name: "Set the new password" }).click();
}

test("a forgotten password: the owner's link and the person's own code set a new one", async ({ page, browser }) => {
  test.setTimeout(420_000); // measured at 4.5 minutes: five authenticator codes, each usable once
  const next = randomBytes(12).toString("hex");
  const dialog = page.getByRole("dialog");
  await signIn(page, owner);
  await keyOf(page, owner);
  await authRoom(page, 8);
  await page.getByRole("button", { name: "Open admin view" }).click();
  await dialog.getByLabel("Authenticator code").fill(await freshCode(page, owner));
  await dialog.getByRole("button", { name: "Open admin view" }).click();
  await page.getByRole("link", { name: "Users and invitations" }).click();

  const context = await browser.newContext();
  const guest = await context.newPage();
  await guest.goto("/login");
  await expect(guest.getByRole("link", { name: "Forgot password?" })).toBeVisible(); // S6-18: email is on

  const url = await makeLink(page);
  await useLink(guest, url, next, "000000");
  await expect(guest.getByText(REFUSED)).toBeVisible();
  await useLink(guest, url, next, await freshCode(guest, user));
  await expect(guest.getByText(/^Your password is changed/)).toBeVisible();
  try {
    await useLink(guest, url, next, "000000"); // the same link again
    await expect(guest.getByText(REFUSED)).toBeVisible();
    await submitPassword(guest, user.email, user.password);
    await expect(guest.getByText("Email or password is incorrect.")).toBeVisible();
    await submitPassword(guest, user.email, next);
    await expect(guest.getByLabel("Authenticator code")).toBeVisible();
  } finally {
    await useLink(guest, await makeLink(page), user.password, await freshCode(guest, user));
    await expect(guest.getByText(/^Your password is changed/)).toBeVisible();
  }
  await context.close();
});
