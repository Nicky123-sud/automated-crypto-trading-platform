// Types for forwarded-for.mjs (plain JavaScript so it runs before Next.js without a build step).
import type { Server } from "node:http";

import type { proxyUpgrade } from "./ws-proxy.mjs";

export declare const DROPPED_HEADERS: readonly string[];
export declare function stampClientAddress(
  headers: Record<string, string | string[] | undefined>,
  remoteAddress: string | undefined,
): void;
export declare function install(server?: typeof Server, options?: { onUpgrade?: typeof proxyUpgrade }): void;
