/**
 * Typed client for the platform API (S2-09). Types come from `schema.ts`, generated from the
 * committed `api/openapi.json`; CI fails when they drift.
 *
 * Every call goes to the same origin (`/api/v1/...`, rewritten to the API by Next.js), with the
 * session cookie sent by the browser (HttpOnly, never read here). State-changing calls fetch a
 * fresh CSRF token and send it in `X-CSRF-Token` (S2-03). A network failure, a 5xx or an
 * unreadable body is a failure result: no cached or sample value is ever returned.
 */

import { activityHeaders } from "./activity";
import type { components, paths } from "./schema";

type Schemas = components["schemas"];
export type AccountSummary = Schemas["AccountOut"];
export type Accepted = Schemas["AcceptedOut"];
export type SignedIn = Schemas["SignedInOut"];
export type Session = Schemas["SessionOut"];
export type CurrentSession = Schemas["CurrentSessionOut"];
// S2-10: the Overview's reads (S2-08 contracts). Every amount is a Decimal string.
export type Prices = Schemas["PricesOut"];
export type Price = Schemas["PriceOut"];
export type Candles = Schemas["CandlesOut"];
export type Candle = Schemas["CandleOut"];
export type Portfolio = Schemas["PortfolioOut"];
export type Halt = Schemas["HaltOut"];
export type HaltRow = Schemas["HaltRow"];
export type EveryHalt = Schemas["EveryHaltOut"];
export type Metrics = Schemas["MetricsOut"];
// S3-11 Part B: research-run metadata (S3-11 Part A); every value is simulated or unavailable.
export type BacktestPage = Schemas["RunPage"];
export type BacktestRun = Schemas["RunOut"];
export interface BacktestQuery {
  limit?: number;
  offset?: number;
}
// S4-16 Part B: the account's orders and fills (S4-16 Part A); labelled testnet or unavailable.
export type OrderPage = Schemas["OrderPage"];
export type OrderItem = Schemas["OrderOut"];
export type FillPage = Schemas["FillPage"];
export type FillItem = Schemas["FillOut"];
// S4-06 Part A: the permission gate's latest reasons per strategy and pair (own account only).
export type NotTrading = Schemas["NotTradingOut"];
export type GateReasons = Schemas["GateReasons"];
// S2-17: component health and the state of the account's practice bot.
export type SystemHealth = Schemas["SystemHealthOut"];
export type MarketData = Schemas["MarketDataOut"];
export type Bot = Schemas["BotOut"];
// S2-21: what happened, in words. The platform's own events are for the platform owner only.
export type ActivityPage = Schemas["ActivityPage"];
export type PlatformActivityPage = Schemas["PlatformActivityPage"];
export type ActivityType = Schemas["ActivityOut"]["type"];
export interface ActivityQuery {
  type?: ActivityType;
  /** ISO 8601 with a time zone; `until` itself is not included. */
  since?: string;
  until?: string;
  cursor?: string;
}
export type Pair = "BTC/USDT" | "ETH/USDT" | "BNB/USDT";
export type Timeframe = "1m" | "5m" | "15m" | "1h" | "4h" | "1d";
export interface CandleQuery {
  symbol: Pair;
  timeframe: Timeframe;
  /** ISO 8601 with a time zone (the API refuses naive times). */
  from: string;
  to: string;
}

export interface ApiFailure {
  ok: false;
  /** HTTP status; 0 when the API could not be reached. */
  status: number;
  /** The API's error code, or `unavailable` / `invalid_response`. */
  code: string;
  /** The API's own words, only for the codes in `EXPLAINED`; every other text stays unread. */
  message?: string;
}
export type ApiResult<T> = { ok: true; data: T } | ApiFailure;

export type Fetcher = (input: string, init: RequestInit) => Promise<Response>;

export const CSRF_HEADER = "X-CSRF-Token";
/** Refusals whose reason the user needs, and which the API words without any secret. */
const EXPLAINED = ["key_refused", "invalid_config"];
const UNAVAILABLE: ApiFailure = { ok: false, status: 0, code: "unavailable" };

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null;
}

/** Exported for `security.ts` only: one place decides what counts as a failure. */
export async function call<T>(
  fetcher: Fetcher,
  path: keyof paths,
  init: RequestInit,
  query?: Record<string, string>,
  params?: Record<string, string>,
): Promise<ApiResult<T>> {
  let route: string = path;
  for (const [name, value] of Object.entries(params ?? {})) {
    route = route.replace(`{${name}}`, encodeURIComponent(value));
  }
  const url = query ? `${route}?${new URLSearchParams(query).toString()}` : route;
  let response: Response;
  try {
    response = await fetcher(url, {
      ...init,
      credentials: "same-origin",
      cache: "no-store",
      headers: { Accept: "application/json", ...init.headers },
    });
  } catch {
    return UNAVAILABLE;
  }
  let body: unknown = null;
  try {
    body = await response.json();
  } catch {
    body = null;
  }
  if (!response.ok) {
    const code = isRecord(body) && typeof body.code === "string" ? body.code : "http_error";
    const failure: ApiFailure = { ok: false, status: response.status, code };
    if (EXPLAINED.includes(code) && isRecord(body) && typeof body.message === "string") {
      failure.message = body.message;
    }
    return failure;
  }
  if (!isRecord(body)) {
    return { ok: false, status: response.status, code: "invalid_response" };
  }
  return { ok: true, data: body as T };
}

export const browserFetch: Fetcher = (input, init) =>
  fetch(input, {
    ...init,
    headers: { ...(init.headers as Record<string, string>), ...activityHeaders(init.method, input) },
  });

export async function csrfToken(fetcher: Fetcher): Promise<ApiResult<string>> {
  const result = await call<Schemas["CsrfOut"]>(fetcher, "/api/v1/auth/csrf", { method: "GET" });
  if (!result.ok) {
    return result;
  }
  return typeof result.data.csrf === "string" && result.data.csrf
    ? { ok: true, data: result.data.csrf }
    : { ok: false, status: 200, code: "invalid_response" };
}

export function createClient(fetcher: Fetcher = browserFetch) {
  async function post<T>(path: keyof paths, body?: object): Promise<ApiResult<T>> {
    const token = await csrfToken(fetcher);
    if (!token.ok) {
      return token;
    }
    return call<T>(fetcher, path, {
      method: "POST",
      headers: { "Content-Type": "application/json", [CSRF_HEADER]: token.data },
      body: body === undefined ? undefined : JSON.stringify(body),
    });
  }

  return {
    health: () => call<Schemas["HealthBody"]>(fetcher, "/api/v1/health", { method: "GET" }),
    login: (body: Schemas["LoginIn"]) => post<Schemas["NextOut"]>("/api/v1/auth/login", body),
    totp: (body: Schemas["CodeIn"]) => post<SignedIn>("/api/v1/auth/totp", body),
    switchAccount: (body: Schemas["AccountIn"]) => post<Session>("/api/v1/auth/account", body),
    /** TD-31: the signed-in user's own password; every other session of theirs ends. */
    changePassword: (body: Schemas["PasswordIn"]) => post<Schemas["PasswordOut"]>("/api/v1/auth/password", body),
    /** TD-41: into the admin view or back; the code is a fresh one from the authenticator app. */
    switchView: (body: Schemas["ContextIn"]) => post<Session>("/api/v1/auth/context", body),
    /** S2-13b: public. The answer holds the authenticator secret, once. */
    acceptInvitation: (body: Schemas["AcceptIn"]) => post<Accepted>("/api/v1/auth/accept-invitation", body),
    /** S6-18: public. Whether a reset link can be asked for by email. */
    signInOptions: () => call<Schemas["OptionsOut"]>(fetcher, "/api/v1/auth/options", { method: "GET" }),
    /** S6-18: public. The same answer for every address. */
    forgotPassword: (body: Schemas["ForgotIn"]) => post<Schemas["ForgotOut"]>("/api/v1/auth/forgot-password", body),
    /** TD-54: public. A link from the platform owner, and the person's own authenticator code. */
    resetPassword: (body: Schemas["ResetIn"]) => post<Schemas["ResetOut"]>("/api/v1/auth/reset-password", body),
    /** TD-70: public. The first answer asks for the person's security key, if their login has one. */
    startAuthenticatorReset: (body: Schemas["AuthenticatorStartIn"]) =>
      post<Schemas["AuthenticatorStartOut"]>("/api/v1/auth/authenticator-reset/start", body),
    confirmAuthenticatorReset: (body: Schemas["AuthenticatorConfirmIn"]) =>
      post<Schemas["AuthenticatorChangedOut"]>("/api/v1/auth/authenticator-reset/confirm", body),
    logout: () => post<Schemas["LogoutOut"]>("/api/v1/auth/logout"),
    /**
     * The current session as the server sees it now (TD-10): context, active account and the
     * caller's own accounts. The shell shows only this; nothing is kept in browser storage.
     */
    session: () => call<CurrentSession>(fetcher, "/api/v1/auth/session", { method: "GET" }),
    prices: () => call<Prices>(fetcher, "/api/v1/prices", { method: "GET" }),
    candles: (q: CandleQuery) =>
      call<Candles>(fetcher, "/api/v1/candles", { method: "GET" }, { ...q }),
    portfolio: () => call<Portfolio>(fetcher, "/api/v1/portfolio", { method: "GET" }),
    systemHealth: () => call<SystemHealth>(fetcher, "/api/v1/system/health", { method: "GET" }),
    /** TD-66: is the stored market data current, and what was missed. */
    marketData: () => call<MarketData>(fetcher, "/api/v1/system/market-data", { method: "GET" }),
    bot: () => call<Bot>(fetcher, "/api/v1/bot", { method: "GET" }),
    halt: () => call<Halt>(fetcher, "/api/v1/halt", { method: "GET" }),
    /** TD-64: the platform's halt and every account's, for the platform owner in the admin view. */
    everyHalt: () => call<EveryHalt>(fetcher, "/api/v1/halt/all", { method: "GET" }),
    metrics: () =>
      call<Metrics>(fetcher, "/api/v1/metrics", { method: "GET" }, { scope: "simulated" }),
    /** S3-11: research runs, platform admin and owner only (admin context). */
    backtests: (q: BacktestQuery = {}) =>
      call<BacktestPage>(
        fetcher,
        "/api/v1/backtests",
        { method: "GET" },
        Object.keys(q).length
          ? Object.fromEntries(Object.entries(q).map(([k, v]) => [k, String(v)]))
          : undefined,
      ),
    /** S4-06: why the active account is not trading, per strategy and pair. */
    notTrading: () => call<NotTrading>(fetcher, "/api/v1/not-trading-because", { method: "GET" }),
    /** S4-16: the signed-in user's own account only (any other id is 404). */
    orders: (accountId: string, cursor?: string) =>
      call<OrderPage>(
        fetcher,
        "/api/v1/accounts/{account_id}/orders",
        { method: "GET" },
        cursor ? { cursor } : undefined,
        { account_id: accountId },
      ),
    fills: (accountId: string, cursor?: string) =>
      call<FillPage>(
        fetcher,
        "/api/v1/accounts/{account_id}/fills",
        { method: "GET" },
        cursor ? { cursor } : undefined,
        { account_id: accountId },
      ),
    activity: (accountId: string, q: ActivityQuery = {}) =>
      call<ActivityPage>(fetcher, "/api/v1/accounts/{account_id}/activity", { method: "GET" }, { ...q }, {
        account_id: accountId,
      }),
    platformActivity: (q: ActivityQuery = {}) =>
      call<PlatformActivityPage>(fetcher, "/api/v1/platform/activity", { method: "GET" }, { ...q }),
    backtest: (runId: string) =>
      call<BacktestRun>(fetcher, "/api/v1/backtests/{run_id}", { method: "GET" }, undefined, {
        run_id: runId,
      }),
  };
}

export type Client = ReturnType<typeof createClient>;
