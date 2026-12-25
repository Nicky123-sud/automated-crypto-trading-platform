import type { ReactNode } from "react";

import { DataView } from "./DataView";
import type { DataState } from "./state";

export interface Column<Row> {
  key: string;
  /** Include the unit where there is one, for example "Price (USDT)". */
  header: string;
  cell: (row: Row) => ReactNode;
  numeric?: boolean;
  /** Hidden below 768 px; the row's "Details" shows it there instead. */
  secondary?: boolean;
}

interface Props<Row> {
  caption: string;
  /** For a table under its own heading: the caption is then read, not shown. */
  hideCaption?: boolean;
  columns: readonly Column<Row>[];
  rowKey: (row: Row) => string;
  state: DataState<readonly Row[]>;
}

function classes(column: { numeric?: boolean; secondary?: boolean }): string | undefined {
  return [column.numeric ? "num" : "", column.secondary ? "secondary" : ""].filter(Boolean).join(" ") || undefined;
}

export function DataTable<Row>({ caption, hideCaption = false, columns, rowKey, state }: Props<Row>) {
  const secondary = columns.filter((c) => c.secondary);
  return (
    <DataView name={caption} state={state}>
      {(rows) => (
        <div className="table-scroll">
          <table className="data-table">
            <caption className={hideCaption ? "visually-hidden" : undefined}>{caption}</caption>
            <thead>
              <tr>
                {columns.map((c) => (
                  <th key={c.key} scope="col" className={classes(c)}>
                    {c.header}
                  </th>
                ))}
                {secondary.length > 0 ? (
                  <th scope="col" className="details-cell">
                    More
                  </th>
                ) : null}
              </tr>
            </thead>
            <tbody>
              {rows.map((row) => (
                <tr key={rowKey(row)}>
                  {columns.map((c, i) =>
                    i === 0 ? (
                      <th key={c.key} scope="row" className={classes(c)}>
                        {c.cell(row)}
                      </th>
                    ) : (
                      <td key={c.key} className={classes(c)}>
                        {c.cell(row)}
                      </td>
                    ),
                  )}
                  {secondary.length > 0 ? (
                    <td className="details-cell">
                      <details>
                        <summary>Details</summary>
                        <dl>
                          {secondary.map((c) => (
                            <div key={c.key}>
                              <dt>{c.header}</dt>
                              <dd>{c.cell(row)}</dd>
                            </div>
                          ))}
                        </dl>
                      </details>
                    </td>
                  ) : null}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </DataView>
  );
}
