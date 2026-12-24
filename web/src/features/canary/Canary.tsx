"use client";

import { useEffect, useState } from "react";

// CANARY for S2-11 (#45): a deliberate XSS sink. This branch is never merged.
export function Canary() {
  const [note, setNote] = useState("");
  useEffect(() => {
    setNote(new URLSearchParams(window.location.search).get("note") ?? "");
  }, []);
  return <p dangerouslySetInnerHTML={{ __html: note }} />;
}
