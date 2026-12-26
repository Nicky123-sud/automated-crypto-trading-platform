/** What the "Your sessions" page shows, from the API's answer only (TD-32, A40). */

import type { ApiResult } from "@/api/client";
import type { OwnSession, OwnSessions } from "@/api/security";

import { when } from "@/features/security-keys/keys";

export interface SessionLine {
  id: string;
  /** "Chrome on Windows": the browser's own claim, so only a hint. */
  name: string;
  view: string;
  signedIn: string;
  lastUsed: string;
  ends: string;
  current: boolean;
}

export type SessionsView =
  | { kind: "checking" }
  | { kind: "signin" }
  | { kind: "unavailable" }
  | { kind: "ready"; lines: SessionLine[]; idleMinutes: string };

const BROWSERS: Record<OwnSession["browser"], string> = {
  chrome: "Chrome",
  edge: "Edge",
  firefox: "Firefox",
  safari: "Safari",
  other: "Unknown browser",
};
const SYSTEMS: Record<OwnSession["system"], string> = {
  windows: "Windows",
  macos: "macOS",
  linux: "Linux",
  android: "Android",
  ios: "iPhone or iPad",
  other: "an unknown system",
};

function line(session: OwnSession): SessionLine {
  return {
    id: session.id,
    name: `${BROWSERS[session.browser]} on ${SYSTEMS[session.system]}`,
    view: session.context === "admin" ? "Admin view" : "Account view",
    signedIn: when(session.created_at),
    lastUsed: when(session.last_seen_at),
    ends: when(session.expires_at),
    current: session.current,
  };
}

export function sessionsView(result: ApiResult<OwnSessions>): SessionsView {
  if (!result.ok) return { kind: result.status === 401 ? "signin" : "unavailable" };
  if (!Array.isArray(result.data.sessions)) return { kind: "unavailable" };
  return {
    kind: "ready",
    lines: result.data.sessions.map(line),
    idleMinutes: String(result.data.idle_minutes),
  };
}
