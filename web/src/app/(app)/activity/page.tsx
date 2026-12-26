import { ActivityClient } from "@/features/activity/ActivityClient";
import { filterOf } from "@/features/activity/view";

export const metadata = { title: "Activity log" };

export default async function ActivityPage({
  searchParams,
}: {
  searchParams: Promise<Record<string, string | string[] | undefined>>;
}) {
  return <ActivityClient filter={filterOf(await searchParams)} />;
}
