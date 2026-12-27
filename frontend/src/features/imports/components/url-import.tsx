"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { useId, useState } from "react";
import { useForm } from "react-hook-form";

import { Button } from "@/components/ui/button";
import { Field } from "@/components/ui/field";
import { FormDetails } from "@/components/ui/form-details";
import { Input } from "@/components/ui/input";
import { ListRow, RowGroup } from "@/components/ui/list-row";
import { ErrorState, LoadingState } from "@/components/ui/states";
import { ApiError } from "@/lib/api/client";
import { apiErrorMessage } from "@/features/projects";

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
 * Suggests values for the alternative form from a product page (S26). It lives
 * outside the form it fills, so it can have its own submit. Values are only
 * filled in by a "Use this" button, one field at a time, and never saved here.
 */
export function ImportFromUrlPanel({
  projectId,
  onUseSuggestion,
}: {
  projectId: string;
  onUseSuggestion: (field: ImportSuggestionField, value: string) => void;
}) {
  const inputId = useId();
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

  const switchedOff =
    featureOff || (pollError instanceof ApiError && pollError.status === 404);

  return (
    <FormDetails summary="Fill in from a web page">
      <form className="space-y-4" noValidate onSubmit={handleSubmit(onImport)}>
        <Field
          id={inputId}
          label="Address of the product page"
          hint="This only suggests values. Nothing is saved until you save the product."
          error={errors.url?.message}
        >
          <Input type="url" inputMode="url" maxLength={2048} {...register("url")} />
        </Field>
        <Button type="submit" variant="secondary" disabled={createImport.isPending}>
          Get suggestions
        </Button>
      </form>

      {switchedOff ? (
        <p role="status" className="text-secondary text-rust">
          {URL_IMPORT_DISABLED_MESSAGE}
        </p>
      ) : null}
      {submitError ? (
        <p role="alert" className="text-secondary font-medium text-danger">
          {submitError}
        </p>
      ) : null}
      {createImport.isPending || isPolling ? (
        <LoadingState label="Reading the page…" rows={1} />
      ) : null}
      {pollError && !switchedOff ? (
        <ErrorState message={apiErrorMessage(pollError, "Could not check the import.")} />
      ) : null}
      {job?.status === "failed" ? <ErrorState message={importErrorMessage(job.error_code)} /> : null}
      {job?.status === "succeeded" && !hasSuggestions ? (
        <p role="status" className="text-secondary text-slate">
          No product details were found on that page.
        </p>
      ) : null}
      {suggestions && hasSuggestions ? (
        <div className="space-y-3">
          {suggestions.fields.length > 0 ? (
            <RowGroup>
              {suggestions.fields.map((suggestion) => (
                <ListRow
                  key={suggestion.field}
                  title={suggestion.label}
                  subtitle={<span className="break-words">{suggestion.value}</span>}
                  trailing={
                    <Button
                      variant="secondary"
                      aria-label={`Use this for ${suggestion.label}`}
                      onClick={() => {
                        onUseSuggestion(suggestion.field, suggestion.value);
                        setAppliedLabel(suggestion.label);
                      }}
                    >
                      Use this
                    </Button>
                  }
                />
              ))}
            </RowGroup>
          ) : null}
          {suggestions.price ? (
            <p className="break-words text-secondary text-slate">
              Price on the page: {suggestions.price.amount}
              {suggestions.price.currency ? ` ${suggestions.price.currency}` : ""}. Add it with
              the store after saving.
            </p>
          ) : null}
          {suggestions.imageUrl ? (
            <p className="break-all text-secondary text-slate">
              Photo on the page (not downloaded): {suggestions.imageUrl}
            </p>
          ) : null}
          {appliedLabel ? (
            <p role="status" className="text-secondary text-ink">
              {appliedLabel} is filled in below. Save the product to keep it.
            </p>
          ) : null}
        </div>
      ) : null}
    </FormDetails>
  );
}
