// S2-05b: security keys made of software, through Chromium's own test interface (CDP WebAuthn). They
// create real key pairs and sign the real challenge, so every server check runs unchanged. Firefox
// has no such interface, so files named *.keys.spec.ts run in Chromium only.
import { existsSync, readFileSync, writeFileSync } from "node:fs";
import path from "node:path";

import { expect, type CDPSession, type Page } from "@playwright/test";

import { authRoom, folder, freshCode } from "./session";
import type { SeededUser } from "./users";

interface Credential {
  credentialId: string;
  isResidentCredential: boolean;
  privateKey: string;
  signCount: number;
  rpId?: string;
  userHandle?: string;
}

export class TestKeys {
  private readonly ids: string[] = [];

  private constructor(private readonly cdp: CDPSession) {}

  static async on(page: Page): Promise<TestKeys> {
    const cdp = await page.context().newCDPSession(page);
    await cdp.send("WebAuthn.enable");
    return new TestKeys(cdp);
  }

  /** Make a new key and use it, as if it were the only one plugged in. */
  async plugIn(): Promise<string> {
    const { authenticatorId } = await this.cdp.send("WebAuthn.addVirtualAuthenticator", {
      options: {
        protocol: "ctap2",
        transport: "usb",
        hasUserVerification: true,
        isUserVerified: true,
        automaticPresenceSimulation: true,
      },
    });
    this.ids.push(authenticatorId);
    await this.use(authenticatorId);
    return authenticatorId;
  }

  /** The key's contents, so that another test can plug in the same one. */
  async read(authenticatorId: string): Promise<Credential> {
    const { credentials } = await this.cdp.send("WebAuthn.getCredentials", { authenticatorId });
    const [credential] = credentials;
    if (!credential) throw new Error("this key holds no credential");
    return credential;
  }

  /** The use counter must only ever grow, or the API refuses the key: the clock does that. */
  async load(authenticatorId: string, credential: Credential): Promise<void> {
    const signCount = Math.floor(Date.now() / 1000);
    await this.cdp.send("WebAuthn.addCredential", { authenticatorId, credential: { ...credential, signCount } });
  }

  /** Only this key answers a touch. Another key that answers first would end the request. */
  async use(id: string): Promise<void> {
    for (const authenticatorId of this.ids) {
      await this.cdp.send("WebAuthn.setAutomaticPresenceSimulation", {
        authenticatorId,
        enabled: authenticatorId === id,
      });
    }
  }
}

/** Fill the step-up dialog. It must name the action and the phrase before anything is confirmed. */
export async function confirm(page: Page, action: string, phrase: string, typed = phrase): Promise<void> {
  const dialog = page.getByRole("dialog");
  await expect(dialog.getByText(action, { exact: true })).toBeVisible();
  await expect(dialog.getByText(phrase, { exact: true })).toBeVisible();
  await dialog.getByRole("textbox").fill(typed);
  await dialog.getByRole("button", { name: "Confirm with security key" }).click();
}

/**
 * Plug in the user's one security key. The first test that asks registers it through the page; the
 * file beside the saved sessions lets later tests use the same key, because a second key would need
 * the first. Not for user A: security.keys.spec.ts needs A to start without a key.
 */
export async function keyOf(page: Page, user: SeededUser): Promise<void> {
  const file = path.join(folder, `e2e-key-${user.label}.json`);
  const keys = await TestKeys.on(page);
  const id = await keys.plugIn();
  if (existsSync(file)) {
    await keys.load(id, JSON.parse(readFileSync(file, "utf8")) as Credential);
    return;
  }
  await authRoom(page, 6);
  await page.goto("/security-keys");
  await expect(page.getByText("You have no active security key.")).toBeVisible();
  await page.getByLabel("Name for this key").fill("Test key");
  await page.getByLabel("Authenticator code").fill(await freshCode(page, user));
  await page.getByRole("button", { name: "Continue" }).click();
  await page.getByRole("button", { name: "Register the new key" }).click();
  await expect(page.getByText("Test key is registered.")).toBeVisible();
  writeFileSync(file, JSON.stringify(await keys.read(id)), { mode: 0o600 });
}
