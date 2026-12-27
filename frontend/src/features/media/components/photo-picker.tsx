"use client";

import { Camera, Images, X } from "lucide-react";
import { useEffect, useRef, useState } from "react";

import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";

import { PHOTO_ACCEPT, preparePhoto } from "../photo";

const pickClass =
  "flex min-h-12 flex-1 cursor-pointer items-center justify-center gap-2 rounded-field border border-edge bg-surface px-4 text-sm font-medium text-ink hover:bg-plaster has-[:focus-visible]:outline has-[:focus-visible]:outline-2 has-[:focus-visible]:outline-offset-2 has-[:focus-visible]:outline-blueprint";

export interface PickedPhoto {
  blob: Blob;
  /** When it was taken, as far as the file knows. */
  takenAt: number;
}

/** Photos from a gallery in the order they were taken. */
export function inOrder(files: Iterable<File>): File[] {
  return [...files].sort(
    (a, b) =>
      a.lastModified - b.lastModified ||
      a.name.localeCompare(b.name, undefined, { numeric: true }),
  );
}

function Preview({ photo, alt }: { photo: Blob; alt: string }) {
  const ref = useRef<HTMLImageElement>(null);
  useEffect(() => {
    const url = URL.createObjectURL(photo);
    if (ref.current) ref.current.src = url;
    return () => URL.revokeObjectURL(url);
  }, [photo]);
  return (
    // eslint-disable-next-line @next/next/no-img-element -- local preview of a photo not uploaded yet
    <img
      ref={ref}
      alt={alt}
      className="h-28 w-28 rounded-field bg-plaster object-cover"
    />
  );
}

/**
 * Photos from the phone's own camera app or from its gallery. Using the camera
 * app needs no permission prompt and also works over plain http.
 */
export function PhotoPicker({
  photos,
  onChange,
}: {
  photos: PickedPhoto[];
  onChange: (photos: PickedPhoto[]) => void;
}) {
  const [problems, setProblems] = useState<string[]>([]);
  const [preparing, setPreparing] = useState(false);

  async function add(input: HTMLInputElement) {
    const files = inOrder(input.files ?? []);
    // Allows choosing the same file again after removing it.
    input.value = "";
    if (files.length === 0) return;
    setProblems([]);
    setPreparing(true);
    const added: PickedPhoto[] = [];
    const refused: string[] = [];
    for (const file of files) {
      try {
        added.push({
          blob: await preparePhoto(file),
          takenAt: file.lastModified || Date.now(),
        });
      } catch (error) {
        const reason = error instanceof Error ? error.message : "It cannot be used.";
        refused.push(files.length > 1 ? `${file.name}: ${reason}` : reason);
      }
    }
    setPreparing(false);
    setProblems(refused);
    if (added.length > 0) onChange([...photos, ...added]);
  }

  return (
    <div className="space-y-3">
      {photos.length > 0 ? (
        <ul aria-label="Photos to add" className="flex gap-3 overflow-x-auto pb-1">
          {photos.map((photo, index) => (
            <li key={index} className="relative shrink-0">
              <Preview photo={photo.blob} alt={`Photo ${index + 1}`} />
              <Button
                variant="secondary"
                iconOnly
                className="absolute right-0 top-0 rounded-full border-0"
                aria-label={`Remove photo ${index + 1}`}
                onClick={() => onChange(photos.filter((entry) => entry !== photo))}
              >
                <X aria-hidden="true" className="h-5 w-5" strokeWidth={1.75} />
              </Button>
            </li>
          ))}
        </ul>
      ) : null}
      <div className="flex gap-2">
        <label className={cn(pickClass, "hidden pointer-coarse:flex")}>
          <Camera aria-hidden="true" className="h-5 w-5" strokeWidth={1.75} />
          Take photo
          <input
            type="file"
            accept={PHOTO_ACCEPT}
            capture="environment"
            className="sr-only"
            onChange={(event) => void add(event.currentTarget)}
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
            onChange={(event) => void add(event.currentTarget)}
          />
        </label>
      </div>
      <p role="status" className={preparing ? "text-secondary text-slate" : "sr-only"}>
        {preparing ? "Preparing photos…" : ""}
      </p>
      {problems.length > 0 ? (
        <ul role="alert" className="space-y-1 text-secondary font-medium text-danger">
          {problems.map((problem) => (
            <li key={problem} className="break-words">
              {problem}
            </li>
          ))}
        </ul>
      ) : null}
    </div>
  );
}
