/**
 * The eight states every data component can show (docs/brand/DESIGN_SYSTEM.md, section 10). Only
 * `ready`, `stale` and `halted` can carry data, so a component cannot show a number in any other.
 */
export type DataState<T> =
  | { kind: "loading" }
  | { kind: "ready"; data: T }
  | { kind: "empty"; message: string }
  | { kind: "unavailable"; reason?: string | null }
  | { kind: "stale"; data: T; since: string | null }
  | { kind: "halted"; data: T | null; reason: string | null }
  | { kind: "error"; reason?: string | null }
  | { kind: "forbidden"; reason?: string | null };
