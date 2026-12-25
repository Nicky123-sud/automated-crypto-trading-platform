import { describe, expect, it } from "vitest";

import type { Fetcher } from "./client";
import { readEnvironment, readStrategies } from "./reads";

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
