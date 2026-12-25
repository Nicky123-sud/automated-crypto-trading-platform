/**
 * Two reads added by S2-15d and S2-20, kept out of `client.ts`, which those tickets may not change.
 * GET only: this file cannot send a change. Same origin, nothing cached, and an answer that does
 * not come within ten seconds is a failure, so an old value never stays on screen as current.
 */
import type { ApiResult, Fetcher } from "./client";
import type { components } from "./schema";

/** `timeframe` and `withdrawn_at` come with #360 and #361; an API without them leaves them out. */
export type StrategyConfig = components["schemas"]["ConfigOut"] & {
  timeframe?: string;
  withdrawn_at?: string | null;
};
export type StrategyConfigs = Omit<components["schemas"]["ListOut"], "configs"> & { configs: StrategyConfig[] };
/** Checked where it is used: only a known mode that the API calls verified is ever named. */
export type EnvironmentAnswer = Record<string, unknown>;

export const READ_TIMEOUT_MS = 10_000;
const browserFetch: Fetcher = (input, init) => fetch(input, init);

const isRecord = (value: unknown): value is Record<string, unknown> =>
  typeof value === "object" && value !== null && !Array.isArray(value);

async function get(path: string, fetcher: Fetcher): Promise<ApiResult<Record<string, unknown>>> {
  let response: Response;
  let body: unknown;
  try {
    response = await fetcher(path, {
      method: "GET",
      credentials: "same-origin",
      cache: "no-store",
      headers: { Accept: "application/json" },
      signal: AbortSignal.timeout(READ_TIMEOUT_MS),
    });
    body = await response.json().catch((error: unknown) => {
      if (error instanceof SyntaxError) return null; // an answer that is not JSON
      throw error; // cut off or timed out while reading
    });
  } catch {
    return { ok: false, status: 0, code: "unavailable" };
  }
  if (!response.ok) {
    const code = isRecord(body) && typeof body.code === "string" ? body.code : "http_error";
    return { ok: false, status: response.status, code };
  }
  return isRecord(body)
    ? { ok: true, data: body }
    : { ok: false, status: response.status, code: "invalid_response" };
}

export const readEnvironment = (fetcher: Fetcher = browserFetch): Promise<ApiResult<EnvironmentAnswer>> =>
  get("/api/v1/environment", fetcher);

export async function readStrategies(fetcher: Fetcher = browserFetch): Promise<ApiResult<StrategyConfigs>> {
  const result = await get("/api/v1/strategies", fetcher);
  if (!result.ok) return result;
  return Array.isArray(result.data.configs) && isRecord(result.data.in_force)
    ? { ok: true, data: result.data as unknown as StrategyConfigs }
    : { ok: false, status: 200, code: "invalid_response" };
}
