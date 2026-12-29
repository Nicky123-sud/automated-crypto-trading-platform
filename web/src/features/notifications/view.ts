/**
 * The account's alerts (S6-12), only as the API reports them. An empty list is good news only while
 * the risk service is watching: otherwise the page says that nobody is, and never "nothing is wrong".
 * What each alert means and what to do is docs/operations/MONITORING_AND_ALERTING.md, in short.
 */
import type { ApiResult } from "@/api/client";
import type { AlertCount, AlertHistory, AlertItem, AlertsAnswer, SignInNotices } from "@/api/reads";
import { type Gate, gate, label, type Label, type ListView, text } from "@/features/orders/view";
import { utcSecond } from "@/lib/time";

export interface AlertRow {
  key: string;
  what: string;
  advice: string | null;
  /** Which pair, or whose halt; null when the alert says no more. */
  about: string | null;
  severity: string;
  status: string;
  seen: boolean;
  opened: string;
  lastFound: string;
  told: string;
  over: string;
  seenAt: string;
  label: Label;
}

export type AlertsView =
  | Gate
  | { kind: "ready"; watching: boolean; lastRound: string | null; rows: AlertRow[]; asOf: string };

const KINDS: Record<string, readonly [what: string, advice: string]> = {
  bot_silent: ["The trading bot is silent", "Start the platform again. If it had to halt the account, the halt stays until you clear it."],
  balance_unknown: ["The practice balance is not known", "New entries are refused until it is known again."],
  stop_missing: ["An open position has no protective stop", "If the stop does not come back, halt the account. Exits stay possible."],
  halted: ["The system halted trading", "Read the reason in the halt banner before you clear the halt."],
  prices_stale: ["Prices could not be read", "Check the internet connection. New entries stop once the balance is too old."],
  exchange_rules_changed: [
    "Binance changed the order rules of a pair",
    "No new entry is made for that pair until config/practice_filters.toml is updated. Exits go on.",
  ],
  backup_failed: ["The last backup failed or is late", "Make a backup now."],
  disk_low: ["The disk is almost full", "Remove unused images in Docker Desktop."],
  memory_low: ["The memory is almost full", "Close other programs, or give Docker Desktop more memory."],
  email_failed: ["An email could not be sent", "Until it works, make a reset link on the Users page. It works again once an email gets through."],
};
const RULES: Record<string, string> = {
  tick_size: "the price step",
  step_size: "the quantity step",
  min_qty: "the smallest quantity",
  min_notional: "the smallest order value",
};
const SEVERITIES: Record<string, string> = { warning: "Warning", critical: "Critical" };

/** A word we have no sentence for is shown as it came, never hidden. */
const plain = (word: string | null | undefined) => text(word).replaceAll("_", " ");

function about(kind: string, detail: string | null): string | null {
  if (!detail) return null;
  const halt = /^(platform|account)_(l[1-3])$/.exec(detail);
  if (kind === "halted" && halt) {
    return `${halt[1] === "platform" ? "The whole platform" : "This account"}, level ${halt[2]?.toUpperCase()}`;
  }
  if (kind === "bot_silent" && detail === "halted") return "The system halted the account because of it";
  if (kind === "stop_missing" && /^[a-z0-9]+_usdt$/.test(detail)) return detail.toUpperCase().replace("_", "/");
  const rule = /^([a-z0-9]+)_usdt_(tick_size|step_size|min_qty|min_notional)$/.exec(detail);
  if (kind === "exchange_rules_changed" && rule) return `${rule[1]?.toUpperCase()}/USDT, ${RULES[rule[2] ?? ""]}`;
  return plain(detail);
}

/** The words for a kind of alert; one we have none for is shown as it came. */
export function alertWords(kind: string): readonly [what: string, advice: string | null] {
  const known = Object.hasOwn(KINDS, kind) ? KINDS[kind] : undefined;
  return known ?? [plain(kind), null];
}

export function alertStatus(item: Pick<AlertItem, "resolved_at" | "acknowledged_at">): string {
  if (item.resolved_at === null) return item.acknowledged_at === null ? "Still true, not seen yet" : "Still true, seen";
  return item.acknowledged_at === null ? "Over, not seen yet" : "Over, seen";
}

function row(item: AlertItem): AlertRow {
  const [what, advice] = alertWords(item.kind);
  return {
    key: item.id,
    what,
    advice: item.resolved_at === null ? advice : null,
    about: about(item.kind, item.detail),
    severity: SEVERITIES[item.severity] ?? plain(item.severity),
    status: alertStatus(item),
    seen: item.acknowledged_at !== null,
    opened: text(utcSecond(item.opened_at)),
    lastFound: text(utcSecond(item.seen_at)),
    told: item.notices === 0 ? "not yet" : `${item.notices} (last ${text(utcSecond(item.notified_at))})`,
    over: item.resolved_at === null ? "no" : text(utcSecond(item.resolved_at)),
    seenAt: item.acknowledged_at === null ? "no" : text(utcSecond(item.acknowledged_at)),
    label: label(item.source),
  };
}

export function alertsView(result: ApiResult<AlertsAnswer> | null): AlertsView {
  if (result === null) return { kind: "checking" };
  if (!result.ok) return gate(result);
  const { watching, last_round_at, items, as_of } = result.data;
  return {
    kind: "ready",
    watching: watching === "running",
    lastRound: utcSecond(last_round_at),
    rows: items.map(row),
    asOf: text(utcSecond(as_of)),
  };
}

export function historyView(result: ApiResult<AlertHistory>): ListView<AlertRow> {
  if (!result.ok) return gate(result);
  const { items, next_cursor, as_of } = result.data;
  return { kind: "ready", rows: items.map(row), nextCursor: next_cursor, asOf: text(utcSecond(as_of)) };
}

export interface BellView {
  /** What the bell shows beside its icon; null when all is seen and somebody is watching. */
  mark: string | null;
  critical: boolean;
  name: string;
}

/**
 * The bell never looks calm when a count is unknown or nobody is watching. `alerts` is "none" where
 * no account's alerts are shown: in the admin view, and for a person without an account.
 */
export function bellView(
  alerts: ApiResult<AlertCount> | null | "none",
  signIn: ApiResult<SignInNotices> | null,
): BellView {
  if (alerts === null || signIn === null) return { mark: null, critical: false, name: "Notifications: checking" };
  const count = alerts !== "none" && alerts.ok ? alerts.data : null;
  const unseen = count?.unseen ?? 0;
  const critical = count?.critical ?? 0;
  const own = signIn.ok ? signIn.data.unseen : 0;
  const noCount = alerts !== "none" && !alerts.ok;
  const unwatched = count !== null && count.watching !== "running";
  const total = unseen + own;
  const parts = [
    ...(unseen > 0 ? [`${unseen} not seen${critical > 0 ? `, ${critical} critical` : ""}`] : []),
    ...(own > 0 ? [`${own} about your sign-in`] : []),
    ...(total === 0 && signIn.ok && !noCount ? ["none to see"] : []),
    ...(noCount ? ["count unavailable"] : signIn.ok ? [] : ["sign-in notices unavailable"]),
    ...(unwatched ? ["nobody is watching the bot"] : []),
  ];
  const calm = signIn.ok && !noCount;
  return {
    mark: total > 0 ? (total > 99 ? "99+" : String(total)) : calm ? (unwatched ? "!" : null) : "?",
    critical: critical > 0,
    name: `Notifications: ${parts.join("; ")}`,
  };
}
