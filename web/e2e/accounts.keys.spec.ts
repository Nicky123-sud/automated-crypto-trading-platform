// S2-24 (#490): the platform owner switches an account off and on, through the real pages and API.
// The account belongs to nobody the other tests use: it is made here with an invitation.
import { randomBytes } from "node:crypto";

import { expect, test } from "@playwright/test";

import { confirm, keyOf } from "./keys";
import { authRoom, freshCode, signIn, stateFile } from "./session";
import { platformOwner, seededUsers } from "./users";

const [userA] = seededUsers();
const owner = platformOwner();

test("the platform owner switches an account off and on again; its halt stays", async ({ page, browser }) => {
  test.setTimeout(240_000); // authenticator codes, each usable once
  const name = `E2E Switch ${randomBytes(3).toString("hex")}`;
  const email = `switched-${randomBytes(6).toString("hex")}@example.invalid`;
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
  await page.getByLabel("Name of their account").fill(name);
  await page.getByRole("button", { name: "Create the link" }).click();
  await confirm(page, "platform.invite", "INVITE");
  const url = await page.getByLabel("Invitation link").inputValue();
  const context = await browser.newContext();
  const guest = await context.newPage();
  await authRoom(guest, 2);
  await guest.goto(url);
  await guest.getByLabel("The email that was invited").fill(email);
  await guest.getByLabel(/^New password/).fill(password);
  await guest.getByLabel("The same password again").fill(password);
  await guest.getByRole("button", { name: "Create my login" }).click();
  await expect(guest.getByText("Your login is created.")).toBeVisible();
  await context.close();

  await authRoom(page, 9);
  await page.getByRole("link", { name: "Accounts", exact: true }).click();
  const row = page.getByRole("row", { name: new RegExp(name) });
  await expect(row).toContainText("On");
  await expect(row).toContainText(email);

  // A wrong phrase changes nothing.
  await row.getByRole("button", { name: /^Switch off/ }).click();
  await expect(dialog.getByText(/^Nothing is sold by this/)).toBeVisible();
  await confirm(page, "platform.account.disable", "DISABLE ACCOUNT", "DISABLE");
  await expect(dialog.getByText("Type DISABLE ACCOUNT exactly.")).toBeVisible();
  await confirm(page, "platform.account.disable", "DISABLE ACCOUNT");
  await expect(page.getByText(/is switched off and halted/)).toBeVisible();
  await expect(row).toContainText("Switched off");
  await expect(row).toContainText("HALTED");

  await authRoom(page, 9);
  await row.getByRole("button", { name: /^Switch on/ }).click();
  await confirm(page, "platform.account.enable", "ENABLE ACCOUNT");
  await expect(page.getByText(/is switched on\. Its halt stays/)).toBeVisible();
  await expect(row).not.toContainText("Switched off");
  await expect(row).toContainText("HALTED");
});

test.describe("an account-only user", () => {
  test.use({ storageState: stateFile(userA) });

  test("sees no account list, and the API refuses it", async ({ page }) => {
    await authRoom(page, 4);
    await page.goto("/accounts");
    await expect(page.getByText("Accounts are managed in the admin view.")).toBeVisible();
    await expect(page.getByRole("button", { name: /^Switch/ })).toHaveCount(0);
    expect((await page.request.get("/api/v1/platform/accounts")).status()).toBe(403);
  });
});
