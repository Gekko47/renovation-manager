"use client";

import { useQueryClient } from "@tanstack/react-query";
import { Camera, Images } from "lucide-react";
import { useRef, useState } from "react";

import { Combobox } from "@/components/ui/combobox";
import { useCaptureQueue } from "@/features/capture/queue";
import {
  isTemporary,
  newCaptureId,
  newProgress,
  sendCapture,
  type Capture,
} from "@/features/capture/send";
import { PHOTO_ACCEPT, preparePhoto } from "@/features/media/photo";
import { apiErrorMessage } from "@/features/projects/api";
import type { ComboboxOption } from "@/components/ui/combobox";
import { ApiError } from "@/lib/api/client";
import { cn } from "@/lib/utils";

const pickClass =
  "inline-flex min-h-11 cursor-pointer items-center gap-2 rounded-field border border-edge bg-surface px-4 text-sm font-medium text-ink hover:bg-plaster has-[:focus-visible]:outline has-[:focus-visible]:outline-2 has-[:focus-visible]:outline-offset-2 has-[:focus-visible]:outline-blueprint";

/** Photos taken on a trip, in the order they were taken. */
export function inOrder(files: Iterable<File>): File[] {
  return [...files].sort(
    (a, b) =>
      a.lastModified - b.lastModified ||
      a.name.localeCompare(b.name, undefined, { numeric: true }),
  );
}

export function PhotoAdder({
  projectId,
  stores,
  items,
  supplierId,
  onSupplierChange,
  requirementId,
  onRequirementChange,
}: {
  projectId: string;
  stores: ComboboxOption[];
  items: ComboboxOption[];
  supplierId: string;
  onSupplierChange: (id: string) => void;
  requirementId: string;
  onRequirementChange: (id: string) => void;
}) {
  const queue = useCaptureQueue();
  const queryClient = useQueryClient();
  const [counts, setCounts] = useState({ sent: 0, total: 0 });
  const [problems, setProblems] = useState<string[]>([]);
  // Another photo can be taken while the last one is still uploading.
  const line = useRef<Promise<void>>(Promise.resolve());

  async function send(file: File, chosen: { supplierId: string; requirementId: string }) {
    const takenAt = new Date(file.lastModified || Date.now());
    let capture: Capture | null = null;
    try {
      capture = {
        id: newCaptureId(),
        projectId,
        visitId: "",
        photo: await preparePhoto(file),
        progress: newProgress(),
        sort: { takenAt: takenAt.toISOString() },
        fields: {
          name: `Photo ${takenAt.toLocaleString([], { dateStyle: "short", timeStyle: "short" })}`,
          description: "",
          barcode: "",
          ...chosen,
          amount: "",
          currency: "",
          taxBasis: "inclusive",
          capturedOn: "",
        },
      };
      await sendCapture(capture, { onStep: (next) => void (capture = next) });
    } catch (error) {
      const signedOut = error instanceof ApiError && error.status === 401;
      if (capture && (isTemporary(error) || signedOut)) {
        // Keeps trying by itself, also after the app was closed.
        await queue.add(capture, signedOut ? "Sign in again to upload this." : null);
        return;
      }
      throw error;
    }
  }

  function add(input: HTMLInputElement) {
    const files = inOrder(input.files ?? []);
    input.value = "";
    if (files.length === 0) return;
    const chosen = { supplierId, requirementId };
    setCounts(({ sent, total }) =>
      sent === total
        ? { sent: 0, total: files.length }
        : { sent, total: total + files.length },
    );
    setProblems([]);
    for (const file of files) {
      line.current = line.current.then(async () => {
        try {
          await send(file, chosen);
        } catch (error) {
          const reason =
            error instanceof ApiError
              ? apiErrorMessage(error, "The server did not accept it.")
              : error instanceof Error
                ? error.message
                : "It cannot be used.";
          setProblems((all) => [...all, `${file.name}: ${reason}`]);
        }
        setCounts(({ sent, total }) => ({ sent: sent + 1, total }));
        void queryClient.invalidateQueries({
          queryKey: ["projects", projectId, "sort-photos"],
        });
      });
    }
  }

  const isBusy = counts.sent < counts.total;
  return (
    <div className="space-y-4">
      <p className="text-secondary text-slate">
        Photograph each product and its label. The app reads the labels, puts photos of
        the same product together and suggests where they belong.
      </p>
      {stores.length > 1 ? (
        <Combobox
          id="sort-store"
          label="Store (optional)"
          options={stores}
          value={supplierId}
          onValueChange={onSupplierChange}
          searchPlaceholder="Search stores"
          hint="Needed to save prices."
        />
      ) : null}
      {items.length > 1 ? (
        <Combobox
          id="sort-item"
          label="Looking for (optional)"
          options={items}
          value={requirementId}
          onValueChange={onRequirementChange}
          searchPlaceholder="Search items"
        />
      ) : null}
      <div className="flex flex-wrap gap-2">
        <label className={cn(pickClass, "hidden pointer-coarse:inline-flex")}>
          <Camera aria-hidden="true" className="h-5 w-5" strokeWidth={1.75} />
          Take photo
          <input
            type="file"
            accept={PHOTO_ACCEPT}
            capture="environment"
            className="sr-only"
            onChange={(event) => add(event.currentTarget)}
          />
        </label>
        <label className={pickClass}>
          <Images aria-hidden="true" className="h-5 w-5" strokeWidth={1.75} />
          Choose photos
          <input
            type="file"
            multiple
            accept={PHOTO_ACCEPT}
            className="sr-only"
            onChange={(event) => add(event.currentTarget)}
          />
        </label>
      </div>
      <p role="status" className="text-secondary text-slate">
        {isBusy
          ? `Uploading ${counts.sent + 1} of ${counts.total}. Keep this page open.`
          : counts.total > 0 && problems.length < counts.total
            ? "Photos added. You can leave this page and sort them later."
            : ""}
      </p>
      {problems.length > 0 ? (
        <div role="alert" className="text-secondary font-medium text-danger">
          <p>Not added:</p>
          <ul className="list-disc pl-5">
            {problems.map((problem, index) => (
              <li key={index} className="break-words">
                {problem}
              </li>
            ))}
          </ul>
        </div>
      ) : null}
    </div>
  );
}
