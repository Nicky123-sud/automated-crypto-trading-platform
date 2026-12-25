import type { ReactNode } from "react";

import type { DataState } from "./state";
import { StatusBadge } from "./StatusBadge";

interface Props<T> {
  /** What is being shown, for example "Orders": used in every message. */
  name: string;
  state: DataState<T>;
  children: (data: T) => ReactNode;
}

/** The one place that decides what each of the eight states looks like. */
export function DataView<T>({ name, state, children }: Props<T>) {
  switch (state.kind) {
    case "loading":
      return (
        <div role="status" className="state">
          <span className="skeleton" aria-hidden="true" />
          <span className="visually-hidden">Loading {name}…</span>
        </div>
      );
    case "ready":
      return <>{children(state.data)}</>;
    case "empty":
      return <p className="state muted">{state.message}</p>;
    case "unavailable":
      return (
        <p className="state muted">
          <strong>UNAVAILABLE</strong>
          {state.reason ? `: ${state.reason}` : null}
        </p>
      );
    case "stale":
      return (
        <>
          <p className="state" role="status">
            <StatusBadge status="STALE DATA" /> {state.since ? `since ${state.since}` : "since an unknown time"}
          </p>
          <div className="is-stale">{children(state.data)}</div>
        </>
      );
    case "halted":
      return (
        <>
          <p className="state" role="status">
            <StatusBadge status="HALTED" /> {state.reason ?? "No reason was given."}
          </p>
          {state.data === null ? null : children(state.data)}
        </>
      );
    case "error":
      return (
        <p className="state state-error" role="alert">
          {name} could not be read{state.reason ? `: ${state.reason}` : "."} Nothing is shown instead.
        </p>
      );
    case "forbidden":
      return (
        <p className="state muted" role="alert">
          {state.reason ?? `${name} is not available in this view.`}
        </p>
      );
  }
}
