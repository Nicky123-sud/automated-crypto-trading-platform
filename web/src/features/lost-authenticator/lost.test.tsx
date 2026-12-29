/** TD-70 (#450): the page behind a link for a lost authenticator. */
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it, vi } from "vitest";

import { createClient } from "@/api/client";
import { authenticatorTokenFrom, tokenFrom } from "@/features/invitations/view";

import { lostMessage, type LostStep, LostView } from "./LostAuthenticator";
import { stepAfter } from "./LostAuthenticatorClient";

const TOKEN = "t".repeat(43);
const URI = `otpauth://totp/x:a%40example.invalid?secret=${"ABCD2345".repeat(4)}&issuer=x`;
const page = (step: LostStep, error: string | null = null) =>
  renderToStaticMarkup(<LostView step={step} error={error} />);
const names = (html: string) => [...html.matchAll(/ name="([a-z]+)"/g)].map((m) => m[1]);

describe("the lost-authenticator page", () => {
  it("asks for the email and the current password first, and shows no key yet", () => {
    const html = page({ kind: "form", busy: false });
    expect(names(html)).toEqual(["email", "password"]);
    expect(html).toContain('autoComplete="current-password"');
    expect(html).not.toContain("setup key");
  });

  it("asks for the security key before anything else is shown", () => {
    const answer = { next: "key" as const, options: { challenge: "AA" }, totp_uri: null };
    const step = stepAfter({ ok: true, data: answer });
    expect(step).toMatchObject({ kind: "key", options: { challenge: "AA" } });
    const html = page(step as LostStep);
    expect(html).toContain("Use my security key");
    expect(names(html)).toEqual([]);
  });

  it("shows the new key and asks for a code from the new app", () => {
    const step = stepAfter({ ok: true, data: { next: "code", options: null, totp_uri: URI } });
    const html = page(step as LostStep);
    expect(html).toContain("ABCD 2345 ABCD");
    expect(html).toContain("shown only now");
    expect(names(html)).toEqual(["code"]);
  });

  it("says that nothing changed when the new key cannot be read, and accepts no other answer", () => {
    const html = page({ kind: "app", busy: false, setupKey: null, uri: "x" });
    expect(html).toContain("Nothing was changed");
    expect(html).not.toContain("<form");
    expect(stepAfter({ ok: true, data: { next: "code", options: null, totp_uri: null } })).toBeNull();
    expect(stepAfter({ ok: true, data: { next: "key", options: null, totp_uri: URI } })).toBeNull();
  });

  it("sends the person to the sign-in page afterwards", () => {
    expect(page({ kind: "done" })).toContain('href="/login"');
  });

  it("gives one answer for every refusal, and says so when no answer came", () => {
    const failure = (step: LostStep["kind"], status: number, code: string) => lostMessage({ ok: false, status, code }, step);
    expect(failure("form", 400, "invalid_reset")).toBe(failure("key", 400, "invalid_reset"));
    expect(failure("form", 400, "invalid_reset")).not.toMatch(/\b(expired|used|unknown|wrong)\b/);
    expect(failure("app", 0, "network")).toContain("Try to sign in with the new app");
    expect(failure("app", 429, "throttled")).toContain("Too many attempts");
  });

  it("tells the two kinds of link apart by the token's name", () => {
    expect(authenticatorTokenFrom(`#authenticator=${TOKEN}`)).toBe(TOKEN);
    expect(tokenFrom(`#authenticator=${TOKEN}`)).toBeNull();
    expect(authenticatorTokenFrom(`#token=${TOKEN}`)).toBeNull();
    expect(authenticatorTokenFrom("#authenticator=short")).toBeNull();
  });

  it("sends the token in the body only", async () => {
    const fetcher = vi.fn((url: string, init: RequestInit) => {
      void init;
      return Promise.resolve(Response.json(url.endsWith("/csrf") ? { csrf: "c" } : {}));
    });
    const client = createClient(fetcher);
    const body = { token: TOKEN, email: "a@example.invalid", password: "p" };
    await client.startAuthenticatorReset({ ...body, credential: null });
    await client.confirmAuthenticatorReset({ ...body, code: "123456" });
    expect(fetcher.mock.calls.map(([url]) => url).filter((url) => !url.endsWith("/csrf"))).toEqual([
      "/api/v1/auth/authenticator-reset/start",
      "/api/v1/auth/authenticator-reset/confirm",
    ]);
    expect(JSON.parse(String(fetcher.mock.calls[3]?.[1].body))).toEqual({ ...body, code: "123456" });
  });
});
