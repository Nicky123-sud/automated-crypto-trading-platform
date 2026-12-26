import type { Metadata, Viewport } from "next";
import localFont from "next/font/local";
import { headers } from "next/headers";
import type { ReactNode } from "react";

import { BRAND } from "@/lib/brand";

import appleIcon from "../../public/branding/afrikafx-app-icon-180.png";
import tabIcon from "../../public/branding/afrikafx-favicon.svg";

import "./globals.css";

// S2-15b-2: the original release files, served by this application (font-src 'self'). Sources,
// versions and hashes are in docs/brand/ASSET_REGISTER.md; fonts.test.ts checks them.
const inter = localFont({
  src: "./fonts/inter/InterVariable.woff2",
  weight: "100 900",
  display: "swap",
  variable: "--font-inter",
});
const spaceGrotesk = localFont({
  src: "./fonts/space-grotesk/SpaceGrotesk-Variable.woff2",
  weight: "300 700",
  display: "swap",
  variable: "--font-space-grotesk",
});

export const metadata: Metadata = {
  title: { default: BRAND.name, template: `%s · ${BRAND.name}` },
  applicationName: BRAND.name,
  description: BRAND.productLine,
  // Not app/icon.svg: the sign-in gate would redirect it, and the sign-in page would have no icon.
  icons: { icon: { url: tabIcon.src, type: "image/svg+xml" }, apple: appleIcon.src },
  robots: { index: false, follow: false },
};

export const viewport: Viewport = { width: "device-width", initialScale: 1 };

export default async function RootLayout({ children }: { children: ReactNode }) {
  // Reading the request headers makes every page dynamic, so each response carries the fresh CSP
  // nonce set by the proxy (S2-09).
  await headers();
  return (
    <html lang="en" className={`${inter.variable} ${spaceGrotesk.variable}`}>
      <body>{children}</body>
    </html>
  );
}
