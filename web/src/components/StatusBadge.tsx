/**
 * The only status words the dashboard may show (docs/brand/DESIGN_SYSTEM.md, section 7). Each has a
 * symbol and a word, never a colour alone. Anything else reads UNVERIFIED: an unknown state is
 * never made to look like a known one. Every symbol is in the Inter file we serve: a sign from a
 * fallback font would have another shape and width on each computer.
 */
const STATUSES = {
  RUNNING: { tone: "positive", symbol: "●" },
  STOPPED: { tone: "neutral", symbol: "■" },
  HALTED: { tone: "danger", symbol: "■" },
  WARNING: { tone: "warning", symbol: "▲" },
  UNVERIFIED: { tone: "warning", symbol: "?" },
  "STALE DATA": { tone: "warning", symbol: "↺" },
  "STOPS CONFIRMED": { tone: "info", symbol: "✓" },
  "LOCAL DRY-RUN": { tone: "info", symbol: "◇" },
  "PAPER TRADING": { tone: "info", symbol: "◇" },
  TESTNET: { tone: "info", symbol: "◆" },
  "ENVIRONMENT UNVERIFIED": { tone: "warning", symbol: "▲" },
} as const;

export type Status = keyof typeof STATUSES;
export const STATUS_WORDS = Object.keys(STATUSES) as Status[];

export function toStatus(word: string | null | undefined): Status {
  return word && Object.hasOwn(STATUSES, word) ? (word as Status) : "UNVERIFIED";
}

/** `about` names what the status belongs to for a screen reader, for example "Bot". */
export function StatusBadge({ status, about }: { status: string | null | undefined; about?: string }) {
  const known = toStatus(status);
  const { tone, symbol } = STATUSES[known];
  return (
    <span className={`status status-${tone}`}>
      {about ? <span className="visually-hidden">{about}: </span> : null}
      <span aria-hidden="true">{symbol}</span> {known}
    </span>
  );
}
