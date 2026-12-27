// TD-55 (#382): a typed password can be shown, by keyboard and pointer, and is masked again whenever
// the form is sent or refused. Only the sign-in reaches the API; the other forms are refused here by
// the page itself, so no password is changed and no link is used.
import { expect, test, type Locator, type Page } from "@playwright/test";

import { authRoom, stateFile } from "./session";
import { seededUsers } from "./users";

const [userA] = seededUsers();
const show = (page: Page, label: string): Locator => page.getByRole("button", { name: `Show ${label}`, exact: true });

async function expectMasked(field: Locator, button: Locator): Promise<void> {
  await expect(field).toHaveAttribute("type", "password");
  await expect(button).toHaveAttribute("aria-pressed", "false");
}

async function expectShown(field: Locator, button: Locator): Promise<void> {
  await expect(field).toHaveAttribute("type", "text");
  await expect(button).toHaveAttribute("aria-pressed", "true");
}

test("sign-in: the password is shown by keyboard and pointer, and masked after a refusal", async ({ page }) => {
  await page.goto("/login");
  const field = page.getByLabel("Password");
  const button = show(page, "Password");
  await page.getByLabel("Email").fill("nobody@example.invalid");
  await field.fill("not-the-password-1");
  await expectMasked(field, button);

  await field.press("Tab");
  await expect(button).toBeFocused();
  await page.keyboard.press("Space");
  await expectShown(field, button);
  await page.keyboard.press("Space");
  await expectMasked(field, button);
  await button.click();
  await expectShown(field, button);
  await expect(field).toHaveValue("not-the-password-1");

  await authRoom(page, 2); // the CSRF token, then the password
  await page.getByRole("button", { name: "Continue" }).click();
  await expect(page.getByText("Email or password is incorrect.")).toBeVisible();
  await expectMasked(field, button);
});

test("sign-in: a form the browser itself refuses masks the password too", async ({ page }) => {
  await page.goto("/login");
  const field = page.getByLabel("Password");
  await field.fill("not-the-password-1");
  await show(page, "Password").click();
  await expectShown(field, show(page, "Password"));
  await page.getByRole("button", { name: "Continue" }).click(); // the email is empty
  await expectMasked(field, show(page, "Password"));
});

const NEW = "New password (at least 12 characters)";

async function chooseBadly(page: Page, repeatLabel: string, button: string): Promise<void> {
  const field = page.getByLabel(NEW);
  const repeat = page.getByLabel(repeatLabel);
  await field.fill("password1234");
  await expect(page.getByText(/^Easy to guess/)).toBeVisible();
  await field.fill("lantern-gravel-tuba-mist");
  await expect(page.getByText(/^Long, and no common pattern found/)).toBeVisible();
  await repeat.fill("lantern-gravel-tuba-mint");
  await show(page, NEW).click();
  await show(page, repeatLabel).click();
  await expectShown(field, show(page, NEW));
  await expectShown(repeat, show(page, repeatLabel));
  await page.getByRole("button", { name: button }).click();
  await expect(page.getByText(/passwords are not the same\.$/)).toBeVisible();
  await expectMasked(field, show(page, NEW));
  await expectMasked(repeat, show(page, repeatLabel));
}

for (const { path, button, code } of [
  { path: "/invite", button: "Create my login", code: false },
  { path: "/reset", button: "Set the new password", code: true },
]) {
  test(`${path}: advice while typing, and both passwords masked after a refusal`, async ({ page }) => {
    await page.goto(`${path}#token=${"A".repeat(43)}`);
    await page.getByLabel(/email/i).fill("nobody@example.invalid");
    if (code) await page.getByLabel("Authenticator code").fill("123456");
    await chooseBadly(page, "The same password again", button);
  });
}

test.describe("signed in", () => {
  test.use({ storageState: stateFile(userA) });

  test("settings: advice while typing, and every password masked after a refusal", async ({ page }) => {
    await page.goto("/settings");
    await page.getByLabel("Current password").fill("not-the-password-1");
    await show(page, "Current password").click();
    await page.getByLabel("Authenticator code").fill("123456");
    await chooseBadly(page, "New password again", "Change password");
    await expectMasked(page.getByLabel("Current password"), show(page, "Current password"));
  });
});
