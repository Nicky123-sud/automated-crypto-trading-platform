import { createServer, request, Server, type IncomingHttpHeaders } from "node:http";
import type { AddressInfo } from "node:net";

import { afterEach, describe, expect, it } from "vitest";

import { DROPPED_HEADERS, install, stampClientAddress } from "../../forwarded-for.mjs";

describe("stampClientAddress (TD-03)", () => {
  it("replaces a browser-supplied X-Forwarded-For with the TCP peer, never appends", () => {
    const headers: Record<string, string | string[] | undefined> = {
      "x-forwarded-for": "203.0.113.9, 198.51.100.1",
      host: "example.test",
    };
    stampClientAddress(headers, "::ffff:10.0.0.7");
    expect(headers).toEqual({ "x-forwarded-for": "::ffff:10.0.0.7", host: "example.test" });
  });

  it("drops Forwarded and X-Real-IP, which the API must never see from a browser", () => {
    const headers: Record<string, string | string[] | undefined> = {
      forwarded: "for=198.51.100.7",
      "x-real-ip": "192.0.2.44",
    };
    stampClientAddress(headers, "10.0.0.7");
    expect(headers).toEqual({ "x-forwarded-for": "10.0.0.7" });
    expect(DROPPED_HEADERS).toEqual(["forwarded", "x-real-ip"]);
  });

  it("sends no X-Forwarded-For at all when the peer is unknown", () => {
    const headers: Record<string, string | string[] | undefined> = { "x-forwarded-for": "203.0.113.9" };
    stampClientAddress(headers, undefined);
    expect(headers).toEqual({});
  });
});

describe("install (TD-03)", () => {
  // A private Server subclass, so the real node:http prototype is never patched by the test.
  class TestServer extends Server {}
  let server: TestServer | null = null;

  afterEach(async () => {
    await new Promise<void>((done) => (server ? server.close(() => done()) : done()));
    server = null;
  });

  it("stamps every request before the handler sees it, and is idempotent", async () => {
    install(TestServer);
    const once = TestServer.prototype.emit;
    install(TestServer);
    expect(TestServer.prototype.emit).toBe(once);

    let seen: IncomingHttpHeaders = {};
    server = new TestServer((req, res) => {
      seen = req.headers;
      res.end("ok");
    });
    await new Promise<void>((done) => server!.listen(0, "127.0.0.1", done));
    const { port } = server.address() as AddressInfo;
    await new Promise<void>((done, fail) => {
      const req = request(
        {
          host: "127.0.0.1",
          port,
          path: "/api/v1/health",
          headers: { "X-Forwarded-For": "203.0.113.9", Forwarded: "for=1.2.3.4", "X-Real-IP": "5.6.7.8" },
        },
        (res) => {
          res.resume();
          res.on("end", done);
        },
      );
      req.on("error", fail);
      req.end();
    });
    expect(seen["x-forwarded-for"]).toBe("127.0.0.1");
    expect(seen.forwarded).toBeUndefined();
    expect(seen["x-real-ip"]).toBeUndefined();
  });

  it("leaves the real node:http server class alone unless installed on it", () => {
    expect(createServer).toBeTypeOf("function");
    expect((Server.prototype.emit as unknown as Record<symbol, unknown>)[Symbol.for("tradeplat.forwardedFor")]).toBeUndefined();
  });
});
