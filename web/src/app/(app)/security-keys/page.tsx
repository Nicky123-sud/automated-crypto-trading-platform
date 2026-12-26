import { SecurityKeysClient } from "@/features/security-keys/SecurityKeysClient";

export const metadata = { title: "Security keys" };

export default function SecurityKeysPage() {
  return <SecurityKeysClient />;
}
