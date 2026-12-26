/** What the Activity Logs page shows (S2-21), from the API's answer only. */

import type { ActivityPage, ActivityQuery, ActivityType, ApiResult, CurrentSession, PlatformActivityPage } from "@/api/client";
import type { DataState } from "@/components/state";

export const TYPES: readonly { value: ActivityType; label: string }[] = [
  { value: "security", label: "Security" },
  { value: "access", label: "Access" },
  { value: "strategy", label: "Strategy" },
  { value: "risk", label: "Risk" },
  { value: "capital", label: "Capital" },
  { value: "trading", label: "Trading" },
  { value: "system", label: "System" },
];
const SEVERITY = { info: "Info", warning: "Warning", critical: "Critical" } as const;

export interface EventRow {
  reference: string;
  at: string;
  type: string;
  severity: string;
  critical: boolean;
  description: string;
  by: string;
  details: string;
  /** Only in the platform owner's list. */
  userId: string | null;
}
export interface Events {
  state: DataState<readonly EventRow[]>;
  nextCursor: string | null;
  asOf: string | null;
  signin: boolean;
}

/** The choice in the page's address: whole days in UTC, the last one included. */
export interface Filter {
  type?: ActivityType;
  from?: string;
  to?: string;
}

function day(value: unknown): string | undefined {
  if (typeof value !== "string" || !/^\d{4}-\d{2}-\d{2}$/.test(value)) return undefined;
  const at = new Date(`${value}T00:00:00Z`);
  return !isNaN(at.getTime()) && at.toISOString().startsWith(value) ? value : undefined;
}

/** Anything in the address that is not a choice this page offers is left out. */
export function filterOf(params: Record<string, string | string[] | undefined>): Filter {
  const filter: Filter = {};
  const type = TYPES.find((t) => t.value === params.type)?.value;
  const from = day(params.from);
  const to = day(params.to);
  if (type) filter.type = type;
  if (from) filter.from = from;
  if (to) filter.to = to;
  return filter;
}

const DAY_MS = 86_400_000;

export function queryOf({ type, from, to }: Filter, cursor?: string): ActivityQuery {
  const query: ActivityQuery = {};
  if (type) query.type = type;
  if (from) query.since = `${from}T00:00:00Z`;
  if (to) query.until = new Date(Date.parse(`${to}T00:00:00Z`) + DAY_MS).toISOString();
  if (cursor) query.cursor = cursor;
  return query;
}

/** "2026-12-25T10:05:07.123+00:00" -> "2026-12-25 10:05:07 UTC". */
export function utc(iso: string): string {
  const at = new Date(iso);
  return isNaN(at.getTime()) ? "unavailable" : `${at.toISOString().slice(0, 19).replace("T", " ")} UTC`;
}

function row(item: ActivityPage["items"][number] | PlatformActivityPage["items"][number]): EventRow {
  const details = Object.entries(item.details).map(([name, value]) => `${name.replace(/_/g, " ")}: ${value}`);
  return {
    reference: item.reference,
    at: utc(item.at),
    type: TYPES.find((t) => t.value === item.type)?.label ?? "System",
    severity: SEVERITY[item.severity],
    critical: item.severity === "critical",
    description: item.description,
    by: item.by.charAt(0).toUpperCase() + item.by.slice(1),
    details: details.length > 0 ? details.join("; ") : "none",
    userId: "user_id" in item ? (item.user_id ?? "none") : null,
  };
}

export const LOADING: Events = { state: { kind: "loading" }, nextCursor: null, asOf: null, signin: false };

const refused = (state: Events["state"], signin = false): Events => ({ state, nextCursor: null, asOf: null, signin });

/** The active account; null for the admin view; undefined when there is nothing to read. */
export function scopeOf(session: ApiResult<CurrentSession>): { id: string; name: string } | null | undefined {
  if (!session.ok) return undefined;
  if (session.data.context === "admin") return null;
  const active = session.data.accounts.find((a) => a.account_id === session.data.active_account_id);
  return active && { id: active.account_id, name: active.display_name };
}

export function noScope(session: ApiResult<CurrentSession>): Events {
  if (session.ok) return refused({ kind: "forbidden", reason: "Select an account to see its activity." });
  return session.status === 401 ? refused({ kind: "loading" }, true) : refused({ kind: "error" });
}

export function eventsView(result: ApiResult<ActivityPage | PlatformActivityPage>, filtered: boolean): Events {
  if (!result.ok) {
    if (result.status === 401) return refused({ kind: "loading" }, true);
    if (result.status === 403) {
      return refused({
        kind: "forbidden",
        reason: "The platform's own activity is for the platform owner.",
      });
    }
    return refused({ kind: "error" });
  }
  const { items, next_cursor, as_of } = result.data;
  if (!Array.isArray(items)) return refused({ kind: "error" });
  const message = filtered ? "Nothing matches this filter." : "Nothing is recorded yet.";
  return {
    state: items.length > 0 ? { kind: "ready", data: items.map(row) } : { kind: "empty", message },
    nextCursor: next_cursor,
    asOf: utc(as_of),
    signin: false,
  };
}

/** Older events after the ones shown; null when they could not be read. */
export function withOlder(shown: Events, older: Events): Events | null {
  if (shown.state.kind !== "ready") return null;
  if (older.state.kind === "empty") return { ...shown, nextCursor: null };
  if (older.state.kind !== "ready") return null;
  return {
    ...shown,
    state: { kind: "ready", data: [...shown.state.data, ...older.state.data] },
    nextCursor: older.nextCursor,
  };
}
