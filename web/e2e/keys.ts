// S2-05b: security keys made of software, through Chromium's own test interface (CDP WebAuthn). They
// create real key pairs and sign the real challenge, so every server check runs unchanged. Firefox
// has no such interface, so files named *.keys.spec.ts run in Chromium only.
import { expect, type CDPSession, type Page } from "@playwright/test";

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
