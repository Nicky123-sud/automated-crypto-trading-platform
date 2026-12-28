// TD-68 (#448): an account owner lets somebody look, and ends it, with a real sign-in, a real
// security key and the real API. User A is the one who may look; A's own account is not touched.
import { expect, test, type APIRequestContext } from "@playwright/test";

import { confirm, keyOf } from "./keys";
import { authRoom, stateFile } from "./session";
import { seededUsers } from "./users";

const [userA, userB] = seededUsers();
test.use({ storageState: stateFile(userB) });

/** The accounts that user A may open now, as the API lists them. */
async function accountsOf(request: APIRequestContext): Promise<string[]> {
  const response = await request.get("/api/v1/auth/session");
  expect(response.status()).toBe(200);
  const { accounts } = (await response.json()) as { accounts: { account_id: string }[] };
  return accounts.map((a) => a.account_id);
}

test("read-only access: given, listed the same with and without a login, and ended", async ({ page, browser }) => {
  test.setTimeout(180_000);
  const viewer = await browser.newContext({ storageState: stateFile(userA) });
  expect(await accountsOf(viewer.request)).not.toContain(userB.account_id);

  await keyOf(page, userB);
  const list = page.getByRole("region", { name: "Access you gave" });
  const nobody = "nobody-here@example.invalid";
  await authRoom(page, 4);
  await page.goto("/read-only-access");
  await expect(list).toContainText("You gave access to nobody.");
  for (const email of [userA.email, nobody]) {
    await authRoom(page, 8);
    await page.getByLabel("The email address they sign in with").fill(email);
    await page.getByRole("button", { name: "Give access" }).click();
    await confirm(page, "account.viewer.grant", "GRANT VIEWER");
    await expect(page.getByText("Your request is recorded. The address is on the list below.")).toBeVisible();
    await expect(list.getByRole("rowheader", { name: email })).toBeVisible();
  }
  await expect(list.getByRole("rowheader")).toHaveCount(2);
  expect(await accountsOf(viewer.request)).toContain(userB.account_id);

  for (const email of [userA.email, nobody]) {
    await authRoom(page, 8);
    await list.getByRole("button", { name: `End access: ${email}` }).click();
    await confirm(page, "account.viewer.revoke", "REVOKE VIEWER");
    await expect(page.getByText("The access has ended.")).toBeVisible();
    await expect(list.getByRole("rowheader", { name: email })).toHaveCount(0);
  }
  expect(await accountsOf(viewer.request)).not.toContain(userB.account_id);
  await viewer.close();
});
