"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { ImagePlus } from "lucide-react";
import { useState } from "react";
import { useForm } from "react-hook-form";

import { FormFooter, useSubmit } from "@/components/form-submit";
import { Button } from "@/components/ui/button";
import { Field } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { Select } from "@/components/ui/select";
import { Sheet } from "@/components/ui/sheet";

import { useUploadAsset } from "../hooks";
import { assetKindLabel } from "../labels";
import { assetKinds, uploadSchema, type UploadValues } from "../schemas";
import { PhotoField } from "./photo-field";

interface UploadTarget {
  projectId: string;
  /** What it belongs to. */
  linkType?: string;
  linkId?: string;
  /** Quotes, receipts and other papers instead of photos. */
  papers?: boolean;
}

function UploadForm({
  projectId,
  linkType,
  linkId,
  papers = false,
  onDone,
}: UploadTarget & { onDone: () => void }) {
  const upload = useUploadAsset(projectId);
  const [file, setFile] = useState<File | null>(null);
  const [missing, setMissing] = useState(false);
  const [percent, setPercent] = useState<number | null>(null);
  const { error, submit } = useSubmit(
    "The photo could not be uploaded. Check your connection and try again.",
  );
  const {
    register,
    handleSubmit,
    getValues,
    setValue,
    formState: { errors, isSubmitting },
  } = useForm<UploadValues>({
    resolver: zodResolver(uploadSchema),
    defaultValues: {
      label: "",
      caption: "",
      kind: papers ? "quotation" : "photo",
      visibility: "internal",
    },
  });

  const save = (values: UploadValues) => {
    if (!file) {
      setMissing(true);
      return;
    }
    return submit(async () => {
      setPercent(0);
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
          onProgress: setPercent,
        });
        onDone();
      } finally {
        setPercent(null);
      }
    });
  };

  return (
    <form className="space-y-4" noValidate onSubmit={handleSubmit(save)}>
      <PhotoField
        value={file}
        shrink={false}
        onChange={(photo, name) => {
          setFile(
            photo ? new File([photo], name ?? "photo", { type: photo.type }) : null,
          );
          setMissing(false);
          // A file name is a start; the user can type something better.
          if (photo && name && !getValues("label")) {
            setValue("label", name.replace(/\.[^.]+$/, "").slice(0, 200));
          }
        }}
      />
      <Field id="upload-label" label="Name" error={errors.label?.message}>
        <Input maxLength={200} {...register("label")} />
      </Field>
      <details open={papers || undefined}>
        <summary className="inline-flex min-h-11 cursor-pointer items-center text-secondary font-medium text-blueprint">
          Kind of file, sharing and caption
        </summary>
        <div className="space-y-4 pt-2">
          <Field id="upload-kind" label="Kind of file">
            <Select {...register("kind")}>
              {assetKinds
                .filter((kind) => !papers || kind !== "photo")
                .map((kind) => (
                  <option key={kind} value={kind}>
                    {assetKindLabel(kind)}
                  </option>
                ))}
            </Select>
          </Field>
          <Field id="upload-visibility" label="Who can see it">
            <Select {...register("visibility")}>
              <option value="internal">Only the household and editors</option>
              <option value="shared">Also builders and viewers</option>
            </Select>
          </Field>
          <Field id="upload-caption" label="Caption (optional)">
            <Input {...register("caption")} />
          </Field>
        </div>
      </details>
      <p
        role="status"
        className={percent === null ? "sr-only" : "text-secondary text-slate"}
      >
        {percent === null ? "" : `Uploading: ${percent}%`}
      </p>
      <FormFooter
        error={
          missing ? (papers ? "Choose a file first." : "Choose a photo first.") : error
        }
        label={isSubmitting ? "Uploading…" : "Upload"}
        pending={isSubmitting}
      />
      <p className="text-caption text-slate">
        JPEG, PNG or WebP, up to 25 MB. Location data is removed.
      </p>
    </form>
  );
}

/** "Add photo" button that opens the upload form. */
export function AssetUploader(target: UploadTarget) {
  const label = target.papers ? "Add file" : "Add photo";
  const [open, setOpen] = useState(false);
  return (
    <>
      <Button variant="secondary" onClick={() => setOpen(true)}>
        <ImagePlus aria-hidden="true" className="h-5 w-5" strokeWidth={1.75} />
        {label}
      </Button>
      <Sheet open={open} onOpenChange={setOpen} title={label}>
        <UploadForm {...target} onDone={() => setOpen(false)} />
      </Sheet>
    </>
  );
}
