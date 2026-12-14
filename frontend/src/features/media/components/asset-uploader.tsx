"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { useState } from "react";
import { useForm } from "react-hook-form";

import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";

import { apiErrorMessage } from "../api";
import { useUploadAsset } from "../hooks";
import { assetKinds, uploadSchema, type UploadValues } from "../schemas";

const selectClass =
  "flex h-11 w-full rounded-md border border-neutral-300 bg-white px-3 py-2 text-sm focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-neutral-900";

export function AssetUploader({
  projectId,
  linkType,
  linkId,
  onUploaded,
}: {
  projectId: string;
  linkType?: string;
  linkId?: string;
  onUploaded?: () => void;
}) {
  const upload = useUploadAsset(projectId);
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [progress, setProgress] = useState<number | null>(null);
  const [formError, setFormError] = useState<string | null>(null);
  const {
    register,
    handleSubmit,
    reset,
    formState: { errors },
  } = useForm<UploadValues>({
    resolver: zodResolver(uploadSchema),
    defaultValues: { label: "", caption: "", kind: "photo", visibility: "internal" },
  });

  async function onSubmit(values: UploadValues) {
    setFormError(null);
    const file = selectedFile;
    if (!file) {
      setFormError("Choose a file to upload.");
      return;
    }
    setProgress(0);
    try {
      await upload.mutateAsync({
        file,
        fields: {
          kind: values.kind,
          label: values.label,
          caption: values.caption ?? "",
          visibility: values.visibility ?? "internal",
          link_type: linkType,
          link_id: linkId,
        },
        onProgress: setProgress,
      });
      reset();
      setSelectedFile(null);
      onUploaded?.();
    } catch (err) {
      setFormError(apiErrorMessage(err, "Upload failed."));
    } finally {
      setProgress(null);
    }
  }

  return (
    <Card>
      <h3 className="font-semibold">Upload a file</h3>
      <p className="mt-1 text-sm text-neutral-600">
        JPEG, PNG, WebP or PDF up to 25 MB. Files are scanned and processed before they can be viewed.
      </p>
      <form className="mt-3 space-y-3" noValidate onSubmit={handleSubmit(onSubmit)}>
        <div className="space-y-1">
          <Label htmlFor="upload-file">File</Label>
          <input
            id="upload-file"
            type="file"
            accept=".jpg,.jpeg,.png,.webp,.pdf,image/jpeg,image/png,image/webp,application/pdf"
            onChange={(e) => setSelectedFile(e.target.files?.[0] ?? null)}
            className="flex h-11 w-full rounded-md border border-neutral-300 bg-white px-3 py-2 text-sm focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-neutral-900"
          />
        </div>
        <div className="space-y-1">
          <Label htmlFor="upload-label">Label</Label>
          <Input id="upload-label" maxLength={200} {...register("label")} />
          {errors.label ? <p className="text-sm text-red-700">{errors.label.message}</p> : null}
        </div>
        <div className="space-y-1">
          <Label htmlFor="upload-caption">Caption (optional)</Label>
          <Input id="upload-caption" {...register("caption")} />
        </div>
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
          <div className="space-y-1">
            <Label htmlFor="upload-kind">Kind</Label>
            <select id="upload-kind" className={selectClass} {...register("kind")}>
              {assetKinds.map((k) => (
                <option key={k} value={k}>
                  {k.replaceAll("_", " ")}
                </option>
              ))}
            </select>
          </div>
          <div className="space-y-1">
            <Label htmlFor="upload-visibility">Visibility</Label>
            <select id="upload-visibility" className={selectClass} {...register("visibility")}>
              <option value="internal">Internal only</option>
              <option value="shared">Shared with external members</option>
            </select>
          </div>
        </div>
        {progress !== null ? (
          <div>
            <div
              role="progressbar"
              aria-valuenow={progress}
              aria-valuemin={0}
              aria-valuemax={100}
              aria-label="Upload progress"
              className="h-2 w-full rounded bg-neutral-200"
            >
              <div className="h-2 rounded bg-neutral-900" style={{ width: `${progress}%` }} />
            </div>
            <p className="mt-1 text-sm text-neutral-600">Uploading… {progress}%</p>
          </div>
        ) : null}
        {formError ? (
          <p role="alert" className="text-sm text-red-700">
            {formError}
          </p>
        ) : null}
        <Button type="submit" disabled={upload.isPending}>
          {upload.isPending ? "Uploading…" : "Upload"}
        </Button>
      </form>
    </Card>
  );
}
