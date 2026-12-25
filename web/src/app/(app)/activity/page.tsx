import { ActivityClient } from "@/features/activity/ActivityClient";
import { filterOf } from "@/features/activity/view";

export default async function ActivityPage({
  searchParams,
}: {
  searchParams: Promise<Record<string, string | string[] | undefined>>;
}) {
  return <ActivityClient filter={filterOf(await searchParams)} />;
}
