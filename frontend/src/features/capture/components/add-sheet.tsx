"use client";

import { usePathname, useRouter } from "next/navigation";

import { Sheet } from "@/components/ui/sheet";
import { useToast } from "@/components/ui/toast";

import type { AddStart } from "../add-context";
import { AddForm } from "./add-form";

/** The Add sheet, the same from every button in the app. */
export function AddSheet({
  projectId,
  start,
  onClose,
}: {
  projectId: string;
  /** Null while it is closed. */
  start: AddStart | null;
  onClose: () => void;
}) {
  const router = useRouter();
  const pathname = usePathname() ?? "";
  const { showToast } = useToast();
  return (
    <Sheet
      open={start !== null}
      onOpenChange={(open) => {
        if (!open) onClose();
      }}
      title={start?.photo ? "Choose a place" : "Add"}
    >
      {start ? (
        <AddForm
          projectId={projectId}
          start={start}
          onSaved={({ message, itemId, photosWaiting }) => {
            onClose();
            const photosPage = `/projects/${projectId}/files`;
            showToast(
              photosWaiting && !pathname.startsWith(photosPage)
                ? {
                    message,
                    actionLabel: "Show photos",
                    onAction: () => router.push(photosPage),
                  }
                : { message },
            );
            // During a visit or while placing photos the next one follows at once.
            if (start.visitId || start.photo || !itemId) return;
            const itemPage = `/projects/${projectId}/requirements/${itemId}`;
            if (!pathname.startsWith(itemPage)) router.push(itemPage);
          }}
        />
      ) : null}
    </Sheet>
  );
}
