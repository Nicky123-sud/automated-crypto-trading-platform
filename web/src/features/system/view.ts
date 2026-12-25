/**
 * What the system strip says for each API answer (S2-17). Pure functions, so every rule is tested:
 * a failed or missing read is UNVERIFIED or "unknown", never healthy, and a bot is described as
 * trading only when it runs a real strategy in confirmed practice mode.
 */
import type { ApiResult, Bot, Prices, SystemHealth } from "@/api/client";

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

/** Good only when every pair has a fresh price; a simulated or testnet price still says so. */
function priceService(result: ApiResult<Prices>): ServiceView {
  const name = "Live prices";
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
