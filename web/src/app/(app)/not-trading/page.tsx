import { NotTradingClient } from "@/features/gate/NotTradingClient";

export default function NotTradingPage() {
  return (
    <div className="page">
      <h1>Not trading because</h1>
      <NotTradingClient />
    </div>
  );
}
