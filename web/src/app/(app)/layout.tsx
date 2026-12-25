import type { ReactNode } from "react";

import { ShellClient } from "@/features/shell/ShellClient";

/** Every signed-in page shares one shell (S2-15j); /login and /logout are outside it. */
export default function SignedInLayout({ children }: { children: ReactNode }) {
  return <ShellClient>{children}</ShellClient>;
}
