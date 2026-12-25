// S2-05b (#221): register two keys, confirm with one, and every refusal, through the real pages and
// API. See keys.ts for the software security keys.
import { expect, test, type Page } from "@playwright/test";

import { confirm, TestKeys } from "./keys";
import { authRoom, freshCode, stateFile } from "./session";
import { seededUsers } from "./users";

const [userA] = seededUsers();
test.use({ storageState: stateFile(userA) });

const KEYS = "**/api/v1/webauthn/credentials";
const CHALLENGE = "**/api/v1/owner/challenge";

async function addKey(page: Page, label: string): Promise<void> {
  await page.getByLabel("Name for this key").fill(label);
  await page.getByLabel("Authenticator code").fill(await freshCode(page, userA));
  await page.getByRole("button", { name: "Continue" }).click();
}

test("security keys: register, back up, confirm, and every refusal", async ({ page }) => {
  test.setTimeout(150_000); // each new key needs a new authenticator code
  const keys = await TestKeys.on(page);
  const active = page.getByRole("region", { name: "Active keys" });
  const dialog = page.getByRole("dialog");

  // The first key needs an authenticator code, and the page asks for a backup.
  await authRoom(page, 6);
  await page.goto("/security-keys");
  await expect(page.getByText("You have no active security key.")).toBeVisible();
  const first = await keys.plugIn();
  await addKey(page, "Desk key");
  await page.getByRole("button", { name: "Register the new key" }).click();
  await expect(page.getByText("Desk key is registered.")).toBeVisible();
  await expect(page.getByText("You have no backup key.")).toBeVisible();
  await expect(page.getByRole("button", { name: "Revoke Desk key" })).toHaveCount(0);

  // The backup key also needs a confirmation with the first one.
  await authRoom(page, 7);
  await addKey(page, "Spare key");
  await confirm(page, "webauthn.register", "ADD KEY");
  await expect(dialog).toHaveCount(0);
  const second = await keys.plugIn();
  await page.getByRole("button", { name: "Register the new key" }).click();
  await expect(page.getByText("Spare key is registered.")).toBeVisible();
  await expect(page.getByText("You have no backup key.")).toHaveCount(0);

  // A wrong phrase is refused on the page, and by the API when the page is bypassed.
  await authRoom(page, 6);
  await page.getByRole("button", { name: "Revoke Desk key" }).click();
  await expect(dialog.getByText("Desk key", { exact: true })).toBeVisible();
  await confirm(page, "webauthn.revoke", "REVOKE KEY", "revoke key");
  await expect(dialog.getByText("Type REVOKE KEY exactly.")).toBeVisible();
  await page.route("**/revoke", async (route) => {
    const body = route.request().postDataJSON() as { step_up: { confirmation: string } };
    body.step_up.confirmation = "revoke key";
    await route.continue({ postData: JSON.stringify(body) });
  });
  await confirm(page, "webauthn.revoke", "REVOKE KEY");
  await expect(dialog.getByText("The phrase was not typed exactly.")).toBeVisible();
  await page.unroute("**/revoke");

  // The right phrase and the spare key revoke the first key.
  await authRoom(page, 4);
  const before = await page.request.get("/api/v1/webauthn/credentials");
  const asBefore = await before.text();
  await confirm(page, "webauthn.revoke", "REVOKE KEY");
  await expect(page.getByText("Desk key is revoked.")).toBeVisible();
  await expect(active.getByRole("heading")).toHaveText(["Active keys", "Spare key"]);
  await expect(page.getByRole("region", { name: "Revoked keys" })).toContainText("Desk key");
  await expect(page.getByRole("button", { name: /^Revoke/ })).toHaveCount(0);

  // The revoked key still signs, but the API refuses it. (The page never offers it, so the test
  // puts its id back into the browser's options.)
  await authRoom(page, 6);
  const revoked = (JSON.parse(asBefore) as { id: string; label: string }[]).find((k) => k.label === "Desk key");
  await keys.use(first);
  await page.route(CHALLENGE, async (route) => {
    const response = await route.fetch();
    const body = (await response.json()) as { options: { allowCredentials: object[] } };
    body.options.allowCredentials = [{ id: revoked?.id, type: "public-key" }];
    await route.fulfill({ response, json: body });
  });
  await addKey(page, "Third key");
  await confirm(page, "webauthn.register", "ADD KEY");
  await expect(dialog.getByText("The confirmation was refused")).toBeVisible();
  // A refusal asks for a new challenge: let that request finish before its route goes away.
  await expect(dialog.getByText("ADD KEY", { exact: true })).toBeVisible();
  await page.unroute(CHALLENGE);
  await dialog.getByRole("button", { name: "Cancel" }).click();
  await expect(dialog).toHaveCount(0);

  // The last key cannot be revoked, also not from a page that still shows the old list.
  await authRoom(page, 7);
  await keys.use(second);
  await page.route(KEYS, (route) => route.fulfill({ contentType: "application/json", body: asBefore }));
  await page.reload();
  await page.getByRole("button", { name: "Revoke Spare key" }).click();
  await confirm(page, "webauthn.revoke", "REVOKE KEY");
  await expect(dialog.getByText("This is your last active key")).toBeVisible();
});
