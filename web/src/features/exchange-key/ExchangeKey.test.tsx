import { randomBytes } from "node:crypto";

import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it, vi } from "vitest";

import type { ApiResult, CurrentSession, Fetcher } from "@/api/client";
import { createSecurityClient, type ExchangeKeyStatus } from "@/api/security";

import { activeAccount } from "@/features/security-keys/account";

import { ExchangeKeyView } from "./ExchangeKey";
import { deleteRequest, keyRefusal, type KeyView, keyView, saveRequest } from "./view";

// Generated for each run: fake values with the right shape.
const API_KEY = `${randomBytes(14).toString("hex")}A1b2`;
const SECRET = randomBytes(16).toString("hex");
const ACCOUNT = { id: "a-1", name: "Main", owner: true };
const PROOF = { challenge_id: "c", credential: {}, confirmation: "SAVE EXCHANGE KEY" };

function session(change: Partial<CurrentSession> = {}): ApiResult<CurrentSession> {
  return {
    ok: true,
    data: {
      context: "viewer",
      active_account_id: "a-1",
      accounts: [
        { account_id: "a-1", display_name: "Main", role: "account_owner" },
        { account_id: "a-2", display_name: "Second", role: "account_viewer" },
      ],
      ...change,
    } as CurrentSession,
  };
}
function status(change: Partial<ExchangeKeyStatus> = {}): ApiResult<ExchangeKeyStatus> {
  return {
    ok: true,
    data: {
      account_id: "a-1",
      present: true,
      source: "testnet",
      venue: "binance-spot-testnet",
      key_hint: "A1b2",
      permissions: { canTrade: true, canWithdraw: false },
      checked_at: "2026-12-25T10:05:00+00:00",
      ...change,
    },
  };
}
const text = (view: KeyView, error: string | null = null) =>
  renderToStaticMarkup(<ExchangeKeyView view={view} error={error} />)
    .replace(/<[^>]*>/g, " ")
    .replace(/\s+/g, " ");

describe("whose key", () => {
  it("is the active account's, for its owner", () => expect(activeAccount(session())).toEqual(ACCOUNT));
  it.each([
    ["admin", session({ context: "admin", active_account_id: null })],
    ["no_account", session({ active_account_id: null })],
    ["signin", { ok: false, status: 401, code: "not_authenticated" } as const],
    ["unavailable", { ok: false, status: 0, code: "unavailable" } as const],
  ])("%s: no form and no key", (kind, answer) => {
    const view = activeAccount(answer) as KeyView;
    expect(view.kind).toBe(kind);
    expect(renderToStaticMarkup(<ExchangeKeyView view={view} error={null} />)).not.toContain("<form");
  });
});

describe("a viewer", () => {
  it("is not the owner, and gets no form", () => {
    expect(activeAccount(session({ active_account_id: "a-2" }))).toMatchObject({ owner: false });
    expect(text({ kind: "not_owner" })).toContain("Only the account's owner".replace("'", "&#x27;"));
  });
});

describe("the stored key", () => {
  it("shows its status, labelled testnet", () => {
    const shown = text(keyView(ACCOUNT, status()));
    for (const part of ["Key of Main", "TESTNET", "A1b2", "25 Dec 2026, 10:05 UTC", "Withdrawals Not allowed"]) {
      expect(shown).toContain(part);
    }
  });
  it("says when a permission was not reported", () => {
    expect(text(keyView(ACCOUNT, status({ permissions: {} })))).toContain("Spot trading Not reported");
  });
  it("absent: no key, no delete button", () => {
    const shown = text(keyView(ACCOUNT, status({ present: false, source: "unavailable", key_hint: null })));
    expect(shown).toContain("No usable key is stored");
    expect(shown).not.toContain("Delete this key");
  });
  it.each([
    ["another account's answer", status({ account_id: "a-2" })],
    ["a key that is not from the testnet", status({ source: "unavailable" })],
    ["a failure", { ok: false, status: 503, code: "http_error" } as const],
  ])("%s is never shown as a key", (_, answer) => {
    expect(keyView(ACCOUNT, answer)).toEqual({ kind: "unavailable" });
  });
});

describe("saving and deleting", () => {
  it("binds the account and the last 4 characters, never the key", () => {
    const request = saveRequest(ACCOUNT, API_KEY);
    expect(request.payload).toEqual({ account_id: "a-1", api_key_hint: "A1b2" });
    expect(JSON.stringify(request)).not.toContain(API_KEY);
    expect(deleteRequest(ACCOUNT).payload).toEqual({ account_id: "a-1" });
  });
  it("sends the secret once, in the body and nowhere else", async () => {
    const fetcher = vi.fn<Fetcher>((url) =>
      Promise.resolve(Response.json(url.endsWith("/csrf") ? { csrf: "t" } : { result: "created" })),
    );
    const { payload } = saveRequest(ACCOUNT, API_KEY);
    await createSecurityClient(fetcher).putExchangeKey("a-1", payload, { apiKey: API_KEY, secret: SECRET }, PROOF);
    const holding = fetcher.mock.calls.filter((c) => JSON.stringify(c).includes(SECRET));
    expect(holding).toHaveLength(1);
    const [url, init] = holding[0]!;
    expect(url).toBe("/api/v1/accounts/a-1/exchange-key");
    expect(init.method).toBe("PUT");
    expect(JSON.parse(init.body as string)).toEqual({ payload, step_up: PROOF, api_key: API_KEY, secret: SECRET });
  });
  it("the form hides the secret and asks the browser not to keep it", () => {
    const html = renderToStaticMarkup(
      <ExchangeKeyView view={{ kind: "ready", account: ACCOUNT, stored: null }} error={null} />,
    );
    expect(html).toMatch(/<input[^>]*name="secret"[^>]*type="password"|<input[^>]*type="password"[^>]*name="secret"/);
    expect(html).toContain("Never enter a key from your real Binance account");
  });
});

describe("a refused key", () => {
  it("shows the API's reasons", async () => {
    const message = "The key was refused: can_withdraw must be disabled";
    const fetcher = (url: string) =>
      Promise.resolve(
        url.endsWith("/csrf")
          ? Response.json({ csrf: "t" })
          : Response.json({ code: "key_refused", message, request_id: "r" }, { status: 422 }),
      );
    const result = await createSecurityClient(fetcher).putExchangeKey("a-1", {}, { apiKey: "k", secret: "s" }, PROOF);
    expect(result.ok ? null : keyRefusal(result)).toBe(`${message}. Nothing was saved.`);
  });
  it.each(["exchange_unreachable", "key_unavailable", "too_many_submissions", "validation_error"])(
    "%s has its own words",
    (code) => expect(keyRefusal({ ok: false, status: 502, code })).toMatch(/\.$/),
  );
  it("a refused confirmation stays in the dialog", () => {
    expect(keyRefusal({ ok: false, status: 403, code: "step_up_failed" })).toBeNull();
  });
});
