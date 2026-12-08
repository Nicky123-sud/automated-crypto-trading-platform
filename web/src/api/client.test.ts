import { describe, expect, it } from "vitest";

import { createClient, type Fetcher } from "./client";

interface Seen {
  url: string;
  init: RequestInit;
}

function json(status: number, body: unknown): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

function fake(...responses: Array<Response | Error>): { fetcher: Fetcher; seen: Seen[] } {
  const seen: Seen[] = [];
  const queue = [...responses];
  const fetcher: Fetcher = async (url, init) => {
    seen.push({ url, init });
    const next = queue.shift();
    if (next === undefined || next instanceof Error) {
      throw next ?? new Error("no response queued");
    }
    return next;
  };
  return { fetcher, seen };
}

describe("createClient", () => {
  it("sends the CSRF token from /auth/csrf on state-changing calls, same origin only", async () => {
    const { fetcher, seen } = fake(json(200, { csrf: "tok" }), json(200, { next: "totp" }));
    const result = await createClient(fetcher).login({ email: "a@b.c", password: "pw-value" });
    expect(result).toEqual({ ok: true, data: { next: "totp" } });
    expect(seen.map((s) => s.url)).toEqual(["/api/v1/auth/csrf", "/api/v1/auth/login"]);
    const post = seen[1]!.init;
    expect(post.method).toBe("POST");
    expect(post.credentials).toBe("same-origin");
    expect(post.cache).toBe("no-store");
    expect((post.headers as Record<string, string>)["X-CSRF-Token"]).toBe("tok");
  });

  it("reports an unreachable API as unavailable, with no data", async () => {
    const { fetcher } = fake(new TypeError("Failed to fetch"));
    expect(await createClient(fetcher).health()).toEqual({
      ok: false,
      status: 0,
      code: "unavailable",
    });
  });

  it("passes the API's error code through and never invents data", async () => {
    const { fetcher } = fake(
      json(200, { csrf: "tok" }),
      json(401, { code: "invalid_credentials", message: "x", request_id: "r" }),
    );
    expect(await createClient(fetcher).login({ email: "a@b.c", password: "pw-value" })).toEqual({
      ok: false,
      status: 401,
      code: "invalid_credentials",
    });
  });

  it.each([
    ["a 5xx with no body", new Response("", { status: 502 }), 502, "http_error"],
    ["an empty 200", new Response("", { status: 200 }), 200, "invalid_response"],
    ["a 200 that is not an object", json(200, 42), 200, "invalid_response"],
  ])("treats %s as a failure", async (_name, response, status, code) => {
    const { fetcher } = fake(response);
    expect(await createClient(fetcher).session()).toEqual({ ok: false, status, code });
  });

  it("reads the current session with a GET to /api/v1/auth/session, no CSRF needed (TD-10)", async () => {
    const body = { context: "viewer", active_account_id: null, accounts: [], expires_at: "e", as_of: "a" };
    const { fetcher, seen } = fake(json(200, body));
    expect(await createClient(fetcher).session()).toEqual({ ok: true, data: body });
    expect(seen.map((s) => [s.url, s.init.method, s.init.credentials, s.init.cache])).toEqual([
      ["/api/v1/auth/session", "GET", "same-origin", "no-store"],
    ]);
  });

  it("never asks /api/v1/halt to learn whether the session is valid (TD-10)", () => {
    expect(Object.keys(createClient(fake().fetcher))).not.toContain("probeSession");
  });

  it("stops before the POST when no CSRF token can be fetched", async () => {
    const { fetcher, seen } = fake(json(200, { csrf: "" }));
    expect(await createClient(fetcher).logout()).toEqual({
      ok: false,
      status: 200,
      code: "invalid_response",
    });
    expect(seen).toHaveLength(1);
  });
});
