// S6-18 (#499): user C forgot their password, asks for a link, reads the email in the API's local
// mailbox file and signs in with a new password. The old one is put back for the tests after this.
import { execFileSync } from "node:child_process";
import { randomBytes } from "node:crypto";
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";

import { expect, test } from "@playwright/test";

import { authRoom, freshCode, submitPassword } from "./session";
import { passwordUser } from "./users";

const user = passwordUser();
const COMPOSE = fileURLToPath(new URL("../../infra/compose/compose.yaml", import.meta.url));

interface Mail {
  to: string;
  subject: string;
  text: string;
}

/** The emails to user C. The file is in the API's container, unless E2E_MAILBOX names it. */
function mailbox(): Mail[] {
  const args = ["compose", "-f", COMPOSE, "exec", "-T", "api", "cat", "/tmp/mailbox.jsonl"];
  const file = process.env.E2E_MAILBOX;
  try {
    const lines = file ? readFileSync(file, "utf8") : execFileSync("docker", args, { encoding: "utf8", stdio: "pipe" });
    const mails = lines.split("\n").filter(Boolean).map((line) => JSON.parse(line) as Mail);
    return mails.filter((mail) => mail.to === user.email);
  } catch {
    return []; // no email yet
  }
}

test("a forgotten password: the link from the email and the person's own code set a new one", async ({ page }) => {
  test.setTimeout(240_000); // three authenticator codes, each usable once
  const next = randomBytes(12).toString("hex");
  await page.goto("/login");
  await page.getByRole("link", { name: "Forgot password?" }).click();
  await page.getByLabel("Your email").fill(user.email);
  await authRoom(page, 2);
  await page.getByRole("button", { name: "Send me a link" }).click();
  await expect(page.getByText("If this address has a login, a link is on its way.")).toBeVisible();

  await expect.poll(() => mailbox().length).toBe(1);
  const url = /^http\S+$/m.exec(mailbox()[0]?.text ?? "")?.[0] ?? "";
  expect(url).toMatch(/^http:\/\/localhost:3000\/reset#token=/);
  await page.goto("about:blank");
  await page.goto(url);
  await page.getByLabel("Your email").fill(user.email);
  await page.getByLabel(/^New password/).fill(next);
  await page.getByLabel("The same password again").fill(next);
  await page.getByLabel("Authenticator code").fill(await freshCode(page, user));
  await authRoom(page, 2);
  await page.getByRole("button", { name: "Set the new password" }).click();
  await expect(page.getByText(/^Your password is changed/)).toBeVisible();
  await expect.poll(() => mailbox().map((mail) => mail.subject)).toContain("Your password was changed");

  await submitPassword(page, user.email, next);
  await page.getByLabel("Authenticator code").fill(await freshCode(page, user));
  await authRoom(page, 2);
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page.getByRole("heading", { name: /^Overview/ })).toBeVisible();

  await page.goto("/settings");
  await page.getByLabel("Current password").fill(next);
  await page.getByLabel(/^New password \(/).fill(user.password);
  await page.getByLabel("New password again").fill(user.password);
  await page.getByLabel("Authenticator code").fill(await freshCode(page, user));
  await authRoom(page, 2);
  await page.getByRole("button", { name: "Change password" }).click();
  await expect(page.getByText(/^Your password is changed\./)).toBeVisible();
});
