"use client";

import { useState } from "react";

import { Button } from "@/components/ui/button";
import { apiErrorMessage } from "@/features/projects/api";

/**
 * One submit/error path for every quick-add and edit form. A failed save keeps
 * the entered values and shows the server's message next to the save button.
 */
export function useSubmit(fallbackMessage: string) {
  const [error, setError] = useState<string | null>(null);
  async function submit(save: () => Promise<void>): Promise<void> {
    setError(null);
    try {
      await save();
    } catch (err) {
      setError(apiErrorMessage(err, fallbackMessage));
    }
  }
  return { error, submit };
}

export function FormFooter({
  error,
  label,
  pending,
  wide = false,
}: {
  error: string | null;
  label: string;
  pending: boolean;
  /** Full width on every screen, for single-card pages. */
  wide?: boolean;
}) {
  return (
    <div className="space-y-3 pt-1">
      {error ? (
        <p role="alert" className="text-secondary font-medium text-danger">
          {error}
        </p>
      ) : null}
      <Button type="submit" disabled={pending} className={wide ? "w-full" : "w-full sm:w-auto"}>
        {label}
      </Button>
    </div>
  );
}
