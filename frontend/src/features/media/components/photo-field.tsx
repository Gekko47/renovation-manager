"use client";

import { Camera, ImagePlus, X } from "lucide-react";
import { useEffect, useRef, useState } from "react";

import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";

import { PHOTO_ACCEPT, preparePhoto } from "../photo";

const pickClass =
  "inline-flex min-h-11 cursor-pointer items-center gap-2 rounded-field border border-edge bg-surface px-4 text-sm font-medium text-ink hover:bg-plaster has-[:focus-visible]:outline has-[:focus-visible]:outline-2 has-[:focus-visible]:outline-offset-2 has-[:focus-visible]:outline-blueprint";

function Preview({ photo }: { photo: Blob }) {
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
      alt="Selected photo"
      className="h-40 w-full rounded-field bg-plaster object-contain"
    />
  );
}

/**
 * Photo from the phone's own camera app or from files. Using the camera app
 * needs no permission prompt and also works over plain http.
 */
export function PhotoField({
  value,
  onChange,
  shrink = true,
}: {
  value: Blob | null;
  onChange: (photo: Blob | null, fileName?: string) => void;
  /** Off for documents, where small print has to stay readable. */
  shrink?: boolean;
}) {
  const [error, setError] = useState<string | null>(null);
  const [preparing, setPreparing] = useState(false);

  async function pick(input: HTMLInputElement) {
    const file = input.files?.[0];
    // Allows choosing the same file again after removing it.
    input.value = "";
    if (!file) return;
    setError(null);
    setPreparing(true);
    try {
      onChange(shrink ? await preparePhoto(file) : file, file.name);
    } catch (err) {
      setError(err instanceof Error ? err.message : "This photo cannot be used.");
    } finally {
      setPreparing(false);
    }
  }

  return (
    <div className="space-y-2">
      {value ? <Preview photo={value} /> : null}
      <div className="flex flex-wrap gap-2">
        <label className={cn(pickClass, "hidden pointer-coarse:inline-flex")}>
          <Camera aria-hidden="true" className="h-5 w-5" strokeWidth={1.75} />
          {value ? "Take another" : "Take photo"}
          <input
            type="file"
            accept={PHOTO_ACCEPT}
            capture="environment"
            className="sr-only"
            onChange={(event) => void pick(event.currentTarget)}
          />
        </label>
        <label className={pickClass}>
          <ImagePlus aria-hidden="true" className="h-5 w-5" strokeWidth={1.75} />
          Choose photo
          <input
            type="file"
            accept={PHOTO_ACCEPT}
            className="sr-only"
            onChange={(event) => void pick(event.currentTarget)}
          />
        </label>
        {value ? (
          <Button variant="ghost" onClick={() => onChange(null)}>
            <X aria-hidden="true" className="h-5 w-5" strokeWidth={1.75} />
            Remove photo
          </Button>
        ) : null}
      </div>
      <p role="status" className={preparing ? "text-secondary text-slate" : "sr-only"}>
        {preparing ? "Preparing photo…" : ""}
      </p>
      {error ? (
        <p role="alert" className="text-secondary font-medium text-danger">
          {error}
        </p>
      ) : null}
    </div>
  );
}
