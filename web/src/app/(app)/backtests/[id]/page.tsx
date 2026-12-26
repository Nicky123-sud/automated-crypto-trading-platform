import { BacktestDetailClient } from "@/features/backtests/BacktestsClient";

export const metadata = { title: "Backtest run" };

export default async function BacktestRunPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  return <BacktestDetailClient runId={id} />;
}
