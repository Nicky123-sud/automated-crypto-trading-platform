import { StackedLogo } from "@/components/Logo";
import { LogoutRunner } from "@/features/auth/LogoutRunner";

export const metadata = { title: "Sign out" };

export default function LogoutPage() {
  return (
    <>
      <header className="login-brand">
        <StackedLogo />
      </header>
      <LogoutRunner />
    </>
  );
}
