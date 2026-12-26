import { type Column, DataTable } from "@/components/DataTable";
import { DateRange, Filters, SelectField } from "@/components/Filters";
import { Pagination } from "@/components/Pagination";

import { type EventRow, type Events, type Filter, TYPES } from "./view";

/** The Activity Logs page, presentational only: every value comes from the API's answer. */

const COLUMNS: readonly Column<EventRow>[] = [
  { key: "at", header: "Time", cell: (e) => e.at },
  { key: "what", header: "What happened", cell: (e) => e.description },
  { key: "severity", header: "Severity", cell: (e) => (e.critical ? <strong>{e.severity}</strong> : e.severity) },
  { key: "by", header: "By", cell: (e) => e.by, secondary: true },
  { key: "type", header: "Type", cell: (e) => e.type, secondary: true },
  { key: "details", header: "Details", cell: (e) => e.details, secondary: true },
  { key: "reference", header: "Reference", cell: (e) => e.reference, secondary: true },
];
const USER: Column<EventRow> = { key: "user", header: "User ID", cell: (e) => e.userId, secondary: true };

interface Props {
  /** The account's name, null for the platform's own events, undefined while it is not known. */
  account: string | null | undefined;
  events: Events;
  filter: Filter;
  loadingMore?: boolean;
  moreFailed?: boolean;
  onMore?: () => void;
}

export function Activity({ account, events, filter, loadingMore = false, moreFailed = false, onMore }: Props) {
  return (
    <>
      <p className="muted">
        {account === undefined
          ? null
          : account === null
            ? "The platform's own events, not those of any account. "
            : `Events of ${account} only. `}
        Newest first. Nobody can change or delete them here.
        {events.asOf ? ` Read at ${events.asOf}.` : null}
      </p>
      <Filters label="Filter the activity">
        <SelectField name="type" label="Type" value={filter.type} options={TYPES} />
        <DateRange from={filter.from} to={filter.to} />
      </Filters>
      <DataTable
        caption="Activity"
        columns={account === null ? [...COLUMNS, USER] : COLUMNS}
        rowKey={(e) => e.reference}
        state={events.state}
      />
      <Pagination
        hasMore={events.nextCursor !== null}
        loading={loadingMore}
        failed={moreFailed}
        onMore={() => onMore?.()}
      />
    </>
  );
}
