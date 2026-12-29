// S2-13b (#110): invite, accept, sign in, disable and erase, through the real pages and API. The
// person invited is made up for this test, so nothing it does touches users A and B.
import { randomBytes } from "node:crypto";

import { expect, test } from "@playwright/test";

import { confirm, keyOf } from "./keys";
import { authRoom, freshCode, signIn, stateFile } from "./session";
import { platformOwner, seededUsers, type SeededUser } from "./users";

const [userA] = seededUsers();
const owner = platformOwner();

test("an invited person joins; the owner disables and then erases them", async ({ page, browser }) => {
  test.setTimeout(300_000); // four authenticator codes, each usable once
  const email = `invited-${randomBytes(6).toString("hex")}@example.invalid`;
  const password = randomBytes(12).toString("hex");
  const accountName = "E2E Ledger Papa";
  const dialog = page.getByRole("dialog");

  await signIn(page, owner);
  await keyOf(page, owner);
  await authRoom(page, 8);
  await page.getByRole("button", { name: "Open admin view" }).click();
  await dialog.getByLabel("Authenticator code").fill(await freshCode(page, owner));
  await dialog.getByRole("button", { name: "Open admin view" }).click();
  await page.getByRole("link", { name: "Users and invitations" }).click();
  await expect(page.getByRole("table", { name: "Users" })).toContainText(owner.email);

  // A wrong phrase creates nothing; the right one shows the link, once.
  await authRoom(page, 8);
  await page.getByLabel("Their email").fill(email);
  await page.getByLabel("Name of their account").fill(accountName);
  await page.getByRole("button", { name: "Create the link" }).click();
  await expect(dialog.getByText(email, { exact: true })).toBeVisible();
  await confirm(page, "platform.invite", "INVITE", "invite");
  await expect(dialog.getByText("Type INVITE exactly.")).toBeVisible();
  await confirm(page, "platform.invite", "INVITE");
  const url = await page.getByLabel("Invitation link").inputValue();
  await page.getByRole("button", { name: "I have copied it" }).click();
  await expect(page.getByLabel("Invitation link")).toHaveCount(0);

  // The invited person, in a browser of their own. The token leaves the address at once.
  const context = await browser.newContext();
  const guest = await context.newPage();
  const accept = async (address: string) => {
    await authRoom(guest, 2);
    await guest.goto("about:blank");
    await guest.goto(url);
    await guest.getByLabel("The email that was invited").fill(address);
    await guest.getByLabel(/^New password/).fill(password);
    await guest.getByLabel("The same password again").fill(password);
    expect(guest.url()).toMatch(/\/invite$/);
    await guest.getByRole("button", { name: "Create my login" }).click();
  };
  await accept(`other-${email}`);
  await expect(guest.getByText("This invitation cannot be used.")).toBeVisible();
  await accept(email);
  await expect(guest.getByText("Your login is created.")).toBeVisible();
  const uri = (await guest.getByRole("link", { name: "open it in the app" }).getAttribute("href")) ?? "";
  const invited: SeededUser = {
    label: "P",
    email,
    password,
    totp_secret: new URL(uri).searchParams.get("secret") ?? "",
    user_id: "",
    account_id: "",
    account_name: accountName,
  };
  await signIn(guest, invited);
  await expect(guest.getByText(accountName).first()).toBeVisible();
  await expect(guest.getByText(owner.account_name)).toHaveCount(0);

  // The same link again: refused, with the same words as any other refusal.
  const again = await context.newPage();
  await authRoom(again, 2);
  await again.goto(url);
  await again.getByLabel("The email that was invited").fill(email);
  await again.getByLabel(/^New password/).fill(password);
  await again.getByLabel("The same password again").fill(password);
  await again.getByRole("button", { name: "Create my login" }).click();
  await expect(again.getByText("This invitation cannot be used.")).toBeVisible();

  // S2-25: an invitation sent by mistake is withdrawn; its link is refused with the same words.
  const mistaken = `mistaken-${randomBytes(6).toString("hex")}@example.invalid`;
  const wrongName = `E2E Mistake ${randomBytes(3).toString("hex")}`;
  await authRoom(page, 8);
  await page.getByLabel("Their email").fill(mistaken);
  await page.getByLabel("Name of their account").fill(wrongName);
  await page.getByRole("button", { name: "Create the link" }).click();
  await confirm(page, "platform.invite", "INVITE");
  const deadUrl = await page.getByLabel("Invitation link").inputValue();
  await page.getByRole("button", { name: "I have copied it" }).click();
  const invitations = page.getByRole("table", { name: "Open invitations" });
  await expect(invitations).toContainText(wrongName);
  await expect(invitations).not.toContainText(accountName); // used, so not open
  await authRoom(page, 6);
  await page.getByRole("button", { name: new RegExp(`^Withdraw the invitation for ${wrongName}`) }).click();
  await confirm(page, "platform.invitation.withdraw", "WITHDRAW INVITATION");
  await expect(page.getByText(/is withdrawn\. Its link no longer works\.$/)).toBeVisible();
  await expect(page.getByRole("button", { name: new RegExp(wrongName) })).toHaveCount(0);
  await authRoom(again, 2);
  await again.goto("about:blank");
  await again.goto(deadUrl);
  await again.getByLabel("The email that was invited").fill(mistaken);
  await again.getByLabel(/^New password/).fill(password);
  await again.getByLabel("The same password again").fill(password);
  await again.getByRole("button", { name: "Create my login" }).click();
  await expect(again.getByText("This invitation cannot be used.")).toBeVisible();

  // Disabled: their next request is refused.
  await authRoom(page, 9);
  await page.reload();
  await page.getByRole("button", { name: `Disable ${email}` }).click();
  await confirm(page, "platform.user.disable", "DISABLE USER");
  await expect(page.getByText(`${email} is disabled and signed out.`)).toBeVisible();
  expect((await guest.request.get("/api/v1/auth/session")).status()).toBe(401);

  // Erased: refused without a confirmation and with the wrong phrase, then done.
  await authRoom(page, 9);
  const row = page.getByRole("row", { name: new RegExp(email) });
  await row.getByRole("button", { name: `Erase ${email}` }).click();
  await expect(dialog.getByText(/pending legal review/)).toBeVisible();
  const id = (await dialog.getByText(/^[0-9a-f]{8}-[0-9a-f-]{27}$/).textContent()) ?? "";
  const { csrf } = (await (await page.request.get("/api/v1/auth/csrf")).json()) as { csrf: string };
  const bare = await page.request.post(`/api/v1/admin/users/${id}/erase`, {
    headers: { "X-CSRF-Token": csrf, Origin: new URL(page.url()).origin, "Idempotency-Key": crypto.randomUUID() },
    data: { payload: { user_id: id }, step_up: null },
  });
  expect(bare.ok()).toBe(false);
  await confirm(page, "user.erase", "ERASE USER", "ERASE");
  await expect(dialog.getByText("Type ERASE USER exactly.")).toBeVisible();
  await confirm(page, "user.erase", "ERASE USER");
  await expect(page.getByText(/^The user's personal data is erased\. Write down this reference: [0-9a-f-]{36}$/)).toBeVisible();
  await expect(page.getByText(email)).toHaveCount(0);
  await expect(page.getByText(`Erased user ${id.slice(0, 8)}`)).toBeVisible();
  await context.close();
});

test.describe("an account-only user", () => {
  test.use({ storageState: stateFile(userA) });

  test("sees none of the owner's actions, and the API refuses the list", async ({ page }) => {
    await authRoom(page, 4);
    await page.goto("/users");
    await expect(page.getByText("Users are managed in the admin view.")).toBeVisible();
    await expect(page.getByRole("link", { name: "Users and invitations" })).toHaveCount(0);
    await expect(page.getByRole("button", { name: /Create the link|Disable|Erase/ })).toHaveCount(0);
    expect((await page.request.get("/api/v1/platform/users")).status()).toBe(403);
  });
});
