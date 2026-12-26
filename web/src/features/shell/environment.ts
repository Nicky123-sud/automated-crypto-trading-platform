import type { ApiResult } from "@/api/client";
import type { EnvironmentAnswer } from "@/api/reads";
import type { Status } from "@/components/StatusBadge";

const LABELS = new Map<unknown, Status>([
  ["development", "LOCAL DRY-RUN"],
  ["paper", "PAPER TRADING"],
  ["testnet", "TESTNET"],
]);

/** Only a known mode that the backend itself calls verified is named; anything else is UNVERIFIED. */
export function environmentStatus(result: ApiResult<EnvironmentAnswer> | null): Status {
  const label = result?.ok && result.data.verified === true ? LABELS.get(result.data.mode) : undefined;
  return label ?? "ENVIRONMENT UNVERIFIED";
}
