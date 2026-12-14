/**
 * Backtest pages (S3-11 Part B): pure views computed from S3-11 Part A's answers, and nothing else.
 *
 * Every value shown carries its label: SIMULATED (a research result, never live) or UNAVAILABLE
 * (no value: the screen says so in words and never shows a placeholder number). Report bodies and
 * charts are never served by the API, so both are always an explicit UNAVAILABLE state with the
 * API's reason. A run recorded before the runner evaluated G1 shows "not evaluated". Win rate is
 * never shown alone: only inside the full metric table (S3-11 acceptance criteria).
 */

import type { ApiResult, BacktestPage, BacktestRun } from "@/api/client";

export type Label = "SIMULATED" | "UNAVAILABLE";

export interface Shown {
  text: string;
  label: Label;
}

export type VerdictStatus = "pass" | "fail" | "inconclusive" | "not_evaluated";

export interface VerdictView {
  status: VerdictStatus;
  /** "pass", "fail", "inconclusive" or "not evaluated". */
  text: string;
  label: Label;
  /** Criterion name and whether it was met; empty when not evaluated. */
  criteria: { name: string; met: boolean }[];
  /** B1/C2: the API's fixed reason while the verdict is provisional (#223); null otherwise. */
  provisionalReason: string | null;
}

export interface RunRowView {
  id: string;
  strategy: Shown;
  runKind: Shown;
  period: Shown;
  pairs: Shown;
  created: Shown;
  verdict: VerdictView;
}

export interface RunDetailView extends RunRowView {
  configHash: Shown;
  inputsHash: Shown;
  artifact: Shown;
  codeCommit: Shown;
  metrics: { name: string; value: Shown }[];
  /** Why win rate is held back, when the run reported it with nothing else. */
  metricsNote: string | null;
  reportBody: { label: "UNAVAILABLE"; reason: string };
  charts: { label: "UNAVAILABLE"; reason: string };
}

/** The states every backtest page can be in, besides its data. */
export type Gate =
  | { kind: "checking" }
  | { kind: "signin" }
  | { kind: "forbidden" }
  | { kind: "unavailable" }
  | { kind: "not_found" };

export type ListView = Gate | { kind: "ready"; rows: RunRowView[]; total: number };
export type DetailView = Gate | { kind: "ready"; run: RunDetailView };

const UNAVAILABLE_TEXT = "unavailable";
const NO_BODY_REASON = "The report body is not served.";

function label(raw: string | undefined | null): Label {
  return raw === "simulated" ? "SIMULATED" : "UNAVAILABLE";
}

function shown(raw: { value?: string | number | null; label?: string | null }): Shown {
  const l = label(raw.label);
  if (l === "UNAVAILABLE" || raw.value === null || raw.value === undefined) {
    return { text: UNAVAILABLE_TEXT, label: "UNAVAILABLE" };
  }
  return { text: String(raw.value), label: l };
}

function day(iso: string): string {
  return iso.slice(0, 10); // the API's UTC timestamp; the date part only
}

function verdict(run: BacktestRun): VerdictView {
  const v = run.verdict;
  if (v.status === "not_evaluated" || label(v.label) === "UNAVAILABLE") {
    return {
      status: "not_evaluated",
      text: "not evaluated",
      label: "UNAVAILABLE",
      criteria: [],
      provisionalReason: null,
    };
  }
  // Provisional unless the API says otherwise: a missing flag is read as provisional (fail safe).
  const provisional = v.provisional !== false;
  return {
    status: v.status,
    text: provisional ? `${v.status} (provisional)` : v.status,
    provisionalReason: provisional
      ? v.provisional_reason || "The sideways-period rule awaits the owner's decision (#223)"
      : null,
    label: "SIMULATED",
    criteria: Object.entries(v.criteria ?? {})
      .sort(([a], [b]) => a.localeCompare(b))
      .map(([name, met]) => ({ name: name.replace(/_/g, " "), met })),
  };
}

function row(run: BacktestRun): RunRowView {
  const start = run.period_start;
  const end = run.period_end;
  const period =
    label(start.label) === "SIMULATED" && label(end.label) === "SIMULATED" && start.value && end.value
      ? { text: `${day(start.value)} to ${day(end.value)}`, label: "SIMULATED" as const }
      : { text: UNAVAILABLE_TEXT, label: "UNAVAILABLE" as const };
  const pairs =
    label(run.pairs.label) === "SIMULATED" && run.pairs.value && run.pairs.value.length > 0
      ? { text: run.pairs.value.join(", "), label: "SIMULATED" as const }
      : { text: UNAVAILABLE_TEXT, label: "UNAVAILABLE" as const };
  const created = shown(run.created_at);
  return {
    id: run.id,
    strategy: shown(run.strategy),
    runKind: shown(run.run_kind),
    period,
    pairs,
    created: created.label === "SIMULATED" ? { ...created, text: day(created.text) } : created,
    verdict: verdict(run),
  };
}

function metrics(run: BacktestRun): Pick<RunDetailView, "metrics" | "metricsNote"> {
  const all = Object.entries(run.metrics)
    .sort(([a], [b]) => a.localeCompare(b))
    .map(([name, value]) => ({ name: name.replace(/_/g, " "), value: shown(value) }));
  if (all.length === 1 && all[0]?.name === "win rate") {
    return { metrics: [], metricsNote: "Win rate is shown only with the full metric set." };
  }
  return { metrics: all, metricsNote: null };
}

export function detail(run: BacktestRun): RunDetailView {
  const sha = shown(run.artifact.sha256);
  const kind = shown(run.artifact.kind);
  const size = shown(run.artifact.size_bytes);
  const artifact =
    sha.label === "SIMULATED" && kind.label === "SIMULATED" && size.label === "SIMULATED"
      ? { text: `${kind.text}, ${size.text} bytes, sha256 ${sha.text}`, label: "SIMULATED" as const }
      : { text: UNAVAILABLE_TEXT, label: "UNAVAILABLE" as const };
  return {
    ...row(run),
    configHash: shown(run.config_hash),
    inputsHash: shown(run.inputs_hash),
    artifact,
    codeCommit: shown(run.code_commit),
    ...metrics(run),
    reportBody: { label: "UNAVAILABLE", reason: run.report_body.reason || NO_BODY_REASON },
    charts: { label: "UNAVAILABLE", reason: run.charts.reason || NO_BODY_REASON },
  };
}

function gate(result: { ok: false; status: number; code: string }): Gate {
  if (result.status === 401) return { kind: "signin" };
  if (result.status === 403) return { kind: "forbidden" };
  if (result.status === 404) return { kind: "not_found" };
  return { kind: "unavailable" };
}

/** Only the admin context (platform admin or owner) may read research runs. */
export function gateForContext(context: "viewer" | "admin" | null): Gate | null {
  if (context === null) return { kind: "signin" };
  return context === "admin" ? null : { kind: "forbidden" };
}

export function listView(result: ApiResult<BacktestPage>): ListView {
  if (!result.ok) return gate(result);
  const items = Array.isArray(result.data.items) ? result.data.items : [];
  return { kind: "ready", rows: items.map(row), total: items.length === 0 ? 0 : result.data.total };
}

export function detailView(result: ApiResult<BacktestRun>): DetailView {
  if (!result.ok) return gate(result);
  return { kind: "ready", run: detail(result.data) };
}
