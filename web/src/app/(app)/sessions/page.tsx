import { SessionsClient } from "@/features/sessions/SessionsClient";

export const metadata = { title: "Your sessions" };

export default function SessionsPage() {
  return <SessionsClient />;
}
