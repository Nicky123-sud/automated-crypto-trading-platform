import type { HaltRowView, HaltView } from "@/features/overview/view";

function haltText(name: string, row: HaltRowView): string {
  if (row.state === "unavailable") {
    return `${name}: halt state unavailable`;
  }
  if (row.state === "running") {
    return `${name}: not halted`;
  }
  const parts = [`${name}: HALTED`];
  if (row.level) parts.push(`level ${row.level}`);
  if (row.reason) parts.push(row.reason);
  if (row.since) parts.push(`since ${row.since}`);
  return parts.join(" · ");
}

export function HaltBanner({ view }: { view: HaltView }) {
  const halted = view.account.state === "halted" || view.platform.state === "halted";
  const unknown = view.account.state === "unavailable" || view.platform.state === "unavailable";
  const tone = halted ? "halt-on" : unknown ? "halt-unknown" : "halt-off";
  return (
    <section className={`halt ${tone}`} role={halted || unknown ? "alert" : "status"} aria-label="Halt state">
      <p>{haltText("Account", view.account)}</p>
      <p>{haltText("Platform", view.platform)}</p>
    </section>
  );
}
