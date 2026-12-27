"use client";

import { useRef, useState, type ReactNode } from "react";

import { ConfirmDialog } from "@/features/projects";

import { useCaptureQueue } from "../queue";

/**
 * Signing out removes what is still waiting on this device, so ask first.
 * `confirmSignOut` resolves to true once the device is clean.
 */
export function useSignOutGuard(): {
  confirmSignOut: () => Promise<boolean>;
  signOutDialog: ReactNode;
} {
  const { items, clear } = useCaptureQueue();
  const [open, setOpen] = useState(false);
  const answer = useRef<(confirmed: boolean) => void>(() => {});

  function finish(confirmed: boolean) {
    setOpen(false);
    answer.current(confirmed);
  }

  return {
    confirmSignOut: async () => {
      if (items.length > 0) {
        const confirmed = await new Promise<boolean>((resolve) => {
          answer.current = resolve;
          setOpen(true);
        });
        if (!confirmed) return false;
      }
      await clear().catch(() => {});
      return true;
    },
    signOutDialog: (
      <ConfirmDialog
        open={open}
        title="Sign out and lose unsent work?"
        description={
          items.length === 1
            ? "1 thing you added has not been uploaded yet. Signing out deletes it from this device."
            : `${items.length} things you added have not been uploaded yet. Signing out deletes them from this device.`
        }
        confirmLabel="Sign out"
        onCancel={() => finish(false)}
        onConfirm={() => finish(true)}
      />
    ),
  };
}
