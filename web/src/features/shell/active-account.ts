"use client";

import { createContext, useContext } from "react";

import type { AccountSummary } from "@/api/client";

/** The active account as the API's session answer names it, from the shell to the page it wraps. */
export const ActiveAccountContext = createContext<AccountSummary | null>(null);

export const useActiveAccount = () => useContext(ActiveAccountContext);

/** Which view the session is in, for a page that both views may open but that differs between them. */
export const ViewContext = createContext<"viewer" | "admin">("viewer");

export const useView = () => useContext(ViewContext);
