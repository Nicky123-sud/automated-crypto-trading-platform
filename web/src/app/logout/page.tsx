import { Wordmark } from "@/components/Wordmark";
import { LogoutRunner } from "@/features/auth/LogoutRunner";

export const metadata = { title: "Sign out" };

export default function LogoutPage() {
  return (
    <>
      <header className="login-brand">
        <Wordmark />
      </header>
      <LogoutRunner />
    </>
  );
}
