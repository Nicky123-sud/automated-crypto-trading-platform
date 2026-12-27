"use client";

import { useRouter } from "next/navigation";
import { useCallback, useEffect } from "react";

import type { ApiResult } from "@/api/client";

import { usePolled } from "./usePolled";

/** These reads count against the API's 20 a minute, so they repeat every 30 s, not every 15. */
const EVERY_MS = 30_000;

/** Repeats a read of one account, and goes to sign-in when the session has ended. */
export function useAccountRead<T>(
  read: (accountId: string) => Promise<ApiResult<T>>,
  accountId: string | null,
): ApiResult<T> | null {
  const router = useRouter();
  const load = useCallback(() => read(accountId ?? ""), [read, accountId]);
  const result = usePolled(accountId === null ? null : load, EVERY_MS);
  const ended = result !== null && !result.ok && result.status === 401;
  useEffect(() => {
    if (ended) router.replace("/login");
  }, [ended, router]);
  return result;
}
