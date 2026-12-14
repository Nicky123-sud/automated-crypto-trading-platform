// Types for ws-proxy.mjs (TD-11; plain JavaScript so it runs before Next.js without a build step).
import type { IncomingHttpHeaders, IncomingMessage } from "node:http";
import type { Duplex } from "node:stream";

export declare const WS_PATH: string;
export declare const UPGRADE_TIMEOUT_MS: number;
export declare const FORWARDED_HEADERS: readonly string[];
export declare function upstreamOrigin(value?: string): URL;
export declare function isPriceSocket(req: Pick<IncomingMessage, "method" | "url" | "headers">): boolean;
export declare function upstreamHeaders(headers: IncomingHttpHeaders, origin: URL): Record<string, string | string[]>;
export declare function proxyUpgrade(
  req: IncomingMessage,
  socket: Duplex,
  head: Buffer,
  options?: { origin?: URL; timeoutMs?: number },
): void;
