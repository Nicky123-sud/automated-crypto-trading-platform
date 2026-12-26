import { BRAND } from "@/lib/brand";

/** The name as text: "Afrika" in the text colour and "FX" in the accent. Read as one word. */
export function Wordmark() {
  return (
    <span className="brand" translate="no">
      <span className="visually-hidden">{BRAND.name}</span>
      <span aria-hidden="true">
        {BRAND.name.slice(0, -2)}
        <span className="brand-accent">{BRAND.name.slice(-2)}</span>
      </span>
    </span>
  );
}
