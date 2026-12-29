/**
 * The reads added by S2-15d, S2-20, S4-26, S4-17, S4-18, S6-12 and S4-13, kept out of `client.ts`, which those tickets may not change.
 * GET only: this file cannot send a change. Same origin, nothing cached, and an answer that does
 * not come within ten seconds is a failure, so an old value never stays on screen as current.
 * Requests go through the shared `browserFetch`: a page refreshing itself must not count as use (A67).
 */
import { type ApiResult, browserFetch, type Fetcher } from "./client";
import type { components } from "./schema";

export type StrategyConfigs = components["schemas"]["ListOut"];
export type StrategyConfig = components["schemas"]["ConfigOut"];
export type SignalPage = components["schemas"]["SignalPage"];
export type SignalItem = components["schemas"]["SignalOut"];
export type RiskAnswer = components["schemas"]["RiskOut"];
export type CapitalAnswer = components["schemas"]["CapitalStateOut"];
export type PostingPage = components["schemas"]["PostingPage"];
export type PostingItem = components["schemas"]["PostingOut"];
export type PositionsAnswer = components["schemas"]["PositionsOut"];
export type PositionItem = components["schemas"]["PositionOut"];
export type AlertsAnswer = components["schemas"]["AlertsOut"];
export type AlertItem = components["schemas"]["AlertOut"];
export type AlertHistory = components["schemas"]["AlertHistoryPage"];
export type AlertCount = components["schemas"]["AlertCountOut"];
export type SignInNotices = components["schemas"]["NoticesOut"];
/** Checked where it is used: only a known mode that the API calls verified is ever named. */
export type EnvironmentAnswer = Record<string, unknown>;

export const READ_TIMEOUT_MS = 10_000;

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

/** The account's entry signals, newest candle first; the API answers 404 for any other account. */
export async function readSignals(
  accountId: string,
  cursor?: string,
  fetcher: Fetcher = browserFetch,
): Promise<ApiResult<SignalPage>> {
  const query = cursor === undefined ? "" : `?cursor=${encodeURIComponent(cursor)}`;
  const result = await get(`/api/v1/accounts/${encodeURIComponent(accountId)}/signals${query}`, fetcher);
  if (!result.ok) return result;
  return Array.isArray(result.data.items)
    ? { ok: true, data: result.data as unknown as SignalPage }
    : { ok: false, status: 200, code: "invalid_response" };
}

const RISK_PARTS = ["limits", "equity", "daily_loss", "capital", "exposure"] as const;

/** How close the account is to each limit; the API answers 404 for any other account. */
export async function readRisk(accountId: string, fetcher: Fetcher = browserFetch): Promise<ApiResult<RiskAnswer>> {
  const result = await get(`/api/v1/accounts/${encodeURIComponent(accountId)}/risk`, fetcher);
  if (!result.ok) return result;
  const { data } = result;
  return RISK_PARTS.every((part) => isRecord(data[part])) && Array.isArray(data.events)
    ? { ok: true, data: data as unknown as RiskAnswer }
    : { ok: false, status: 200, code: "invalid_response" };
}

/** The account's open positions, each with its protective stop. */
export async function readPositions(
  accountId: string,
  fetcher: Fetcher = browserFetch,
): Promise<ApiResult<PositionsAnswer>> {
  const result = await get(`/api/v1/accounts/${encodeURIComponent(accountId)}/positions`, fetcher);
  if (!result.ok) return result;
  return Array.isArray(result.data.positions)
    ? { ok: true, data: result.data as unknown as PositionsAnswer }
    : { ok: false, status: 200, code: "invalid_response" };
}

const capitalPath = (accountId: string) => `/api/v1/accounts/${encodeURIComponent(accountId)}/capital`;

/** The account's own capital: what it started with, what is free and what is tied up. */
export async function readCapital(accountId: string, fetcher: Fetcher = browserFetch): Promise<ApiResult<CapitalAnswer>> {
  const result = await get(capitalPath(accountId), fetcher);
  if (!result.ok) return result;
  const { data } = result;
  return isRecord(data.equity) && isRecord(data.capital) && isRecord(data.funds)
    ? { ok: true, data: data as unknown as CapitalAnswer }
    : { ok: false, status: 200, code: "invalid_response" };
}

/** The rows of the account's capital ledger, newest first. */
export async function readPostings(
  accountId: string,
  cursor?: string,
  fetcher: Fetcher = browserFetch,
): Promise<ApiResult<PostingPage>> {
  const query = cursor === undefined ? "" : `?cursor=${encodeURIComponent(cursor)}`;
  const result = await get(`${capitalPath(accountId)}/postings${query}`, fetcher);
  if (!result.ok) return result;
  return Array.isArray(result.data.items) && typeof result.data.status === "string"
    ? { ok: true, data: result.data as unknown as PostingPage }
    : { ok: false, status: 200, code: "invalid_response" };
}

const alertsPath = (accountId: string) => `/api/v1/accounts/${encodeURIComponent(accountId)}/alerts`;

/** What is wrong with the account now, or was and nobody has marked as seen. */
export async function readAlerts(accountId: string, fetcher: Fetcher = browserFetch): Promise<ApiResult<AlertsAnswer>> {
  const result = await get(alertsPath(accountId), fetcher);
  if (!result.ok) return result;
  return Array.isArray(result.data.items)
    ? { ok: true, data: result.data as unknown as AlertsAnswer }
    : { ok: false, status: 200, code: "invalid_response" };
}

/** The alerts that are over and were marked as seen, newest first. */
export async function readAlertHistory(
  accountId: string,
  cursor?: string,
  fetcher: Fetcher = browserFetch,
): Promise<ApiResult<AlertHistory>> {
  const query = cursor === undefined ? "" : `?cursor=${encodeURIComponent(cursor)}`;
  const result = await get(`${alertsPath(accountId)}/history${query}`, fetcher);
  if (!result.ok) return result;
  return Array.isArray(result.data.items)
    ? { ok: true, data: result.data as unknown as AlertHistory }
    : { ok: false, status: 200, code: "invalid_response" };
}

/** How many alerts nobody has marked as seen; outside the API's limit of 20 a minute. */
export async function readAlertCount(accountId: string, fetcher: Fetcher = browserFetch): Promise<ApiResult<AlertCount>> {
  const result = await get(`${alertsPath(accountId)}/count`, fetcher);
  if (!result.ok) return result;
  return typeof result.data.unseen === "number" && typeof result.data.critical === "number"
    ? { ok: true, data: result.data as unknown as AlertCount }
    : { ok: false, status: 200, code: "invalid_response" };
}

/** What changed in the caller's own sign-in details; outside the API's limit of 20 a minute. */
export async function readSignInNotices(fetcher: Fetcher = browserFetch): Promise<ApiResult<SignInNotices>> {
  const result = await get("/api/v1/auth/notices", fetcher);
  if (!result.ok) return result;
  return typeof result.data.unseen === "number" && Array.isArray(result.data.notices)
    ? { ok: true, data: result.data as unknown as SignInNotices }
    : { ok: false, status: 200, code: "invalid_response" };
}
