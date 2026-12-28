import { readdirSync, readFileSync } from "node:fs";
import { join } from "node:path";

import { afterEach, describe, expect, it, vi } from "vitest";

import type { Fetcher } from "./client";
import { readEnvironment, readCapital, readPositions, readPostings, readRisk, readSignals, readStrategies } from "./reads";

const answers =
  (status: number, body: string): Fetcher =>
  async () =>
    new Response(body, { status });

describe("the two reads", () => {
  it("are GET, same origin, never cached, and can time out", async () => {
    const seen: [string, RequestInit][] = [];
    const fetcher: Fetcher = async (url, init) => {
      seen.push([url, init]);
      return new Response('{"configs":[],"in_force":{}}');
    };
    await readEnvironment(fetcher);
    expect(await readStrategies(fetcher)).toEqual({ ok: true, data: { configs: [], in_force: {} } });
    expect(seen.map(([url]) => url)).toEqual(["/api/v1/environment", "/api/v1/strategies"]);
    for (const [, init] of seen) {
      expect(init).toMatchObject({ method: "GET", credentials: "same-origin", cache: "no-store" });
      expect(init.signal).toBeInstanceOf(AbortSignal);
      expect(init.body).toBeUndefined();
    }
  });

  it.each<[string, Fetcher, number, string]>([
    ["no connection", async () => Promise.reject(new TypeError("x")), 0, "unavailable"],
    ["a timeout", async () => Promise.reject(new DOMException("x", "TimeoutError")), 0, "unavailable"],
    ["a refusal", answers(403, '{"code":"forbidden"}'), 403, "forbidden"],
    ["a server error page", answers(502, "<html>"), 502, "http_error"],
    ["a good status without JSON", answers(200, "<html>"), 200, "invalid_response"],
    ["a list", answers(200, "[]"), 200, "invalid_response"],
  ])("%s is a failure", async (_name, fetcher, status, code) => {
    expect(await readEnvironment(fetcher)).toEqual({ ok: false, status, code });
  });

  it("strategies in an unknown shape are a failure", async () => {
    expect(await readStrategies(answers(200, "{}"))).toMatchObject({ ok: false, code: "invalid_response" });
  });
});

describe("signals", () => {
  it("are read for the named account, and the cursor is only ever a query value", async () => {
    const urls: string[] = [];
    const fetcher: Fetcher = (url) => {
      urls.push(url);
      return Promise.resolve(Response.json({ items: [], next_cursor: null, as_of: "2026-12-20T12:00:00Z" }));
    };
    expect((await readSignals("a1", undefined, fetcher)).ok).toBe(true);
    await readSignals("a1/../a2", "x&limit=9", fetcher);
    expect(urls).toEqual(["/api/v1/accounts/a1/signals", "/api/v1/accounts/a1%2F..%2Fa2/signals?cursor=x%26limit%3D9"]);
  });

  it("in an unknown shape are a failure, never an empty list", async () => {
    const result = await readSignals("a1", undefined, () => Promise.resolve(Response.json({ rows: [] })));
    expect(result).toEqual({ ok: false, status: 200, code: "invalid_response" });
  });
});

describe("the risk and positions reads", () => {
  const parts = { limits: {}, equity: {}, daily_loss: {}, capital: {}, exposure: {}, events: [] };

  it("ask for the one account, and refuse an answer with a part missing", async () => {
    const urls: string[] = [];
    const answering =
      (body: object): Fetcher =>
      (url) => {
        urls.push(url);
        return Promise.resolve(Response.json(body));
      };
    expect((await readRisk("a1/x", answering(parts))).ok).toBe(true);
    expect((await readPositions("a1", answering({ positions: [] }))).ok).toBe(true);
    expect(urls).toEqual(["/api/v1/accounts/a1%2Fx/risk", "/api/v1/accounts/a1/positions"]);
    const invalid = { ok: false, status: 200, code: "invalid_response" };
    expect(await readRisk("a1", answering({ ...parts, limits: null }))).toEqual(invalid);
    expect(await readPositions("a1", answering({ positions: null }))).toEqual(invalid);
  });
});

describe("the capital reads", () => {
  it("ask for the one account and page, and refuse an answer with a part missing", async () => {
    const urls: string[] = [];
    const answering =
      (body: object): Fetcher =>
      (url) => {
        urls.push(url);
        return Promise.resolve(Response.json(body));
      };
    expect((await readCapital("a1/x", answering({ equity: {}, capital: {}, funds: {} }))).ok).toBe(true);
    expect((await readPostings("a1", "x&limit=9", answering({ status: "known", items: [] }))).ok).toBe(true);
    expect(urls).toEqual(["/api/v1/accounts/a1%2Fx/capital", "/api/v1/accounts/a1/capital/postings?cursor=x%26limit%3D9"]);
    const invalid = { ok: false, status: 200, code: "invalid_response" };
    expect(await readCapital("a1", answering({ equity: {}, capital: {} }))).toEqual(invalid);
    expect(await readPostings("a1", undefined, answering({ items: [] }))).toEqual(invalid);
  });
});

describe("a page refreshing itself does not keep the session alive (A67)", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
    vi.resetModules();
  });

  it("a repeated read says that the user did nothing", async () => {
    const sent = vi.fn(() => Promise.resolve(Response.json({})));
    vi.stubGlobal("window", new EventTarget());
    vi.stubGlobal("fetch", sent);
    const reads = await import("./reads");
    await reads.readEnvironment(); // the page was opened
    await reads.readEnvironment();
    await reads.readStrategies();
    const background = (sent.mock.calls as unknown as [string, RequestInit][]).map(
      ([, init]) => "X-Background" in (init.headers as Record<string, string>),
    );
    expect(background).toEqual([false, true, true]);
  });

  it("only client.ts calls fetch itself", () => {
    const src = join(import.meta.dirname, "..");
    const callers = (readdirSync(src, { recursive: true }) as string[])
      .filter((f) => /\.tsx?$/.test(f) && !f.includes(".test."))
      .filter((f) => /(?<![\w.])(?:(?:window|globalThis)\.)?fetch\(/.test(readFileSync(join(src, f), "utf8")));
    expect(callers).toEqual([join("api", "client.ts")]);
  });
});
