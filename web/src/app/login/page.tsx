import { Canary } from "@/features/canary/Canary";
import { LoginForm } from "@/features/auth/LoginForm";

export const metadata = { title: "Sign in · Trading platform" };

export default function LoginPage() {
  return (
    <>
      <Canary />
      <LoginForm />
    </>
  );
}
