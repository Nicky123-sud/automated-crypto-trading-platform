/**
 * What the system strip says for each API answer (S2-17). Pure functions, so every rule is tested:
 * a failed or missing read is UNVERIFIED or "unknown", never healthy, and a bot is described as
 * trading only when it runs a real strategy in confirmed practice mode.
 */
import type { ApiResult, Bot, Prices, SystemHealth } from "@/api/client";
import type { DataState } from "@/components/state";
import type { Status } from "@/components/StatusBadge";
import { botStatus } from "@/features/shell/top-bar";
import { utcSecond } from "@/lib/time";

export type Tone = "good" | "warn" | "bad" | "unknown";

export interface BotView {
  mode: "PRACTICE MODE" | "MODE UNVERIFIED" | "CHECKING";
  tone: Tone;
  text: string;
}

export interface ServiceView {
  name: string;
  tone: Tone;
  state: string;
  reason: string | null;
}

export function botView(result: ApiResult<Bot> | null): BotView {
  if (result === null) {
    return { mode: "CHECKING", tone: "unknown", text: "Checking the bot…" };
  }
  if (!result.ok) {
    return {
      mode: "MODE UNVERIFIED",
      tone: "unknown",
      text: "Bot state unknown: the service did not answer",
    };
  }
  const bot = result.data;
  if (bot.mode !== "practice") {
    return {
      mode: "MODE UNVERIFIED",
      tone: "unknown",
      text: `Bot state unknown${bot.reason ? `: ${bot.reason}` : ""}`,
    };
  }
  const practice = (tone: Tone, text: string): BotView => ({ mode: "PRACTICE MODE", tone, text });
  switch (bot.state) {
    case "running":
      if (bot.placeholder_strategy === true) {
        return practice("warn", "Bot running, but not trading: no strategy is loaded");
      }
      return bot.placeholder_strategy === false
        ? practice("good", "Bot running with simulated money")
        : practice("unknown", "Bot running, strategy unknown");
    case "paused":
      return practice("warn", "Bot paused: it opens no new trades");
    case "stopped":
      return practice("warn", "Bot stopped: it is not trading");
    default:
      return practice("unknown", "Bot state unknown");
  }
}

const NAMES: Record<string, string> = {
  database: "Database",
  redis: "Redis",
  migrations: "Database tables",
  risk_service: "Risk service",
  bot: "Trading bot",
};

const TONES: Record<string, Tone> = { healthy: "good", unavailable: "bad" };

const PRICES = "Live prices";

/** Good only when every pair has a fresh price; a simulated or testnet price still says so. */
function priceService(result: ApiResult<Prices>): ServiceView {
  const name = PRICES;
  const rows = result.ok ? result.data.prices : [];
  const received = rows.filter((p) => p.source !== "unavailable" && p.last !== null);
  const fresh = received.filter((p) => p.stale === false);
  if (rows.length > 0 && fresh.length === rows.length) {
    return { name, tone: "good", state: "healthy", reason: null };
  }
  if (fresh.length > 0) {
    return { name, tone: "warn", state: "degraded", reason: "some prices are out of date" };
  }
  const reason = received.length > 0 ? "prices are out of date" : "no price received";
  return { name, tone: "bad", state: "unavailable", reason };
}

export function serviceViews(
  result: ApiResult<SystemHealth> | null,
  prices: ApiResult<Prices> | null,
): ServiceView[] {
  if (result === null || prices === null) {
    return [];
  }
  if (!result.ok) {
    const reason = "the backend did not answer, so no other service can be checked";
    return [{ name: "Backend", tone: "bad", state: "unavailable", reason }];
  }
  return [
    { name: "Backend", tone: "good", state: "healthy", reason: null },
    ...result.data.components.map((c) => ({
      name: NAMES[c.name] ?? c.name,
      tone: TONES[c.state] ?? "unknown",
      state: c.state,
      reason: c.reason ?? null,
    })),
    priceService(prices),
  ];
}

export function summary(services: ServiceView[]): string {
  if (services.length === 0) {
    return "Checking services…";
  }
  const problems = services.filter((s) => s.tone !== "good").length;
  return problems === 0
    ? "All services healthy"
    : `${problems} of ${services.length} services need attention`;
}

/** The bot on the System Health page. */
export interface BotDetails {
  status: Status;
  mode: BotView["mode"];
  text: string;
  lastHeartbeat: string | null;
  checkedAt: string | null;
}

export function botDetails(result: ApiResult<Bot> | null): BotDetails {
  // The API answers the bot in the account view only; that refusal is not an outage.
  const refused = result !== null && !result.ok && result.status === 403;
  const { mode, text } = botView(result);
  const bot = result?.ok ? result.data : null;
  return {
    status: botStatus(result),
    mode,
    text: refused ? "The bot's state is shown in the account view." : text,
    lastHeartbeat: utcSecond(bot?.last_heartbeat),
    checkedAt: utcSecond(bot?.checked_at),
  };
}

/** Every service row with the time of its check. */
export function serviceState(
  health: ApiResult<SystemHealth> | null,
  prices: ApiResult<Prices> | null,
): DataState<readonly (ServiceView & { checkedAt: string | null })[]> {
  const services = serviceViews(health, prices);
  if (services.length === 0) return { kind: "loading" };
  const checked = utcSecond(health?.ok ? health.data.checked_at : null);
  const priced = utcSecond(prices?.ok ? prices.data.as_of : null);
  return {
    kind: "ready",
    data: services.map((s) => ({ ...s, checkedAt: s.name === PRICES ? priced : checked })),
  };
}
