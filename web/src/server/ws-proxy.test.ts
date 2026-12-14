// TD-11: the price WebSocket through the web server. A local fake upstream stands in for the API;
// a raw TCP client sends the upgrade, so forged and unusual headers reach the proxy unaltered.
import { randomBytes } from "node:crypto";
import { Server, type IncomingHttpHeaders } from "node:http";
import { connect, type AddressInfo, type Socket } from "node:net";

import { afterEach, describe, expect, it } from "vitest";

import { install } from "../../forwarded-for.mjs";
import { FORWARDED_HEADERS, isPriceSocket, proxyUpgrade, upstreamOrigin, WS_PATH } from "../../ws-proxy.mjs";

type Upstream = {
  server: Server;
  origin: URL;
  seen: IncomingHttpHeaders[];
  sockets: Socket[];
};

/** A random handshake key per run, as a real client sends. */
const WS_KEY = randomBytes(16).toString("base64");

const open: Server[] = [];
const sockets: Socket[] = [];

afterEach(async () => {
  sockets.splice(0).forEach((s) => s.destroy());
  await Promise.all(
    open.splice(0).map(
      (s) =>
        new Promise<void>((done) => {
          s.closeAllConnections();
          s.close(() => done());
        }),
    ),
  );
});

async function listen(server: Server, port = 0): Promise<number> {
  open.push(server);
  await new Promise<void>((done) => server.listen(port, "127.0.0.1", done));
  return (server.address() as AddressInfo).port;
}

/** A fake API: "upgrade" answers 101 and echoes bytes back prefixed with "echo:", unless told otherwise. */
async function fakeUpstream(mode: "echo" | "refuse" | "stall" = "echo", atPort = 0): Promise<Upstream> {
  const seen: IncomingHttpHeaders[] = [];
  const upstreamSockets: Socket[] = [];
  const server = new Server((req, res) => {
    res.statusCode = 404;
    res.end();
  });
  server.on("upgrade", (req, socket: Socket, head: Buffer) => {
    seen.push(req.headers);
    sockets.push(socket);
    upstreamSockets.push(socket);
    if (mode === "stall") {
      return;
    }
    if (mode === "refuse") {
      const body = '{"detail":"refused"}';
      socket.end(
        `HTTP/1.1 403 Forbidden\r\nContent-Type: application/json\r\nTransfer-Encoding: chunked\r\n\r\n` +
          `${body.length.toString(16)}\r\n${body}\r\n0\r\n\r\n`,
      );
      return;
    }
    socket.write("HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\nConnection: Upgrade\r\nSec-WebSocket-Accept: test\r\n\r\n");
    if (head.length > 0) {
      socket.write(Buffer.concat([Buffer.from("echo:"), head]));
    }
    socket.on("data", (chunk: Buffer) => socket.write(Buffer.concat([Buffer.from("echo:"), chunk])));
  });
  const port = await listen(server, atPort);
  return { server, origin: new URL(`http://127.0.0.1:${port}`), seen, sockets: upstreamSockets };
}

/** The web server with the preload installed on a private Server subclass (node:http is untouched). */
async function webServer(origin: URL, timeoutMs = 2_000): Promise<number> {
  class WebServer extends Server {}
  install(WebServer, { onUpgrade: (req, socket, head) => proxyUpgrade(req, socket, head, { origin, timeoutMs }) });
  const server = new WebServer((req, res) => res.end("next.js"));
  return listen(server);
}

function upgradeRequest(path: string, headers: Record<string, string> = {}, method = "GET"): string {
  const all: Record<string, string> = {
    Host: "localhost:3000",
    Connection: "Upgrade",
    Upgrade: "websocket",
    "Sec-WebSocket-Key": WS_KEY,
    "Sec-WebSocket-Version": "13",
    ...headers,
  };
  const lines = Object.entries(all).map(([k, v]) => `${k}: ${v}`);
  return `${method} ${path} HTTP/1.1\r\n${lines.join("\r\n")}\r\n\r\n`;
}

/** Resolves when the proxy has hung up on this upstream socket (HTTP server sockets are half-open: "end"). */
function hungUp(socket: Socket): Promise<void> {
  return new Promise<void>((done) => {
    if (socket.destroyed || socket.readableEnded) {
      done();
      return;
    }
    socket.on("end", () => done());
    socket.on("close", () => done());
  });
}

type Client = { socket: Socket; received: () => string; closed: Promise<void>; waitFor: (text: string) => Promise<string> };

function client(port: number, payload: string | Buffer): Client {
  const socket = connect(port, "127.0.0.1");
  sockets.push(socket);
  let data = "";
  const waiters: Array<() => void> = [];
  socket.on("data", (chunk: Buffer) => {
    data += chunk.toString("latin1");
    waiters.splice(0).forEach((w) => w());
  });
  socket.on("error", () => undefined);
  const closed = new Promise<void>((done) => socket.on("close", () => done()));
  socket.write(payload);
  const waitFor = (text: string) =>
    new Promise<string>((done, fail) => {
      const check = () => {
        if (data.includes(text)) {
          done(data);
          return true;
        }
        return false;
      };
      if (check()) return;
      const timer = setTimeout(() => fail(new Error(`timed out waiting for ${JSON.stringify(text)}; got ${JSON.stringify(data)}`)), 5_000);
      const loop = () => {
        if (check()) clearTimeout(timer);
        else waiters.push(loop);
      };
      waiters.push(loop);
      closed.then(() => {
        if (!check()) {
          clearTimeout(timer);
          fail(new Error(`closed before ${JSON.stringify(text)}; got ${JSON.stringify(data)}`));
        }
      });
    });
  return { socket, received: () => data, closed, waitFor };
}

describe("price socket proxy (TD-11)", () => {
  it("pipes the upgrade both ways and passes the session cookie and Origin unchanged", async () => {
    const up = await fakeUpstream();
    const port = await webServer(up.origin);
    const c = client(port, upgradeRequest(WS_PATH, { Cookie: "__Host-session=abc; other=1", Origin: "http://localhost:3000" }));

    await c.waitFor("101 Switching Protocols");
    c.socket.write("frame-1");
    await c.waitFor("echo:frame-1");

    const seen = up.seen[0]!;
    expect(seen.cookie).toBe("__Host-session=abc; other=1");
    expect(seen.origin).toBe("http://localhost:3000");
    expect(seen.host).toBe(up.origin.host);
    expect(seen.upgrade).toBe("websocket");
    expect(seen["sec-websocket-key"]).toBe(WS_KEY);
    c.socket.destroy();
  });

  it("stamps X-Forwarded-For with the TCP peer and drops forged forwarding headers", async () => {
    const up = await fakeUpstream();
    const port = await webServer(up.origin);
    const c = client(
      port,
      upgradeRequest(WS_PATH, { "X-Forwarded-For": "203.0.113.9", Forwarded: "for=198.51.100.7", "X-Real-IP": "192.0.2.44" }),
    );
    await c.waitFor("101 Switching Protocols");
    const seen = up.seen[0]!;
    expect(seen["x-forwarded-for"]).toBe("127.0.0.1");
    expect(seen.forwarded).toBeUndefined();
    expect(seen["x-real-ip"]).toBeUndefined();
    c.socket.destroy();
  });

  it("forwards only the allow-listed headers (no smuggling or hop-by-hop header crosses)", async () => {
    const up = await fakeUpstream();
    const port = await webServer(up.origin);
    const c = client(
      port,
      upgradeRequest(WS_PATH, {
        "Proxy-Authorization": "Basic eDp5",
        Authorization: "Bearer nope",
        "X-Evil": "1",
        "Keep-Alive": "timeout=5",
        "X-Request-ID": "req-1",
      }),
    );
    await c.waitFor("101 Switching Protocols");
    const names = Object.keys(up.seen[0]!).sort();
    const allowed = new Set([...FORWARDED_HEADERS, "host", "connection", "upgrade"]);
    expect(names.filter((n) => !allowed.has(n))).toEqual([]);
    expect(up.seen[0]!["x-request-id"]).toBe("req-1");
    c.socket.destroy();
  });

  it("passes on bytes the client sent with the upgrade request (the head)", async () => {
    const up = await fakeUpstream();
    const port = await webServer(up.origin);
    const c = client(port, Buffer.concat([Buffer.from(upgradeRequest(WS_PATH)), Buffer.from("early")]));
    await c.waitFor("echo:early");
    c.socket.destroy();
  });

  it.each([
    ["/api/v1/ws/other", "GET"],
    ["/_next/webpack-hmr", "GET"],
    [`${WS_PATH}?x=1`, "GET"],
    [`${WS_PATH}/`, "GET"],
    ["/api/v1/ws/prices/../prices", "GET"],
    [WS_PATH, "POST"],
  ])("refuses an upgrade for %s (%s) with 404 and never reaches the upstream", async (path, method) => {
    const up = await fakeUpstream();
    const port = await webServer(up.origin);
    const c = client(port, upgradeRequest(path, {}, method));
    await c.closed;
    expect(c.received()).toMatch(/^HTTP\/1\.1 404 /);
    expect(up.seen).toHaveLength(0);
  });

  it("passes the API's refusal on with a fixed length and closes", async () => {
    const up = await fakeUpstream("refuse");
    const port = await webServer(up.origin);
    const c = client(port, upgradeRequest(WS_PATH));
    await c.closed;
    const text = c.received();
    expect(text).toMatch(/^HTTP\/1\.1 403 /);
    expect(text).toContain("Content-Length: 20");
    expect(text).not.toMatch(/transfer-encoding/i);
    expect(text.endsWith('{"detail":"refused"}')).toBe(true);
  });

  it("answers 502 when the API is down", async () => {
    const up = await fakeUpstream();
    const origin = up.origin;
    await new Promise<void>((done) => up.server.close(() => done()));
    open.splice(open.indexOf(up.server), 1);
    const port = await webServer(origin);
    const c = client(port, upgradeRequest(WS_PATH));
    await c.closed;
    expect(c.received()).toMatch(/^HTTP\/1\.1 502 /);
  });

  it("gives up on a stalled upgrade after the timeout and destroys both sockets", async () => {
    const up = await fakeUpstream("stall");
    const port = await webServer(up.origin, 200);
    const c = client(port, upgradeRequest(WS_PATH));
    await c.closed;
    expect(c.received()).toMatch(/^HTTP\/1\.1 504 /);
    await hungUp(up.sockets[0]!);
  });

  it("closes the upstream socket when the client goes away", async () => {
    const up = await fakeUpstream();
    const port = await webServer(up.origin);
    const c = client(port, upgradeRequest(WS_PATH));
    await c.waitFor("101 Switching Protocols");
    const upstreamClosed = hungUp(up.sockets[0]!);
    c.socket.destroy();
    await upstreamClosed;
  });

  it("closes the client socket when the API closes its side", async () => {
    const up = await fakeUpstream();
    const port = await webServer(up.origin);
    const c = client(port, upgradeRequest(WS_PATH));
    await c.waitFor("101 Switching Protocols");
    up.sockets[0]!.destroy();
    await c.closed;
  });

  it("recovers when the API restarts: refused while it is down, piped again once it is back", async () => {
    const first = await fakeUpstream();
    const port = await webServer(first.origin);
    const before = client(port, upgradeRequest(WS_PATH));
    await before.waitFor("101 Switching Protocols");
    const dropped = before.closed;
    await new Promise<void>((done) => {
      first.server.closeAllConnections();
      first.server.close(() => done());
      first.sockets.forEach((s) => s.destroy());
    });
    open.splice(open.indexOf(first.server), 1);
    await dropped; // the browser sees its socket close and falls back to polling (S2-10)
    const during = client(port, upgradeRequest(WS_PATH));
    await during.closed;
    expect(during.received()).toMatch(/^HTTP\/1\.1 502 /);
    const second = await fakeUpstream("echo", Number(first.origin.port));
    const after = client(port, upgradeRequest(WS_PATH));
    await after.waitFor("101 Switching Protocols");
    after.socket.write("again");
    await after.waitFor("echo:again");
    expect(second.seen).toHaveLength(1);
    after.socket.destroy();
  });

  it("survives many reconnects without leaking sockets", async () => {
    const up = await fakeUpstream();
    const port = await webServer(up.origin);
    for (let i = 0; i < 40; i += 1) {
      const c = client(port, upgradeRequest(WS_PATH));
      await c.waitFor("101 Switching Protocols");
      const upstreamGone = hungUp(up.sockets[i]!);
      c.socket.destroy();
      await upstreamGone;
    }
    expect(up.seen).toHaveLength(40);
    // Every upstream socket was released when its browser socket went away.
    await new Promise((r) => setTimeout(r, 50));
    expect(up.sockets.filter((s) => !s.destroyed && !s.readableEnded)).toEqual([]);
  });

  it("does not hand the upgrade to Next.js", async () => {
    const up = await fakeUpstream();
    class WebServer extends Server {}
    install(WebServer, { onUpgrade: (req, socket, head) => proxyUpgrade(req, socket, head, { origin: up.origin }) });
    const server = new WebServer();
    let nextSawUpgrade = false;
    server.on("upgrade", () => {
      nextSawUpgrade = true;
    });
    const port = await listen(server);
    const c = client(port, upgradeRequest(WS_PATH));
    await c.waitFor("101 Switching Protocols");
    expect(nextSawUpgrade).toBe(false);
    c.socket.destroy();
  });
});

describe("upstreamOrigin and isPriceSocket (TD-11)", () => {
  it("accepts a plain http origin and defaults to the build default", () => {
    expect(upstreamOrigin("http://api:8000").host).toBe("api:8000");
    expect(upstreamOrigin(undefined).host).toBe("127.0.0.1:8000");
  });

  it.each(["https://api:8000", "http://u:p@api:8000", "http://api:8000/x", "http://api:8000?a=1", "file:///etc/passwd"])(
    "refuses %s",
    (value) => {
      expect(() => upstreamOrigin(value)).toThrow("API_ORIGIN must be a plain http:// origin");
    },
  );

  it("matches only a GET websocket upgrade of the exact path", () => {
    const ok = { method: "GET", url: WS_PATH, headers: { upgrade: "WebSocket" } };
    expect(isPriceSocket(ok)).toBe(true);
    expect(isPriceSocket({ ...ok, headers: { upgrade: "h2c" } })).toBe(false);
    expect(isPriceSocket({ ...ok, url: "/API/v1/ws/prices" })).toBe(false);
  });
});
