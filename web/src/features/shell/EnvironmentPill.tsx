"use client";

import { type EnvironmentAnswer, readEnvironment } from "@/api/reads";
import { StatusBadge } from "@/components/StatusBadge";
import { usePolled } from "@/lib/usePolled";

import { environmentStatus } from "./environment";

export const ENVIRONMENT_REFRESH_MS = 60_000;
const read = () => readEnvironment();

/** Which trading environment this is, from `GET /api/v1/environment` only (S2-15d). */
export function EnvironmentPill() {
  const status = environmentStatus(usePolled<EnvironmentAnswer>(read, ENVIRONMENT_REFRESH_MS));
  return <StatusBadge status={status} about="Environment" />;
}
