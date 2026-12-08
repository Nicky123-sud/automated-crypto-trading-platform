import type { Metadata, Viewport } from "next";
import { headers } from "next/headers";
import type { ReactNode } from "react";

import "./globals.css";

export const metadata: Metadata = {
  title: "Trading platform",
  robots: { index: false, follow: false },
};

export const viewport: Viewport = { width: "device-width", initialScale: 1 };

export default async function RootLayout({ children }: { children: ReactNode }) {
  // Reading the request headers makes every page dynamic, so each response carries the fresh CSP
  // nonce set by the proxy (S2-09).
  await headers();
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}
