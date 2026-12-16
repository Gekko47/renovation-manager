"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { useId, useState } from "react";
import { useForm } from "react-hook-form";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { ApiError } from "@/lib/api/client";
import { apiErrorMessage, ErrorState, LoadingState } from "@/features/projects";

import type { ImportJob } from "../api";
import { useCreateImportJob, useImportJob } from "../hooks";
import {
  buildImportSuggestions,
  importErrorMessage,
  importUrlSchema,
  parseImportResult,
  URL_IMPORT_DISABLED_MESSAGE,
  type ImportSuggestionField,
  type ImportUrlValues,
} from "../schemas";

/**
 * "Import from URL" panel for the option form (Phase 14; S26). It lives
 * outside the option's main <form> so it can own its own URL form and Enter
 * submission. Successful imports only render suggestions; calling
 * `onUseSuggestion` happens exclusively from a per-field "Use this" button and
 * never saves or overwrites saved data.
 */
export function ImportFromUrlPanel({
  projectId,
  onUseSuggestion,
}: {
  projectId: string;
  onUseSuggestion: (field: ImportSuggestionField, value: string) => void;
}) {
  const headingId = useId();
  const inputId = useId();
  const urlErrorId = useId();
  const [jobId, setJobId] = useState<string | null>(null);
  const [createdJob, setCreatedJob] = useState<ImportJob | null>(null);
  const [submitError, setSubmitError] = useState<string | null>(null);
  const [featureOff, setFeatureOff] = useState(false);
  const [appliedLabel, setAppliedLabel] = useState<string | null>(null);
  const createImport = useCreateImportJob(projectId);
  const { data: polledJob, error: pollError } = useImportJob(projectId, jobId);
  const {
    register,
    handleSubmit,
    formState: { errors },
  } = useForm<ImportUrlValues>({
    resolver: zodResolver(importUrlSchema),
    defaultValues: { url: "" },
  });

  async function onImport(values: ImportUrlValues) {
    setSubmitError(null);
    setFeatureOff(false);
    setCreatedJob(null);
    setJobId(null);
    setAppliedLabel(null);
    try {
      const job = await createImport.mutateAsync({ url: values.url.trim() });
      setCreatedJob(job);
      setJobId(job.id);
    } catch (err) {
      if (err instanceof ApiError) {
        if (err.status === 404) {
          setFeatureOff(true);
          return;
        }
        if (err.status === 403) {
          setSubmitError("You do not have permission to import from a URL.");
          return;
        }
      }
      setSubmitError(apiErrorMessage(err, "Could not start the URL import."));
    }
  }

  const job = pollError ? null : (polledJob ?? createdJob);
  const status = job?.status;
  const isPolling = status === "pending" || status === "running";
  const result = status === "succeeded" ? parseImportResult(job?.result) : null;
  const suggestions = result ? buildImportSuggestions(result) : null;
  const hasSuggestions = Boolean(
    suggestions && (suggestions.fields.length > 0 || suggestions.price !== null || suggestions.imageUrl),
  );

  return (
    <section aria-labelledby={headingId} className="rounded-md border border-neutral-200 p-3">
      <h4 id={headingId} className="font-medium">
        Import from URL
      </h4>
      <p className="mt-1 text-sm text-neutral-600">
        Importing only suggests values. &ldquo;Use this&rdquo; fills one field in this form and nothing is saved
        until you save the option.
      </p>
      <form className="mt-3 space-y-2" noValidate onSubmit={handleSubmit(onImport)}>
        <div className="space-y-1">
          <Label htmlFor={inputId}>Product page URL for import</Label>
          <Input
            id={inputId}
            type="url"
            inputMode="url"
            maxLength={2048}
            aria-invalid={errors.url ? true : undefined}
            aria-describedby={errors.url ? urlErrorId : undefined}
            {...register("url")}
          />
          {errors.url ? (
            <p id={urlErrorId} className="text-sm text-red-700">
              {errors.url.message}
            </p>
          ) : null}
        </div>
        <Button type="submit" disabled={createImport.isPending}>
          Import from URL
        </Button>
      </form>

      {featureOff ? (
        <p
          role="status"
          className="mt-3 rounded-md border border-amber-300 bg-amber-50 p-3 text-sm text-amber-900"
        >
          {URL_IMPORT_DISABLED_MESSAGE}
        </p>
      ) : null}
      {submitError ? (
        <p role="alert" className="mt-3 text-sm text-red-700">
          {submitError}
        </p>
      ) : null}
      {createImport.isPending ? <LoadingState label="Starting import…" /> : null}
      {isPolling ? (
        <LoadingState label={status === "pending" ? "Waiting to import…" : "Importing page…"} />
      ) : null}
      {pollError && !featureOff ? (
        pollError instanceof ApiError && pollError.status === 404 ? (
          <p
            role="status"
            className="mt-3 rounded-md border border-amber-300 bg-amber-50 p-3 text-sm text-amber-900"
          >
            {URL_IMPORT_DISABLED_MESSAGE}
          </p>
        ) : (
          <ErrorState message={apiErrorMessage(pollError, "Could not check the import status.")} />
        )
      ) : null}
      {job?.status === "failed" ? <ErrorState message={importErrorMessage(job.error_code)} /> : null}
      {job?.status === "succeeded" ? (
        hasSuggestions && suggestions ? (
          <div className="mt-3 space-y-3">
            {suggestions.fields.length > 0 ? (
              <ul className="space-y-2">
                {suggestions.fields.map((suggestion) => (
                  <li key={suggestion.field} className="rounded-md border border-neutral-200 p-3">
                    <div className="flex flex-col gap-2 sm:flex-row sm:items-start sm:justify-between">
                      <div className="min-w-0 space-y-1">
                        <p className="text-sm font-medium">{suggestion.label}</p>
                        <p className="break-words text-sm text-neutral-700">{suggestion.value}</p>
                      </div>
                      <Button
                        variant="outline"
                        className="shrink-0"
                        aria-label={`Use this for ${suggestion.label}`}
                        onClick={() => {
                          onUseSuggestion(suggestion.field, suggestion.value);
                          setAppliedLabel(suggestion.label);
                        }}
                      >
                        Use this
                      </Button>
                    </div>
                  </li>
                ))}
              </ul>
            ) : (
              <p className="text-sm text-neutral-600">No product fields were found on that page.</p>
            )}
            {suggestions.price ? (
              <p className="break-words text-sm text-neutral-700">
                Suggested price (not saved automatically):{" "}
                <span className="font-medium">
                  {suggestions.price.amount}
                  {suggestions.price.currency ? ` ${suggestions.price.currency}` : ""}
                </span>
              </p>
            ) : null}
            {suggestions.imageUrl ? (
              <p className="break-all text-sm text-neutral-700">Image URL (not downloaded): {suggestions.imageUrl}</p>
            ) : null}
            {appliedLabel ? (
              <p role="status" className="text-sm text-neutral-700">
                Filled {appliedLabel} in this form. Save the option to keep it.
              </p>
            ) : null}
          </div>
        ) : (
          <p role="status" className="mt-3 text-sm text-neutral-700">
            No suggestions were found on that page.
          </p>
        )
      ) : null}
    </section>
  );
}
