import { StackedLogo } from "@/components/Logo";
import { LoginForm } from "@/features/auth/LoginForm";
import { BRAND } from "@/lib/brand";

export const metadata = { title: "Sign in" };

export default function LoginPage() {
  return (
    <>
      <header className="login-brand">
        <StackedLogo />
        <p>{BRAND.productLine}</p>
      </header>
      <LoginForm />
    </>
  );
}
