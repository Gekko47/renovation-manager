"use client";

import { useEffect, useId, useRef } from "react";

import { Button } from "@/components/ui/button";

interface ConfirmDialogProps {
  open: boolean;
  title: string;
  description: string;
  confirmLabel: string;
  cancelLabel?: string;
  onConfirm: () => void;
  onCancel: () => void;
  pending?: boolean;
  /** "primary" when confirming is not destructive, such as restoring. */
  tone?: "danger" | "primary";
}

/** Native <dialog> confirmation: keyboard operable, Esc cancels, focus trapped by the browser. */
export function ConfirmDialog({
  open,
  title,
  description,
  confirmLabel,
  cancelLabel = "Cancel",
  onConfirm,
  onCancel,
  pending = false,
  tone = "danger",
}: ConfirmDialogProps) {
  const ref = useRef<HTMLDialogElement>(null);
  // Per-instance IDs: several dialogs can be mounted on one page (e.g. members
  // page revoke-member + revoke-invitation), so hard-coded IDs would duplicate.
  // Strip React's ":" separators so IDs are plain CSS-selector-friendly tokens.
  const uid = useId().replace(/:/g, "");
  const titleId = `${uid}-confirm-dialog-title`;
  const descriptionId = `${uid}-confirm-dialog-description`;

  useEffect(() => {
    const dialog = ref.current;
    if (!dialog) return;
    if (open && !dialog.open) dialog.showModal();
    if (!open && dialog.open) dialog.close();
  }, [open]);

  return (
    <dialog
      ref={ref}
      aria-labelledby={titleId}
      aria-describedby={descriptionId}
      className="w-[calc(100%-2rem)] max-w-md rounded-card border border-line bg-surface p-5 text-ink shadow-sheet backdrop:bg-ink/40 m-auto"
      onCancel={(event) => {
        event.preventDefault();
        onCancel();
      }}
      onClose={() => {
        if (open) onCancel();
      }}
    >
      <h2 id={titleId} className="text-section-title font-[620]">
        {title}
      </h2>
      <p id={descriptionId} className="mt-2 text-body text-slate">
        {description}
      </p>
      <div className="mt-4 flex flex-wrap justify-end gap-2">
        <Button variant="secondary" onClick={onCancel} disabled={pending}>
          {cancelLabel}
        </Button>
        <Button
          variant={tone === "danger" ? "destructive" : "primary"}
          onClick={onConfirm}
          disabled={pending}
        >
          {pending ? "Working…" : confirmLabel}
        </Button>
      </div>
    </dialog>
  );
}
