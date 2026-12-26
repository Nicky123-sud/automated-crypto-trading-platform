// S2-14b (#111): the exchange-key screen with a real sign-in, a real challenge and a real signature.
// The PUT and DELETE themselves are answered here, not by the API: a real PUT would call the
// testnet, which CI never does (A46), and a real DELETE would stop user B's account for the other
// tests. The API's own tests cover both (api/tests/keys). The key below is generated and fake.
import { randomBytes } from "node:crypto";

import { expect, test } from "@playwright/test";

import { confirm, keyOf } from "./keys";
import { authRoom, stateFile } from "./session";
import { seededUsers } from "./users";

// User B: security.keys.spec.ts needs user A to start without a security key.
const [, userB] = seededUsers();
test.use({ storageState: stateFile(userB) });

test("exchange key: refused with the reason, saved, deleted, and the secret stays out of the page", async ({ page }) => {
  test.setTimeout(120_000);
  const apiKey = randomBytes(32).toString("hex");
  const secret = randomBytes(32).toString("hex");
  const path = `/api/v1/accounts/${userB.account_id}/exchange-key`;
  let stored = false;
  let refuse = true;
  const sent: { method: string; body: string }[] = [];
  await page.route(`**${path}`, async (route) => {
    const request = route.request();
    if (request.method() === "GET") {
      if (!stored) return route.continue(); // the API's own answer: no key
      return route.fulfill({
        json: {
          account_id: userB.account_id,
          present: true,
          source: "testnet",
          venue: "binance-spot-testnet",
          key_hint: apiKey.slice(-4),
          permissions: { canTrade: true, canWithdraw: false },
          checked_at: new Date().toISOString(),
        },
      });
    }
    sent.push({ method: request.method(), body: request.postData() ?? "" });
    if (request.method() === "PUT" && refuse) {
      const message = "The key was refused: can_withdraw must be disabled";
      return route.fulfill({ status: 422, json: { code: "key_refused", message, request_id: "e2e" } });
    }
    stored = request.method() === "PUT";
    return route.fulfill({ json: { account_id: userB.account_id, result: stored ? "created" : "deleted" } });
  });

  await keyOf(page, userB);
  const dialog = page.getByRole("dialog");
  const submit = async () => {
    await page.getByLabel("Testnet API key").fill(apiKey);
    await page.getByLabel("Testnet secret key").fill(secret);
    await page.getByRole("button", { name: "Check and save" }).click();
    await expect(dialog.getByText(apiKey.slice(-4), { exact: true })).toBeVisible();
    await expect(dialog.getByText(userB.account_name, { exact: true })).toBeVisible();
    // The form is already empty, and neither value is anywhere on the page or in its address.
    await expect(page.getByLabel("Testnet secret key")).toHaveValue("");
    expect(await page.content()).not.toContain(secret);
    expect(await page.content()).not.toContain(apiKey);
    expect(page.url()).toMatch(/\/exchange-key$/);
    await confirm(page, "account.exchange_key.put", "SAVE EXCHANGE KEY");
  };

  // Refused by the exchange check: the reason is shown and nothing is stored.
  await authRoom(page, 8);
  await page.goto("/exchange-key");
  await expect(page.getByText("No usable key is stored for this account.")).toBeVisible();
  await submit();
  await expect(page.getByText("can_withdraw must be disabled. Nothing was saved.")).toBeVisible();
  await expect(page.getByText("No usable key is stored for this account.")).toBeVisible();

  // Accepted: only the last 4 characters come back.
  await authRoom(page, 8);
  refuse = false;
  await submit();
  await expect(page.getByText("The key was accepted and saved.")).toBeVisible();
  await expect(page.getByRole("region", { name: "Stored key" })).toContainText(apiKey.slice(-4));

  // Deleted, after a warning that the account stops.
  await authRoom(page, 8);
  await page.getByRole("button", { name: "Delete this key" }).click();
  await expect(dialog.getByText("the account stops")).toBeVisible();
  await confirm(page, "account.exchange_key.delete", "DELETE EXCHANGE KEY");
  await expect(page.getByText("The key is deleted and the account is stopped.")).toBeVisible();

  expect(sent.map(({ method }) => method)).toEqual(["PUT", "PUT", "DELETE"]);
  const put = JSON.parse(sent[1]?.body ?? "{}") as { payload: object; api_key: string; secret: string };
  expect(put.payload).toEqual({ account_id: userB.account_id, api_key_hint: apiKey.slice(-4) });
  expect([put.api_key, put.secret]).toEqual([apiKey, secret]);
  const kept = await page.evaluate(() => JSON.stringify([{ ...localStorage }, { ...sessionStorage }]));
  expect(kept).toBe("[{},{}]");
});
