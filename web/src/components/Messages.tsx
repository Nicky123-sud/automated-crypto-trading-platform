import type { ReactNode } from "react";

import { IconButton } from "./Button";

type Tone = "danger" | "warning" | "info" | "positive";
const WORDS: Record<Tone, string> = { danger: "Problem", warning: "Warning", info: "Note", positive: "Done" };

/** A message that stays on the page. Danger and warning are announced at once. */
export function AlertBanner({ tone, children }: { tone: Tone; children: ReactNode }) {
  return (
    <div className={`banner banner-${tone}`} role={tone === "danger" || tone === "warning" ? "alert" : "status"}>
      <strong>{WORDS[tone]}:</strong> {children}
    </div>
  );
}

/** The result of something the user just did. Never used for trading or system events. */
export function Toast({ tone, onDismiss, children }: { tone: Tone; onDismiss: () => void; children: ReactNode }) {
  return (
    <div className="toast">
      <AlertBanner tone={tone}>{children}</AlertBanner>
      <IconButton icon="close" label="Dismiss" onClick={onDismiss} />
    </div>
  );
}
