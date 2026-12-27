"use client";

import { useEffect, useState } from "react";

import type { ApiResult } from "@/api/client";

const REFRESH_MS = 15_000;

/** Reads at once and then every `everyMs` (15 s). `null` until the first answer; `read` null reads nothing. */
export function usePolled<T>(
  read: (() => Promise<ApiResult<T>>) | null,
  everyMs: number = REFRESH_MS,
): ApiResult<T> | null {
  const [result, setResult] = useState<ApiResult<T> | null>(null);
  useEffect(() => {
    if (read === null) return;
    let live = true;
    const load = async () => {
      const next = await read();
      if (live) setResult(next); // a failed read replaces the old answer
    };
    void load();
    const timer = window.setInterval(() => void load(), everyMs);
    return () => {
      live = false;
      window.clearInterval(timer);
    };
  }, [read, everyMs]);
  return result;
}
