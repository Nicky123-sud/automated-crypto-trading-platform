"use client";

import { type FormEvent, useMemo, useState } from "react";

import { createClient } from "@/api/client";

import { forgotMessage, ForgotView } from "./Forgot";

export function ForgotClient() {
  const client = useMemo(() => createClient(), []);
  const [step, setStep] = useState<"form" | "busy" | "asked">("form");
  const [error, setError] = useState<string | null>(null);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const email = String(new FormData(event.currentTarget).get("email") ?? "").trim();
    setError(null);
    setStep("busy");
    const result = await client.forgotPassword({ email });
    if (!result.ok) setError(forgotMessage(result));
    setStep(result.ok ? "asked" : "form");
  }

  return <ForgotView step={step} error={error} onSubmit={(event) => void submit(event)} />;
}
