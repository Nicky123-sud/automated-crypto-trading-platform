import Link from "next/link";

import { Icon } from "@/components/Icon";

import type { BellView } from "./view";

/** Sent by the page after either kind of mark, so that the bell counts again at once. */
export const ALERTS_CHANGED = "alerts-changed";

/** The number is read with its meaning; the mark alone is only for the eye. */
export function Bell({ view }: { view: BellView }) {
  return (
    <Link className="bell" href="/notifications" aria-label={view.name} title={view.name}>
      <Icon name="notifications" />
      {view.mark === null ? null : (
        <span className={view.critical ? "bell-mark bell-critical" : "bell-mark"} aria-hidden="true">
          {view.mark}
        </span>
      )}
    </Link>
  );
}
