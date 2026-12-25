"use client";

import { type ReactNode, useEffect, useId, useRef, useState } from "react";

import { Button, IconButton } from "./Button";

interface Props {
  open: boolean;
  title: string;
  onClose: () => void;
  children: ReactNode;
  /** The phone menu uses the same dialog, attached to the left edge. */
  variant?: "modal" | "drawer";
}

/**
 * The browser's own modal dialog: it keeps the focus inside, closes on Escape and gives the focus
 * back to the control that opened it.
 */
export function Dialog({ open, title, onClose, children, variant = "modal" }: Props) {
  const ref = useRef<HTMLDialogElement | null>(null);
  const titleId = useId();
  useEffect(() => {
    const dialog = ref.current;
    if (!dialog) return;
    if (open && !dialog.open) dialog.showModal();
    if (!open && dialog.open) dialog.close();
  }, [open]);
  return (
    <dialog ref={ref} className={`dialog dialog-${variant}`} aria-labelledby={titleId} onClose={onClose}>
      <header>
        <h2 id={titleId}>{title}</h2>
        <IconButton icon="close" label="Close" onClick={onClose} />
      </header>
      {open ? children : null}
    </dialog>
  );
}

/** A critical action needs its phrase typed exactly; nothing else enables the button. */
export function confirmReady(typed: string, phrase: string | null): boolean {
  return phrase === null || typed.trim() === phrase;
}

interface ConfirmProps {
  open: boolean;
  title: string;
  confirmLabel: string;
  /** For a critical action: the words the person has to type. */
  phrase?: string | null;
  onConfirm: () => void;
  onClose: () => void;
  children: ReactNode;
}

function ConfirmBody({ confirmLabel, phrase = null, onConfirm, onClose, children }: ConfirmProps) {
  const [typed, setTyped] = useState("");
  const inputId = useId();
  return (
    <>
      {children}
      {phrase === null ? null : (
        <p>
          <label htmlFor={inputId}>Type {phrase} to continue</label>
          <input id={inputId} value={typed} autoComplete="off" onChange={(e) => setTyped(e.currentTarget.value)} />
        </p>
      )}
      <div className="dialog-actions">
        <Button onClick={onClose}>Cancel</Button>
        <Button variant="destructive" disabled={!confirmReady(typed, phrase)} onClick={onConfirm}>
          {confirmLabel}
        </Button>
      </div>
    </>
  );
}

export function ConfirmDialog(props: ConfirmProps) {
  return (
    <Dialog open={props.open} title={props.title} onClose={props.onClose}>
      <ConfirmBody {...props} />
    </Dialog>
  );
}
