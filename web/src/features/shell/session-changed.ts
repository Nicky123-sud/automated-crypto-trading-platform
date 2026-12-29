"use client";

import { createContext } from "react";

/** Tells the shell to read the session again, when a page changed something it shows. */
export const SessionChangedContext = createContext<() => void>(() => undefined);
