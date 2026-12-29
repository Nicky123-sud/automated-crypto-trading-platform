import { ForgotClient } from "@/features/forgot-password/ForgotClient";

export const metadata = { title: "Forgot password" };

export default function ForgotPage() {
  return (
    <main className="login">
      <h1>Forgot your password?</h1>
      <ForgotClient />
    </main>
  );
}
