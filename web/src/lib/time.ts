/** "2026-12-25T09:30:05.123+00:00" -> "2026-12-25 09:30:05 UTC"; anything unreadable -> null. */
export function utcSecond(iso: string | null | undefined): string | null {
  const at = new Date(iso ?? "");
  return isNaN(at.getTime()) ? null : `${at.toISOString().slice(0, 19).replace("T", " ")} UTC`;
}
