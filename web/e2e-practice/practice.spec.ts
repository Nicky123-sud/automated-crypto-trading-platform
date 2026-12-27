// S7-09 Part A (#335): one practice run as the account's owner sees it. Each test is one moment of
// risk/e2e/practice_run.py, which hands over what is really recorded (PRACTICE_FACTS); every order
// and fill on the screen must equal it. The money is simulated; nothing here places an order.
import { readFileSync } from "node:fs";

import { expect, test, type Locator, type Page } from "@playwright/test";

import { authRoom, signIn, stateFile } from "../e2e/session";
import type { SeededUser } from "../e2e/users";

interface Facts {
  orders: Record<"pair" | "side" | "type" | "state" | "quantity" | "price" | "filled", string>[];
  fills: Record<"quantity" | "price" | "fee", string>[];
  cash: string;
  profit: string;
}

const read = <T>(name: string): T => JSON.parse(readFileSync(process.env[name] ?? "", "utf8")) as T;
const facts = read<Facts>("PRACTICE_FACTS");
const [user] = read<[SeededUser]>("E2E_USERS_FILE");

/** "0.0600" and "0.06" are the same amount. Text only: no amount becomes a float. */
const plain = (word: string): string =>
  /^-?\d+\.\d+$/.test(word) ? word.replace(/0+$/, "").replace(/\.$/, "") : word;

/** The words of a row, so that "0.05" never matches inside "0.0512". */
async function words(row: Locator): Promise<string[]> {
  return (await row.innerText()).split(/\s+/).map((word) => plain(word.replaceAll(",", "")));
}

/** Every row of a list, newest first, as cards or as a table. */
const rows = (page: Page, name: string): Locator =>
  page.getByRole("region", { name, exact: true }).locator("li.card, tbody tr");

async function expectOrdersAndFills(page: Page): Promise<void> {
  await authRoom(page, 4);
  await page.goto("/orders");
  const orders = rows(page, "Orders");
  await expect(orders).toHaveCount(facts.orders.length);
  for (const [index, order] of facts.orders.entries()) {
    const shown = await words(orders.nth(index));
    const wanted = [order.side, order.pair, order.type, order.state, order.quantity, order.filled];
    if (order.type !== "market") wanted.push(order.price);
    expect(shown, `order ${index}`).toEqual(expect.arrayContaining([...wanted.map(plain), "SIMULATED"]));
  }
  const fills = rows(page, "Fills");
  await expect(fills).toHaveCount(facts.fills.length);
  for (const [index, fill] of facts.fills.entries()) {
    const shown = await words(fills.nth(index));
    const wanted = [fill.quantity, fill.price, fill.fee].map(plain);
    expect(shown, `fill ${index}`).toEqual(expect.arrayContaining([...wanted, "USDT", "SIMULATED"]));
  }
  await expect(page.getByText(/^(LIVE|TESTNET)$/)).toHaveCount(0);
  await photo(page, "orders");
}

async function photo(page: Page, name: string): Promise<void> {
  const body = await page.screenshot({ fullPage: true });
  await test.info().attach(name, { body, contentType: "image/png" });
}

async function openOverview(page: Page): Promise<void> {
  await page.goto("/");
  await expect(page.getByRole("heading", { name: `Overview: ${user.account_name}` })).toBeVisible();
}

const halt = (page: Page): Locator => page.getByLabel("Halt state", { exact: true });
const sold = (type: string) => facts.orders.filter((o) => o.side === "sell" && o.type === type && o.state === "filled");

test("waiting: two approved entries wait, nothing is filled, and the bot runs in practice mode", async ({ page }) => {
  await signIn(page, user);
  await page.context().storageState({ path: stateFile(user) });
  await expect(halt(page)).toContainText("Account: not halted");
  await expect(halt(page)).toContainText("Platform: not halted");
  const system = page.getByRole("region", { name: "System status" });
  await expect(system.getByText("PRACTICE MODE")).toBeVisible();
  await expect(system).toContainText("Bot running with simulated money");
  await photo(page, "overview");

  expect(facts.orders.map((o) => `${o.side} ${o.state}`)).toEqual(["buy submitted", "buy submitted"]);
  expect(facts.fills).toEqual([]);
  await expectOrdersAndFills(page);
  await expect(page.getByText("No fills are recorded for this account.")).toBeVisible();
});

test.describe("signed in", () => {
  test.use({ storageState: stateFile(user) });

  test("holding: both entries are filled and each position has its stop", async ({ page }) => {
    const states = facts.orders.map((o) => `${o.side} ${o.state}`).sort();
    expect(states).toEqual(["buy filled", "buy filled", "sell submitted", "sell submitted"]);
    expect(facts.fills).toHaveLength(2);
    await expectOrdersAndFills(page);
  });

  test("halted: every exit, the refusal, the result and the halt are shown", async ({ page }) => {
    expect(sold("stop").length + sold("market").length + sold("limit").length).toBe(3);
    expect(sold("stop").length).toBeGreaterThan(0);
    expect(facts.orders.some((o) => o.side === "buy" && o.state === "cancelled")).toBe(true);
    await expectOrdersAndFills(page);

    await authRoom(page, 4);
    await openOverview(page);
    await expect(halt(page)).toContainText("Account: HALTED");
    await expect(halt(page)).toContainText("level L2");
    await expect(halt(page)).toContainText("end-to-end check");
    await expect(halt(page)).toContainText("Platform: not halted");
    const value = page.getByRole("article", { name: "Portfolio value" });
    await expect(value.getByText("SIMULATED")).toBeVisible();
    expect(await words(value)).toContain(plain(facts.cash));
    const metrics = page.getByRole("article", { name: "Key metrics" });
    await expect(metrics.getByText("SIMULATED")).toBeVisible();
    expect(await words(metrics)).toContain(plain(facts.profit));
    await photo(page, "overview");

    await authRoom(page, 4);
    await page.goto("/not-trading");
    const refused = page.getByRole("article", { name: "practice_loop BNB/USDT" });
    await expect(refused.getByTitle("strategy_config_not_effective")).toBeVisible();
    await photo(page, "not-trading");
  });
});
