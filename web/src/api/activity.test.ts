import { afterEach, describe, expect, it, vi } from "vitest";

afterEach(() => {
  vi.unstubAllGlobals();
  vi.resetModules();
});

describe("a request says when the user did nothing since the last one", () => {
  it("counts the first request and each one after an action, and no other", async () => {
    const page = new EventTarget();
    vi.stubGlobal("window", page);
    const { activityHeaders } = await import("./activity");
    const background = { "X-Background": "1" };
    expect(activityHeaders()).toEqual({}); // the page was opened
    expect(activityHeaders()).toEqual(background);
    page.dispatchEvent(new Event("keydown"));
    expect(activityHeaders()).toEqual({});
    expect(activityHeaders()).toEqual(background);
    page.dispatchEvent(new Event("mousemove")); // not an action
    expect(activityHeaders()).toEqual(background);
  });

  it("a change counts as use, and the read of its token leaves the action to the next read", async () => {
    const page = new EventTarget();
    vi.stubGlobal("window", page);
    const sent = vi.fn((url: string) => Promise.resolve(Response.json(url.endsWith("/csrf") ? { csrf: "t" } : {})));
    vi.stubGlobal("fetch", sent);
    const { createClient } = await import("./client");
    const client = createClient();
    await client.session(); // the page was opened
    await client.session(); // it refreshed itself
    page.dispatchEvent(new Event("keydown"));
    await client.switchAccount({ account_id: "a" });
    await client.session();
    await client.session();
    const background = (sent.mock.calls as unknown as [string, RequestInit][]).map(([url, init]) => [
      url.split("/").pop(),
      "X-Background" in (init.headers as Record<string, string>),
    ]);
    expect(background).toEqual([
      ["session", false],
      ["session", true],
      ["csrf", false],
      ["account", false],
      ["session", false],
      ["session", true],
    ]);
  });

  it("is sent with the browser's requests, beside their own headers", async () => {
    const sent = vi.fn().mockResolvedValue(new Response("{}"));
    vi.stubGlobal("fetch", sent);
    const { browserFetch } = await import("./client");
    await browserFetch("/a", { headers: { Accept: "application/json" } });
    await browserFetch("/a", { headers: { Accept: "application/json" } });
    expect(sent.mock.calls.map(([, init]) => (init as RequestInit).headers)).toEqual([
      { Accept: "application/json" },
      { Accept: "application/json", "X-Background": "1" },
    ]);
  });
});
