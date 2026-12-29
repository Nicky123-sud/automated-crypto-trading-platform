// Shows the website on this computer only: `node site/serve.mjs`, then http://localhost:3100.
// It builds first. HOST and PORT exist for a container; by default nobody else can reach it.
import { readFile } from "node:fs/promises";
import http from "node:http";
import path from "node:path";

import { build, DIST, POLICY } from "./build.mjs";

const TYPES = {
  ".html": "text/html; charset=utf-8",
  ".css": "text/css; charset=utf-8",
  ".svg": "image/svg+xml",
  ".png": "image/png",
  ".woff2": "font/woff2",
  ".txt": "text/plain; charset=utf-8",
};
const HOST = process.env.HOST ?? "127.0.0.1";
const PORT = Number(process.env.PORT ?? 3100);

await build();
http
  .createServer(async (request, response) => {
    const headers = {
      "Content-Security-Policy": `${POLICY}; frame-ancestors 'none'`,
      "X-Content-Type-Options": "nosniff",
      "Referrer-Policy": "no-referrer",
    };
    try {
      const url = new URL(request.url ?? "/", "http://localhost"); // an odd address is a 404, not a crash
      const file = path.join(DIST, path.normalize(url.pathname === "/" ? "/index.html" : url.pathname));
      const type = TYPES[path.extname(file)];
      if (!file.startsWith(DIST + path.sep) || type === undefined) throw new Error("not a page");
      const body = await readFile(file);
      response.writeHead(200, { ...headers, "Content-Type": type }).end(body);
    } catch {
      response.writeHead(404, { ...headers, "Content-Type": "text/plain" }).end("Not found");
    }
  })
  .listen(PORT, HOST, () => console.log(`The website is at http://localhost:${PORT} (this computer only). Stop it with Ctrl+C.`));
