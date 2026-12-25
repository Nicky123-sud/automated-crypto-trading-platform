import type { ReactNode } from "react";

/**
 * Filters are a plain GET form: the choice lives in the page address, so it can be shared and is
 * never kept in browser storage.
 */
export function Filters({ label, children }: { label: string; children: ReactNode }) {
  return (
    <form className="filters" method="get" role="search" aria-label={label}>
      {children}
      <button type="submit" className="btn btn-secondary">
        Apply
      </button>
    </form>
  );
}

interface FieldProps {
  name: string;
  label: string;
  value?: string;
}

export function SelectField({ name, label, value, options }: FieldProps & { options: readonly { value: string; label: string }[] }) {
  return (
    <label>
      {label}
      <select name={name} defaultValue={value ?? ""}>
        <option value="">All</option>
        {options.map((o) => (
          <option key={o.value} value={o.value}>
            {o.label}
          </option>
        ))}
      </select>
    </label>
  );
}

export function SearchField({ name, label, value }: FieldProps) {
  return (
    <label>
      {label}
      <input type="search" name={name} defaultValue={value} />
    </label>
  );
}

/** Whole days in UTC, like every time in the platform (A44). */
export function DateRange({ from, to }: { from?: string; to?: string }) {
  return (
    <fieldset>
      <legend>Dates (UTC)</legend>
      <label>
        From
        <input type="date" name="from" defaultValue={from} max={to} />
      </label>
      <label>
        To
        <input type="date" name="to" defaultValue={to} min={from} />
      </label>
    </fieldset>
  );
}
