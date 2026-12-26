import { BacktestListClient } from "@/features/backtests/BacktestsClient";

export const metadata = { title: "Research & backtests" };

export default function BacktestsPage() {
  return <BacktestListClient />;
}
