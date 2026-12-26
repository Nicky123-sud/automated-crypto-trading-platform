"use client";

import { createContext, useContext } from "react";

import type { AccountSummary } from "@/api/client";

/** The active account as the API's session answer names it, from the shell to the page it wraps. */
export const ActiveAccountContext = createContext<AccountSummary | null>(null);

export const useActiveAccount = () => useContext(ActiveAccountContext);
