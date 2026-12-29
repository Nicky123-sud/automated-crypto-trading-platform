// TD-70 (#450): lost, link, new authenticator, sign in, through the real pages and API. The person
// is made up for this test and has a security key of their own, made of software.
import { randomBytes } from "node:crypto";

import { expect, test, type Page } from "@playwright/test";

import { confirm, keyOf, TestKeys } from "./keys";
import { authRoom, freshCode, signIn, submitPassword } from "./session";
import { platformOwner, type SeededUser } from "./users";

const owner = platformOwner();
const REFUSED = /^That did not work\./;

/** The secret behind "open it in the app" on the page that shows a new authenticator key. */
async function secretOn(page: Page): Promise<string> {
  const uri = (await page.getByRole("link", { name: "open it in the app" }).getAttribute("href")) ?? "";
  return new URL(uri).searchParams.get("secret") ?? "";
}

test("a lost authenticator is replaced with the link, the password and the person's own key", async ({ page, browser }) => {
  test.setTimeout(420_000); // seven authenticator codes, each usable once
  const email = `lost-${randomBytes(6).toString("hex")}@example.invalid`;
  const password = randomBytes(12).toString("hex");
  const dialog = page.getByRole("dialog");

  await signIn(page, owner);
  await keyOf(page, owner);
  await authRoom(page, 8);
  await page.getByRole("button", { name: "Open admin view" }).click();
  await dialog.getByLabel("Authenticator code").fill(await freshCode(page, owner));
  await dialog.getByRole("button", { name: "Open admin view" }).click();
  await page.getByRole("link", { name: "Users and invitations" }).click();
  await authRoom(page, 8);
  await page.getByLabel("Their email").fill(email);
  await page.getByLabel("Name of their account").fill("E2E Ledger Lima");
  await page.getByRole("button", { name: "Create the link" }).click();
  await confirm(page, "platform.invite", "INVITE");
  const invitation = await page.getByLabel("Invitation link").inputValue();
  await page.getByRole("button", { name: "I have copied it" }).click();

  // The person joins and registers a security key.
  const context = await browser.newContext();
  const guest = await context.newPage();
  const keys = await TestKeys.on(guest);
  await keys.plugIn();
  await authRoom(guest, 2);
  await guest.goto(invitation);
  await guest.getByLabel("The email that was invited").fill(email);
  await guest.getByLabel(/^New password/).fill(password);
  await guest.getByLabel("The same password again").fill(password);
  await guest.getByRole("button", { name: "Create my login" }).click();
  await expect(guest.getByText("Your login is created.")).toBeVisible();
  const before: SeededUser = {
    label: "L",
    email,
    password,
    totp_secret: await secretOn(guest),
    user_id: "",
    account_id: "",
    account_name: "",
  };
  await signIn(guest, before);
  await authRoom(guest, 6);
  await guest.goto("/security-keys");
  await guest.getByLabel("Name for this key").fill("Own key");
  await guest.getByLabel("Authenticator code").fill(await freshCode(guest, before));
  await guest.getByRole("button", { name: "Continue" }).click();
  await guest.getByRole("button", { name: "Register the new key" }).click();
  await expect(guest.getByText("Own key is registered.")).toBeVisible();

  // The platform owner is told what to check before the key is asked for.
  await authRoom(page, 8);
  await page.reload();
  await page.getByRole("button", { name: `New authenticator for ${email}` }).click();
  await expect(dialog.getByText(/^Speak to them, by a way you already know/)).toBeVisible();
  await confirm(page, "platform.user.totp_reset", "RESET AUTHENTICATOR");
  const link = await page.getByLabel("New-authenticator link", { exact: true }).inputValue();
  await page.getByRole("button", { name: "I have copied it" }).click();

  const details = async (secret: string) => {
    await authRoom(guest, 4); // two requests here, and two for the key
    await guest.goto("about:blank");
    await guest.goto(link);
    await guest.getByLabel("Your email").fill(email);
    await guest.getByLabel("Your password").fill(secret);
    expect(guest.url()).toMatch(/\/reset$/); // the token has left the address
    await guest.getByRole("button", { name: "Continue" }).click();
  };
  await details(randomBytes(12).toString("hex"));
  await expect(guest.getByText(REFUSED)).toBeVisible();
  await details(password);
  await expect(guest.getByText("Your login has a security key.")).toBeVisible();
  await expect(guest.getByRole("link", { name: "open it in the app" })).toHaveCount(0);
  await guest.getByRole("button", { name: "Use my security key" }).click();
  await expect(guest.getByText("This setup key is shown only now.")).toBeVisible();
  const after = { ...before, totp_secret: await secretOn(guest) };
  expect(after.totp_secret).not.toBe(before.totp_secret);

  // Nothing is replaced yet: the person's session still works. The new app's code replaces it.
  expect((await guest.request.get("/api/v1/auth/session")).status()).toBe(200);
  await authRoom(guest, 2);
  await guest.getByLabel("Code from the new app").fill(await freshCode(guest, after));
  await guest.getByRole("button", { name: "Use the new app from now on" }).click();
  await expect(guest.getByText(/^Your new authenticator app is in place\./)).toBeVisible();
  expect((await guest.request.get("/api/v1/auth/session")).status()).toBe(401);

  // The old app is refused, the new one signs in, and the person is told.
  await submitPassword(guest, email, password);
  await expect(guest.getByText("Lost your authenticator? Ask the person who invited you.")).toBeVisible();
  await authRoom(guest, 4);
  await guest.getByLabel("Authenticator code").fill(await freshCode(guest, before));
  await guest.getByRole("button", { name: "Sign in" }).click();
  await expect(guest.getByText(/^That code is not valid/)).toBeVisible();
  await guest.getByLabel("Authenticator code").fill(await freshCode(guest, after));
  await guest.getByRole("button", { name: "Sign in" }).click();
  await expect(guest.getByRole("heading", { name: /^Overview/ })).toBeVisible();
  await expect(guest.getByRole("note", { name: "Your authenticator was changed" })).toBeVisible();
  await context.close();
});
