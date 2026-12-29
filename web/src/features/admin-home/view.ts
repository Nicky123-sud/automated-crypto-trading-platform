/**
 * The platform's home page (S2-26, #492): is anything wrong, and where does the owner act?
 *
 * Every card comes from one read and stands alone: a read that failed says "unavailable" and never
 * zero, and leaves the other cards as they are. A read this role may not make (403) has no card.
 * Counts only: no balance, profit, order or position, and nothing added up over accounts' money.
 */
import type { ApiResult, EveryHalt, PlatformActivityPage, Prices, SystemHealth } from "@/api/client";
import type { MachineAlerts, OpenInvitation, PlatformAccount, PlatformUser } from "@/api/security";
import { type EventRow, eventsView } from "@/features/activity/view";
import { haltEntries } from "@/features/emergency-stop/view";
import { alertStatus, alertWords } from "@/features/notifications/view";
import { serviceViews } from "@/features/system/view";
import { utcSecond } from "@/lib/time";

/** `count` is a plain number of things: neither good nor bad. */
export type CardState = "problem" | "unavailable" | "checking" | "good" | "count";

export interface MachineLine {
  kind: string;
  text: string;
  advice: string | null;
  seen: boolean;
}
export interface HomeCard {
  id: "halts" | "services" | "machine" | "accounts" | "users" | "invitations";
  title: string;
  state: CardState;
  lines: string[];
  link: { href: string; text: string } | null;
  machine?: MachineLine[];
}

/** `null`: no answer yet. */
type Read<T> = ApiResult<T> | null;
export interface Reads {
  halts: Read<EveryHalt>;
  health: Read<SystemHealth>;
  prices: Read<Prices>;
  machine: Read<MachineAlerts>;
  accounts: Read<PlatformAccount[]>;
  users: Read<PlatformUser[]>;
  invitations: Read<OpenInvitation[]>;
}

const TITLES: Record<HomeCard["id"], string> = {
  halts: "Halts",
  services: "Services",
  machine: "Backups, computer and email",
  accounts: "Accounts",
  users: "Users",
  invitations: "Open invitations",
};
const LINKS: Record<HomeCard["id"], HomeCard["link"]> = {
  halts: { href: "/emergency-stop", text: "See every halt" },
  services: { href: "/system-health", text: "See every service" },
  machine: null, // it is dealt with here
  accounts: { href: "/accounts", text: "See every account" },
  users: { href: "/users", text: "See every user" },
  invitations: { href: "/users", text: "See the open invitations" },
};

const card = (id: HomeCard["id"], state: CardState, lines: string[]): HomeCard => ({ id, title: TITLES[id], state, lines, link: LINKS[id] });
const unavailable = (id: HomeCard["id"]) => card(id, "unavailable", ["It could not be read, so its state is not known."]);
const some = (n: number, one: string, many: string) => `${n} ${n === 1 ? one : many}`;

function cardOf<T>(id: HomeCard["id"], read: Read<T>, of: (data: T) => HomeCard): HomeCard | null {
  if (read === null) return card(id, "checking", ["Checking…"]);
  if (read.ok) return of(read.data);
  return read.status === 403 ? null : unavailable(id);
}

const list = <T,>(id: HomeCard["id"], of: (rows: T[]) => HomeCard) => (data: T[]) => (Array.isArray(data) ? of(data) : unavailable(id));

function haltsCard(read: Read<EveryHalt>): HomeCard | null {
  return cardOf("halts", read, () => {
    const entries = haltEntries(read);
    if (entries === null) return unavailable("halts");
    const platform = entries.find((e) => e.id === "platform")?.row.state;
    const accounts = entries.filter((e) => e.id !== "platform");
    const halted = accounts.filter((e) => e.row.state === "halted").length;
    const unknown = accounts.filter((e) => e.row.state === "unavailable").length;
    const lines = [
      platform === "halted"
        ? "The whole platform is halted: no account makes new trades."
        : platform === "running"
          ? "The platform is not halted."
          : "Whether the platform is halted is not known.",
      ...(halted > 0 ? [some(halted, "account is halted.", "accounts are halted.")] : unknown > 0 ? [] : ["No account is halted."]),
      ...(unknown > 0 ? [`Whether ${some(unknown, "account is", "accounts are")} halted is not known.`] : []),
    ];
    return card("halts", platform !== "running" || halted + unknown > 0 ? "problem" : "good", lines);
  });
}

function servicesCard(health: Read<SystemHealth>, prices: Read<Prices>): HomeCard {
  if (health === null || prices === null) return card("services", "checking", ["Checking…"]);
  if (!health.ok || !Array.isArray(health.data.components)) return unavailable("services");
  const services = serviceViews(health, prices);
  const wrong = services.filter((s) => s.tone !== "good");
  if (wrong.length === 0) return card("services", "good", [`All ${services.length} services are healthy.`]);
  return card(
    "services",
    "problem",
    wrong.map((s) => `${s.name}: ${s.state}${s.reason ? ` (${s.reason})` : ""}`),
  );
}

function machineCard(read: Read<MachineAlerts>): HomeCard | null {
  return cardOf("machine", read, ({ items, watching, last_round_at }) => {
    if (!Array.isArray(items)) return unavailable("machine");
    const machine = items.map((item): MachineLine => {
      const [what, advice] = alertWords(item.kind);
      const since = utcSecond(item.opened_at);
      return {
        kind: item.kind,
        text: `${what}. ${item.severity === "critical" ? "Critical. " : ""}${alertStatus(item)}. First found ${since ?? "at an unknown time"}.`,
        advice: item.resolved_at === null ? advice : null,
        seen: item.acknowledged_at !== null,
      };
    });
    const watched = watching === "running";
    const lines =
      watching === "no_account"
        ? ["Nobody checks them: that starts when a practice bot has run for the first time."]
        : watched
          ? machine.length === 0
            ? ["Nothing is wrong, and nothing is waiting to be seen."]
            : []
          : [`Nobody is watching. The risk service has not finished a check in the last minute (last check: ${utcSecond(last_round_at) ?? "unknown"}).`];
    const state = machine.length > 0 ? "problem" : watched ? "good" : watching === "no_account" ? "unavailable" : "problem";
    return { ...card("machine", state, lines), machine };
  });
}

const URGENCY: Record<CardState, number> = { problem: 0, unavailable: 1, checking: 2, good: 3, count: 4 };

/** What is wrong first, then what is not known; otherwise in the order of the list below. */
export function homeCards(reads: Reads): HomeCard[] {
  const cards = [
    haltsCard(reads.halts),
    servicesCard(reads.health, reads.prices),
    machineCard(reads.machine),
    cardOf(
      "accounts",
      reads.accounts,
      list("accounts", (rows: PlatformAccount[]) => {
        const on = rows.filter((a) => a.status === "active").length;
        return card("accounts", "count", [`${on} active, ${rows.length - on} switched off.`]);
      }),
    ),
    cardOf(
      "users",
      reads.users,
      list("users", (rows: PlatformUser[]) => {
        const present = rows.filter((u) => !u.erased);
        const off = present.filter((u) => u.disabled).length;
        return card("users", "count", [`${present.length - off} active, ${off} disabled.`]);
      }),
    ),
    cardOf(
      "invitations",
      reads.invitations,
      list("invitations", (rows: OpenInvitation[]) =>
        card("invitations", "count", [rows.length === 0 ? "None." : `${some(rows.length, "invitation waits", "invitations wait")} for an answer.`]),
      ),
    ),
  ].filter((c): c is HomeCard => c !== null);
  if (firstStart(reads)) return sorted(cards.filter((c) => c.id !== "users" && c.id !== "invitations"));
  return sorted(cards);
}

const sorted = (cards: HomeCard[]) => cards.sort((a, b) => URGENCY[a.state] - URGENCY[b.state]);

/** Nobody but the owner is here, and nobody is invited. Only said when both lists were read. */
export function firstStart({ users, invitations }: Reads): boolean {
  if (!users?.ok || !invitations?.ok || !Array.isArray(users.data) || !Array.isArray(invitations.data)) return false;
  return users.data.filter((u) => !u.erased).length <= 1 && invitations.data.length === 0;
}

/** One sentence for the top of the page. It never says that all is well while something is unread. */
export function headline(cards: readonly HomeCard[]): { state: CardState; text: string } {
  const named = (state: CardState) => cards.filter((c) => c.state === state).map((c) => c.title.toLowerCase());
  const wrong = named("problem");
  if (wrong.length > 0) return { state: "problem", text: `Needs your attention: ${wrong.join(", ")}.` };
  if (named("checking").length > 0) return { state: "checking", text: "Checking the platform…" };
  const unread = named("unavailable");
  if (unread.length > 0) return { state: "unavailable", text: `Not known: ${unread.join(", ")}.` };
  return { state: "good", text: "Nothing is wrong on the platform." };
}

export const LATEST = 10;

/** The last platform events; null for a role that may not read them. */
export function latest(read: Read<PlatformActivityPage>): { kind: "checking" | "unavailable" } | { kind: "ready"; rows: readonly EventRow[] } | null {
  if (read === null) return { kind: "checking" };
  if (!read.ok) return read.status === 403 ? null : { kind: "unavailable" };
  const { state } = eventsView(read, false);
  if (state.kind === "ready") return { kind: "ready", rows: state.data.slice(0, LATEST) };
  return state.kind === "empty" ? { kind: "ready", rows: [] } : { kind: "unavailable" };
}
