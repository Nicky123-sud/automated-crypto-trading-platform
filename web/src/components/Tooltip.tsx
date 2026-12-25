"use client";

import { type ReactNode, useId, useState } from "react";

/** Extra words on hover or keyboard focus. Escape hides them; the text is never the only source. */
export function Tooltip({ text, children }: { text: string; children: ReactNode }) {
  const id = useId();
  const [dismissed, setDismissed] = useState(false);
  const reset = () => setDismissed(false);
  return (
    <span className="tooltip" data-dismissed={dismissed} onMouseLeave={reset}>
      <button
        type="button"
        aria-describedby={id}
        onBlur={reset}
        onKeyDown={(event) => {
          if (event.key === "Escape") setDismissed(true);
        }}
      >
        {children}
      </button>
      <span role="tooltip" id={id}>
        {text}
      </span>
    </span>
  );
}
