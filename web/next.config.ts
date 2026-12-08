import path from "node:path";
import type { NextConfig } from "next";

// The browser only ever talks to this origin; /api/* is rewritten to the API (same-origin cookies,
// SameSite=Strict). Rewrites are fixed at build time, so the Docker build takes API_ORIGIN as a
// build argument (S2-09).
const API_ORIGIN = process.env.API_ORIGIN ?? "http://127.0.0.1:8000";

const config: NextConfig = {
  output: "standalone",
  outputFileTracingRoot: path.join(import.meta.dirname, ".."),
  poweredByHeader: false,
  reactStrictMode: true,
  async rewrites() {
    return [{ source: "/api/:path*", destination: `${API_ORIGIN}/api/:path*` }];
  },
};

export default config;
