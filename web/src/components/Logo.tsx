import type { StaticImageData } from "next/image";

import { BRAND } from "@/lib/brand";

import stackedLight from "../../public/branding/afrikafx-logo-stacked.svg";
import stackedDark from "../../public/branding/afrikafx-logo-stacked-dark.svg";
import symbolLight from "../../public/branding/afrikafx-symbol.svg";
import symbolDark from "../../public/branding/afrikafx-symbol-dark.svg";

/**
 * The approved artwork (S2-15a), imported so that the build serves it from `/_next/static`: the
 * sign-in gate sends every other file to /login, and the sign-in page needs its logo.
 */
function Artwork({ dark, light, alt, className }: { dark: StaticImageData; light: StaticImageData; alt: string; className: string }) {
  return (
    <picture>
      <source media="(prefers-color-scheme: light)" srcSet={light.src} width={light.width} height={light.height} />
      <img className={className} src={dark.src} width={dark.width} height={dark.height} alt={alt} />
    </picture>
  );
}

/** Symbol, name and tagline, for the sign-in and sign-out pages. */
export function StackedLogo() {
  return <Artwork dark={stackedDark} light={stackedLight} alt={`${BRAND.name}. ${BRAND.tagline}`} className="logo-stacked" />;
}

/** The symbol alone, always beside the name in text, so a screen reader skips it. */
export function LogoSymbol() {
  return <Artwork dark={symbolDark} light={symbolLight} alt="" className="logo-symbol" />;
}
