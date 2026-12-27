// S3-09b (#55): propose and approve with a security key, through the real pages and API. A new account
// starts stopped, so the API must refuse this approval; only then are the later answers (approved,
// waiting, cancelled, in force, withdrawn) given by the test. The API's own tests cover those (api/tests/strategies).
// The strategy and its numbers are made up. Nothing here is ever in force.
import { expect, test } from "@playwright/test";

import { confirm, keyOf } from "./keys";
import { authRoom, stateFile } from "./session";
import { seededUsers } from "./users";

const [, userB] = seededUsers();
test.use({ storageState: stateFile(userB) });

test("strategies: a risk limit is refused, a changed list and a stopped account stop the approval, then approve, cancel and withdraw", async ({ page }) => {
  test.setTimeout(200_000);
  await keyOf(page, userB);
  const current = page.getByRole("region", { name: "Current configurations" });
  const dialog = page.getByRole("dialog");
  const form = page.getByRole("region", { name: "Propose a configuration" });

  await authRoom(page, 10);
  await page.goto("/strategies");
  await expect(page.getByText("No configuration is in force")).toBeVisible();
  await form.getByLabel("Strategy").fill("e2e_strategy");
  await form.getByLabel("BTC/USDT").check();
  await form.getByLabel("Candle size").selectOption("1h");
  await form.getByLabel("Largest share of equity").fill("0.1");
  await form.getByLabel("Parameters").fill("leverage = 3");
  await form.getByRole("button", { name: "Propose" }).click();
  await expect(form.getByText("leverage is a risk limit")).toBeVisible();

  // Accepted, and without effect: the bot still has nothing in force.
  await form.getByLabel("Parameters").fill("example_period = 10\nstop_distance = 0.05");
  await form.getByRole("button", { name: "Propose" }).click();
  await expect(page.getByText("Proposed as version 1. Raises risk: takes effect 24 hours after approval.")).toBeVisible();
  await expect(current).toContainText("It has no effect until it is approved.");
  await expect(page.getByText("No configuration is in force")).toBeVisible();

  // A list that shows a smaller share than the one with this fingerprint cannot be approved.
  await authRoom(page, 3);
  const list = "**/api/v1/strategies";
  await page.route(list, async (route) => {
    const response = await route.fetch();
    await route.fulfill({ response, body: (await response.text()).replace('"allocation":"0.1"', '"allocation":"0.01"') });
  });
  await page.reload();
  await expect(current).toContainText("0.01 (1.00% of equity)");
  await page.getByRole("button", { name: "Approve e2e_strategy, version 1" }).click();
  await expect(page.getByText("does not match its fingerprint")).toBeVisible();
  await expect(dialog).toHaveCount(0);
  await page.unroute(list);

  // Signed with the key, after the dialog showed every value. The account is stopped: refused.
  await authRoom(page, 11);
  await page.reload();
  const approve = async () => {
    await page.getByRole("button", { name: "Approve e2e_strategy, version 1" }).click();
    await expect(dialog.getByText(userB.account_name, { exact: true })).toBeVisible();
    await expect(dialog).toContainText("0.1 (10.00% of equity)");
    await expect(dialog).toContainText("stop_distance");
    await expect(dialog).toContainText("1h");
    await confirm(page, "strategy_config.approve", "APPROVE CONFIG");
  };
  await approve();
  await expect(page.getByText("The account or the platform is stopped")).toBeVisible();
  await expect(current).toContainText("It has no effect until it is approved.");

  // The same approval when the account runs: it waits 24 hours and can be cancelled.
  await authRoom(page, 10);
  const now = new Date();
  const later = new Date(now.getTime() + 24 * 60 * 60 * 1000).toISOString();
  let state = "proposed";
  await page.route(list, async (route) => {
    const response = await route.fetch();
    const body = (await response.json()) as { configs: object[] };
    const changed = { state, approved_at: now.toISOString(), effective_at: later, cancelled_at: now.toISOString(), withdrawn_at: now.toISOString() };
    if (state !== "proposed") body.configs = body.configs.map((config) => ({ ...config, ...changed }));
    await route.fulfill({ response, json: body });
  });
  await page.route("**/approve", async (route) => {
    state = "pending";
    await route.fulfill({
      json: { config_id: "e2e", approved_at: now.toISOString(), effective_at: later, risk_increasing: true },
    });
  });
  await page.route("**/cancel", async (route) => {
    state = "cancelled";
    await route.fulfill({ json: { config_id: "e2e", result: "cancelled" } });
  });
  await approve();
  await expect(page.getByText(/^Approved\. It takes effect on .+ UTC\./).first()).toBeVisible();
  await expect(current).toContainText("You can cancel it until then.");
  await expect(page.getByText("No configuration is in force")).toBeVisible();

  await authRoom(page, 5);
  await page.getByRole("button", { name: "Cancel this change: e2e_strategy, version 1" }).click();
  await expect(page.getByText("Cancelled. The change will not take effect.")).toBeVisible();
  await expect(current).toHaveCount(0);
  await page.getByText("Earlier configurations (1)").click();
  await expect(page.getByText(/^Cancelled on .+ UTC\.$/)).toBeVisible();

  // In force: the owner withdraws it with the key, and the bot has nothing to run.
  await authRoom(page, 11);
  state = "effective";
  await page.route("**/withdraw", async (route) => {
    state = "withdrawn";
    await route.fulfill({ json: { config_id: "e2e", withdrawn_at: now.toISOString(), cancelled: [] } });
  });
  await page.reload();
  await page.getByRole("button", { name: "Withdraw e2e_strategy, version 1" }).click();
  await expect(dialog).toContainText("It goes to cash: it opens nothing new");
  await expect(dialog).toContainText("They stay open and keep their stops");
  await confirm(page, "strategy_config.withdraw", "WITHDRAW CONFIG");
  await expect(page.getByText("Withdrawn. It is no longer in force.")).toBeVisible();
  await expect(page.getByText("No configuration is in force")).toBeVisible();
});
