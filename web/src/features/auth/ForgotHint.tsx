import Link from "next/link";

/** What a person who forgot their password can do: S6-18 by email if that is switched on, else TD-54. */
export function ForgotHint({ byEmail }: { byEmail: boolean }) {
  if (!byEmail) {
    return <p className="muted">Forgot your password? Ask the person who invited you for a reset link.</p>;
  }
  return (
    <p>
      <Link href="/forgot">Forgot password?</Link>
    </p>
  );
}
