"use client";

import { useState } from "react";
import { flushSync } from "react-dom";

import { Button } from "@/components/ui/button";
import { apiErrorMessage } from "@/features/projects/api";
import { ApiError } from "@/lib/api/client";

/** Offered when someone else saved the same record first (ADR 0067). */
export interface EditConflict {
  busy: boolean;
  keepMine: (form: HTMLFormElement | null) => void;
  showLatest: () => void;
}

/**
 * One submit/error path for every quick-add and edit form. A failed save keeps
 * the entered values and shows the server's message next to the save button.
 *
 * A form that edits a shared record also passes `loadLatest`, which puts the
 * newest version in the form. `save` then gets `overwrite: true` when the person
 * chose to keep their own version after a conflict.
 */
export function useSubmit(fallbackMessage: string, loadLatest?: () => Promise<void>) {
  const [error, setError] = useState<string | null>(null);
  const [conflicted, setConflicted] = useState(false);
  const [overwrite, setOverwrite] = useState(false);
  const [busy, setBusy] = useState(false);

  async function submit(save: (overwrite: boolean) => Promise<void>): Promise<void> {
    setError(null);
    setConflicted(false);
    setOverwrite(false);
    try {
      await save(overwrite);
    } catch (err) {
      setError(apiErrorMessage(err, fallbackMessage));
      setConflicted(
        Boolean(loadLatest) && err instanceof ApiError && err.code === "edit_conflict",
      );
    }
  }

  const conflict: EditConflict | null =
    conflicted && loadLatest
      ? {
          busy,
          keepMine: (form) => {
            // The form is submitted as it is now, including later changes.
            flushSync(() => setOverwrite(true));
            form?.requestSubmit();
          },
          showLatest: () => {
            setBusy(true);
            void submit(loadLatest).finally(() => setBusy(false));
          },
        }
      : null;
  return { error, submit, conflict };
}

export function FormFooter({
  error,
  label,
  pending,
  wide = false,
  conflict = null,
}: {
  error: string | null;
  label: string;
  pending: boolean;
  /** Full width on every screen, for single-card pages. */
  wide?: boolean;
  conflict?: EditConflict | null;
}) {
  if (conflict) {
    return (
      <div
        role="alert"
        className="space-y-3 rounded-card border border-rust bg-rust-tint p-4"
      >
        <p className="font-semibold text-ink">{error}</p>
        <p className="text-secondary text-ink">
          Nothing was saved yet. Your version replaces everything on this form; their
          version discards what you typed.
        </p>
        <div className="flex flex-wrap gap-2">
          <Button disabled={conflict.busy} onClick={conflict.showLatest}>
            Show their version
          </Button>
          <Button
            variant="secondary"
            disabled={conflict.busy}
            onClick={(event) => conflict.keepMine(event.currentTarget.form)}
          >
            Save mine anyway
          </Button>
        </div>
      </div>
    );
  }
  return (
    <div className="space-y-3 pt-1">
      {error ? (
        <p role="alert" className="text-secondary font-medium text-danger">
          {error}
        </p>
      ) : null}
      <Button
        type="submit"
        disabled={pending}
        className={wide ? "w-full" : "w-full sm:w-auto"}
      >
        {label}
      </Button>
    </div>
  );
}
