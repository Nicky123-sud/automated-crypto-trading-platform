// Types for response-rules.mjs (plain JavaScript so it runs before Next.js without a build step).
import type { IncomingMessage, ServerResponse } from "node:http";

export declare const HSTS: string;
export declare const PAGE_METHODS: readonly string[];
export declare function applyResponseRules(
  request: IncomingMessage,
  response: ServerResponse,
  nodeEnv?: string,
): boolean;
