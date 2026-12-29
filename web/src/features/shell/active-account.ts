"use client";

import { createContext, useContext } from "react";

import type { AccountSummary } from "@/api/client";

/** The active account as the API's session answer names it, from the shell to the page it wraps. */
export const ActiveAccountContext = createContext<AccountSummary | null>(null);

/** Which of the two views the session is in, for a page that both views have. */
export const ViewContext = createContext<"viewer" | "admin">("viewer");

export const useView = () => useContext(ViewContext);

export const useActiveAccount = () => useContext(ActiveAccountContext);
