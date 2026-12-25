import { Wordmark } from "@/components/Wordmark";
import { LoginForm } from "@/features/auth/LoginForm";
import { BRAND } from "@/lib/brand";

export const metadata = { title: "Sign in" };

export default function LoginPage() {
  return (
    <>
      <header className="login-brand">
        <Wordmark />
        <p>{BRAND.productLine}</p>
        <p className="muted">{BRAND.tagline}</p>
      </header>
      <LoginForm />
    </>
  );
}
