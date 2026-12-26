/** What the Security keys page shows, from the API's answer only (S2-05b, A40). */

import type { ApiResult } from "@/api/client";
import type { SecurityKey } from "@/api/security";

export interface KeyRow {
  id: string;
  label: string;
  active: boolean;
  added: string;
  lastUsed: string;
  /** Null while active. */
  revoked: string | null;
  synced: string;
}

export type KeysView =
  | { kind: "checking" }
  | { kind: "signin" }
  | { kind: "unavailable" }
  | { kind: "ready"; active: KeyRow[]; revoked: KeyRow[] };

/** "2026-12-25T10:05:00+00:00" -> "25 Dec 2026, 10:05 UTC"; anything unreadable -> "unavailable". */
export function when(iso: string | null | undefined): string {
  const at = new Date(iso ?? "");
  if (isNaN(at.getTime())) return "unavailable";
  const day = at.toLocaleDateString("en-GB", {
    day: "numeric",
    month: "short",
    year: "numeric",
    timeZone: "UTC",
  });
  return `${day}, ${at.toISOString().slice(11, 16)} UTC`;
}

function row(key: SecurityKey): KeyRow {
  return {
    id: key.id,
    label: key.label,
    active: key.revoked_at === null,
    added: when(key.created_at),
    lastUsed: key.last_used_at === null ? "never" : when(key.last_used_at),
    revoked: key.revoked_at === null ? null : when(key.revoked_at),
    synced: key.backup_eligible ? "Can be copied to your other devices" : "Stays on this key only",
  };
}

export function keysView(result: ApiResult<SecurityKey[]>): KeysView {
  if (!result.ok) return { kind: result.status === 401 ? "signin" : "unavailable" };
  if (!Array.isArray(result.data)) return { kind: "unavailable" };
  const rows = result.data.map(row);
  return { kind: "ready", active: rows.filter((r) => r.active), revoked: rows.filter((r) => !r.active) };
}
