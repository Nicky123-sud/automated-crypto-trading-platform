"use client";

import { type FormEvent, useMemo, useRef, useState } from "react";

import type { ApiFailure, ApiResult } from "@/api/client";
import { readRisk, type RiskAnswer } from "@/api/reads";
import { createSecurityClient, type LimitsChanged, type StepUpProof } from "@/api/security";
import type { Outcome } from "@/features/emergency-stop/view";
import type { StepUpRequest } from "@/features/security-keys/stepup";
import { StepUpDialog } from "@/features/security-keys/StepUpDialog";

import { cancelText, changedText, changeFailure, type Choice, choices, limitsRequest, readable } from "./limits";
import { LimitsForm } from "./LimitsForm";

interface Props {
  accountId: string;
  owner: boolean;
  limits: RiskAnswer["limits"];
  /** Reads the page's figures again. */
  onChanged: () => void;
}

/** Change or cancel the active account's own limits. Only the API's answer is ever called done. */
export function LimitsClient({ accountId, owner, limits, onChanged }: Props) {
  const security = useMemo(() => createSecurityClient(), []);
  const [request, setRequest] = useState<StepUpRequest | null>(null);
  const answer = useRef<LimitsChanged | null>(null);
  const [outcome, setOutcome] = useState<Outcome | null>(null);
  const [busy, setBusy] = useState(false);

  /** Every ending reads the limits again: a request without an answer may have changed them. */
  function finish(said: Outcome) {
    setRequest(null);
    setOutcome(said);
    onChanged();
  }

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    setOutcome(null);
    setBusy(true);
    const now = await readRisk(accountId); // the warning speaks of the loss as it is now
    setBusy(false);
    if (!now.ok || !readable(now.data.limits)) {
      setOutcome({ tone: "failed", text: "Nothing was changed. The present limits could not be read. Try again." });
      return;
    }
    const next = limitsRequest(accountId, now.data, (field: Choice["field"]) => String(form.get(field) ?? ""));
    if ("problem" in next) {
      setOutcome({ tone: "failed", text: `Nothing was changed. ${next.problem}` });
      return;
    }
    answer.current = null;
    setRequest(next);
  }

  async function perform(proof: StepUpProof): Promise<ApiResult<LimitsChanged>> {
    if (request === null) throw new Error("nothing to confirm");
    const result = await security.changeLimits(accountId, request.payload, proof);
    if (result.ok) answer.current = result.data;
    return result;
  }

  function refused(failure: ApiFailure): boolean {
    const failed = changeFailure(failure);
    if (failed === null) return false;
    finish(failed);
    return true;
  }

  async function cancelWaiting() {
    if (!limits.waiting) return;
    setBusy(true);
    const result = await security.cancelLimits(accountId, limits.waiting.id);
    setBusy(false);
    finish(cancelText(result.ok ? null : result));
  }

  return (
    <>
      <LimitsForm
        owner={owner}
        choices={readable(limits) ? choices(limits) : null}
        waiting={Boolean(limits.waiting)}
        busy={busy}
        outcome={outcome}
        onSubmit={(event) => void submit(event)}
        onCancelWaiting={() => void cancelWaiting()}
      />
      {request ? (
        <StepUpDialog
          request={request}
          perform={perform}
          onDone={() => finish(changedText(answer.current))}
          onRefused={refused}
          onCancel={() => finish({ tone: "failed", text: "Nothing was changed. You closed the confirmation." })}
        />
      ) : null}
    </>
  );
}
