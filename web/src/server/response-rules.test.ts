import { request, Server, type IncomingMessage, type RequestListener } from "node:http";
import type { AddressInfo } from "node:net";

import { afterEach, describe, expect, it, vi } from "vitest";

import { install } from "../../forwarded-for.mjs";
import { HSTS } from "../../response-rules.mjs";
import { securityHeaders } from "../proxy";

/** The values of one header as sent, so a header sent twice shows up as two entries. */
function sent(res: IncomingMessage, name: string): string[] {
  return res.rawHeaders.filter((_, i, all) => i % 2 === 1 && all[i - 1]?.toLowerCase() === name);
}

describe("response rules through the preload (TD-55)", () => {
  // A private Server subclass, so the real node:http prototype is never patched by the test.
  class TestServer extends Server {}
  install(TestServer);
  let server: TestServer | null = null;

  afterEach(async () => {
    vi.unstubAllEnvs();
    await new Promise<void>((done) => (server ? server.close(() => done()) : done()));
    server = null;
  });

  async function ask(method: string, path: string, handler: RequestListener): Promise<IncomingMessage> {
    server = new TestServer(handler);
    await new Promise<void>((done) => server!.listen(0, "127.0.0.1", done));
    const { port } = server.address() as AddressInfo;
    return new Promise((resolve, reject) => {
      const req = request({ host: "127.0.0.1", port, path, method, agent: false }, (res) => {
        res.resume();
        res.on("end", () => resolve(res));
      });
      req.on("error", reject);
      req.end();
    });
  }

  it("adds nosniff, and HSTS in production, to an answer that sets neither", async () => {
    vi.stubEnv("NODE_ENV", "production");
    const res = await ask("GET", "/_next/static/a.js", (_, r) => {
      r.setHeader("Cache-Control", "public, max-age=31536000, immutable");
      r.end();
    });
    expect(sent(res, "x-content-type-options")).toEqual(["nosniff"]);
    expect(sent(res, "strict-transport-security")).toEqual([HSTS]);
    expect(sent(res, "cache-control")).toEqual(["public, max-age=31536000, immutable"]);
  });

  it("sends no HSTS outside production", async () => {
    const res = await ask("GET", "/login", (_, r) => r.end());
    expect(sent(res, "x-content-type-options")).toEqual(["nosniff"]);
    expect(sent(res, "strict-transport-security")).toEqual([]);
  });

  it("never sends a header twice when the answer sets its own", async () => {
    vi.stubEnv("NODE_ENV", "production");
    const res = await ask("GET", "/api/v1/health", (_, r) => {
      r.setHeader("strict-transport-security", "max-age=1");
      r.writeHead(200, { "x-content-type-options": "nosniff" });
      r.end();
    });
    expect(sent(res, "x-content-type-options")).toEqual(["nosniff"]);
    expect(sent(res, "strict-transport-security")).toEqual(["max-age=1"]);
  });

  it.each(["TRACE", "PUT", "PATCH", "DELETE", "OPTIONS"])("answers 405 to %s on a page", async (method) => {
    const handler = vi.fn<RequestListener>((_, r) => void r.end());
    const res = await ask(method, "/login", handler);
    expect(res.statusCode).toBe(405);
    expect(sent(res, "allow")).toEqual(["GET, HEAD, POST"]);
    expect(sent(res, "x-content-type-options")).toEqual(["nosniff"]);
    expect(handler).not.toHaveBeenCalled();
  });

  it.each([
    ["GET", "/login"],
    ["HEAD", "/"],
    ["POST", "/login"],
    ["DELETE", "/api/v1/auth/sessions/1"],
    ["PUT", "/api/v1/x?y=1"],
  ])("lets %s %s through", async (method, path) => {
    const handler = vi.fn<RequestListener>((_, r) => void r.end());
    expect((await ask(method, path, handler)).statusCode).toBe(200);
    expect(handler).toHaveBeenCalledOnce();
  });

  it("does not mistake a page for the API by the start of its name", async () => {
    expect((await ask("PUT", "/apiary", (_, r) => void r.end())).statusCode).toBe(405);
  });

  it("uses the same HSTS value as the pages", () => {
    expect(securityHeaders("n", "production")["Strict-Transport-Security"]).toBe(HSTS);
  });
});
