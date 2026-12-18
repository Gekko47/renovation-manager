"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import { useForm, useWatch } from "react-hook-form";

import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { uploadAssetXhr } from "@/features/media";
import {
  ForbiddenState,
  LoadingState,
  ErrorState,
  NotFoundState,
  getMyMembership,
  hasCapability,
  useProject,
  type ProjectDetail,
} from "@/features/projects";
import { useRequirements, useRooms } from "@/features/requirements";
import { useSuppliers } from "@/features/suppliers";
import { ApiError } from "@/lib/api/client";

import { apiErrorMessage, type ProductOption } from "../api";
import {
  useCompleteOption,
  useCreateOffer,
  useCreateOfferPrice,
  useCreateOption,
  useOptions,
  useUpdateOption,
} from "../hooks";
import { captureSchema, type CaptureValues } from "../schemas";
import { BarcodeField } from "./barcode-scanner";

const selectClass =
  "flex h-11 w-full rounded-md border border-neutral-300 bg-white px-3 py-2 text-sm focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-neutral-900";

const textareaClass =
  "flex w-full rounded-md border border-neutral-300 bg-white px-3 py-2 text-sm focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-neutral-900";

const FIELD_ALIASES: Record<string, string> = {
  requirement: "requirement_id",
  supplier: "supplier_id",
  amount: "price_amount",
  currency: "price_currency",
};

interface CaptureCheckpoint {
  draftId: string | null;
  resumed: boolean;
  patched: boolean;
  uploaded: boolean;
  offerId: string | null;
  priceAdded: boolean;
}

function emptyCheckpoint(): CaptureCheckpoint {
  return {
    draftId: null,
    resumed: false,
    patched: false,
    uploaded: false,
    offerId: null,
    priceAdded: false,
  };
}

function defaultValues(
  project: ProjectDetail,
  initialRequirementId = "",
  initialSupplierId = "",
): CaptureValues {
  return {
    name: "",
    description: "",
    barcode: "",
    requirement_id: initialRequirementId,
    room_id: "",
    supplier_id: initialSupplierId,
    price_amount: "",
    price_currency: project.currency ?? "",
  };
}

function fieldErrorsFrom(err: unknown): Record<string, string> {
  if (!(err instanceof ApiError)) return {};
  const out: Record<string, string> = {};
  for (const [key, messages] of Object.entries(err.details ?? {})) {
    const target = FIELD_ALIASES[key] ?? key;
    if (Array.isArray(messages) && messages.length > 0) {
      out[target] = messages.join(" ");
    }
  }
  return out;
}

function FieldError({ message }: { message?: string }) {
  return message ? <p className="text-sm text-red-700">{message}</p> : null;
}

export function CaptureFlow({
  projectId,
  initialRequirementId,
  initialSupplierId,
}: {
  projectId: string;
  initialRequirementId?: string;
  initialSupplierId?: string;
}) {
  const { data: project, isLoading, error } = useProject(projectId);
  if (isLoading) return <LoadingState label="Loading capture…" />;
  if (error) {
    if (
      error instanceof ApiError &&
      (error.status === 404 || error.status === 403)
    ) {
      return <NotFoundState />;
    }
    return (
      <ErrorState
        message={apiErrorMessage(error, "Could not load this project.")}
      />
    );
  }
  if (!project) return <NotFoundState />;
  const membership = getMyMembership(project);
  if (!hasCapability(membership, "catalog.write")) {
    return (
      <ForbiddenState message="Capturing products requires catalog write access." />
    );
  }
  return (
    <CaptureWorkspace
      projectId={projectId}
      project={project}
      canUpload={hasCapability(membership, "media.upload")}
      canViewSuppliers={hasCapability(membership, "internal.view")}
      initialRequirementId={initialRequirementId}
      initialSupplierId={initialSupplierId}
    />
  );
}

function CaptureWorkspace({
  projectId,
  project,
  canUpload,
  canViewSuppliers,
  initialRequirementId,
  initialSupplierId,
}: {
  projectId: string;
  project: ProjectDetail;
  canUpload: boolean;
  canViewSuppliers: boolean;
  initialRequirementId?: string;
  initialSupplierId?: string;
}) {
  const queryClient = useQueryClient();
  const createOption = useCreateOption(projectId);
  const updateOption = useUpdateOption(projectId);
  const completeOption = useCompleteOption(projectId);
  const createOffer = useCreateOffer(projectId);
  const createOfferPrice = useCreateOfferPrice(projectId);

  const {
    data: draftsData,
    isLoading: draftsLoading,
    error: draftsError,
  } = useOptions(projectId, { is_draft: true, limit: 200 });
  const { data: roomsData } = useRooms(projectId);
  const { data: requirementsData } = useRequirements(projectId, { limit: 200 });
  const { data: suppliersData } = useSuppliers(
    projectId,
    { limit: 200 },
    canViewSuppliers,
  );

  const {
    register,
    handleSubmit,
    reset,
    setValue,
    getValues,
    control,
    formState: { errors, dirtyFields },
  } = useForm<CaptureValues>({
    resolver: zodResolver(captureSchema),
    defaultValues: defaultValues(
      project,
      initialRequirementId,
      initialSupplierId,
    ),
  });
  const roomId = useWatch({ control, name: "room_id" });
  const barcodeValue = useWatch({ control, name: "barcode" }) ?? "";

  const checkpointRef = useRef<CaptureCheckpoint>(emptyCheckpoint());
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [draftId, setDraftId] = useState<string | null>(null);
  const [pendingIntent, setPendingIntent] = useState<
    "draft" | "complete" | null
  >(null);
  const [pending, setPending] = useState(false);
  const [formError, setFormError] = useState<string | null>(null);
  const [fieldErrors, setFieldErrors] = useState<Record<string, string>>({});
  const [statusMessage, setStatusMessage] = useState<string | null>(null);
  const [ambiguous, setAmbiguous] = useState(false);
  const [uploadProgress, setUploadProgress] = useState<number | null>(null);

  const requirements = requirementsData?.results ?? [];
  const filteredRequirements = roomId
    ? requirements.filter((requirement) => requirement.room === roomId)
    : requirements;
  const drafts = draftsData?.results ?? [];

  // Query-param prefill can mount before the async option lists load. RHF
  // applies default values to selects only when the matching <option> exists,
  // so re-apply each initial value once its list arrives (unless the user
  // already chose something).
  const requirementPrefillApplied = useRef(false);
  useEffect(() => {
    if (requirementPrefillApplied.current) return;
    if (!initialRequirementId) {
      requirementPrefillApplied.current = true;
      return;
    }
    const options = requirementsData?.results ?? [];
    if (options.length === 0) return;
    requirementPrefillApplied.current = true;
    if (!dirtyFields.requirement_id) {
      setValue("requirement_id", initialRequirementId, { shouldDirty: false });
    }
  }, [
    dirtyFields.requirement_id,
    initialRequirementId,
    requirementsData,
    setValue,
  ]);

  const supplierPrefillApplied = useRef(false);
  useEffect(() => {
    if (supplierPrefillApplied.current) return;
    if (!initialSupplierId || !canViewSuppliers) {
      supplierPrefillApplied.current = true;
      return;
    }
    const suppliers = suppliersData?.results ?? [];
    if (suppliers.length === 0) return;
    supplierPrefillApplied.current = true;
    if (!dirtyFields.supplier_id) {
      setValue("supplier_id", initialSupplierId, { shouldDirty: false });
    }
  }, [
    canViewSuppliers,
    dirtyFields.supplier_id,
    initialSupplierId,
    suppliersData,
    setValue,
  ]);

  function setFieldError(key: string, message: string) {
    setFieldErrors((prev) => ({ ...prev, [key]: message }));
  }

  async function runPipeline(values: CaptureValues, completeIntent: boolean) {
    setPending(true);
    setFormError(null);
    setFieldErrors({});
    setStatusMessage(null);
    setAmbiguous(false);
    const cp = { ...checkpointRef.current };
    const today = new Date().toISOString().slice(0, 10);
    try {
      // (1) Draft create / PATCH (resume). Never includes a requirement.
      if (!cp.draftId) {
        try {
          const created = await createOption.mutateAsync({
            name: values.name.trim(),
            description: values.description?.trim() || "",
            barcode: values.barcode?.trim() || "",
            is_draft: true,
          });
          cp.draftId = created.id;
          checkpointRef.current = cp;
          setDraftId(created.id);
        } catch (err) {
          const apiErr = err instanceof ApiError ? err : null;
          const mayBeAmbiguous = !apiErr || apiErr.status >= 500;
          setFieldErrors(fieldErrorsFrom(err));
          setFormError(apiErrorMessage(err, "Could not save the draft."));
          if (mayBeAmbiguous) {
            setAmbiguous(true);
          }
          return;
        }
      } else if (cp.resumed && !cp.patched) {
        try {
          await updateOption.mutateAsync({
            id: cp.draftId,
            body: {
              name: values.name.trim(),
              description: values.description?.trim() || "",
              barcode: values.barcode?.trim() || "",
            },
          });
          cp.patched = true;
          checkpointRef.current = cp;
        } catch (err) {
          setFieldErrors(fieldErrorsFrom(err));
          setFormError(apiErrorMessage(err, "Could not save the draft."));
          setPendingIntent(completeIntent ? "complete" : "draft");
          return;
        }
      }
      const currentDraftId = cp.draftId;

      // (2) Photo upload linked to the draft; retry reuses uploadAssetXhr.
      if (selectedFile && !cp.uploaded) {
        try {
          await uploadAssetXhr(
            projectId,
            selectedFile,
            {
              kind: "photo",
              label: values.name.trim(),
              visibility: "internal",
              link_type: "product_option",
              link_id: currentDraftId,
            },
            setUploadProgress,
          );
          cp.uploaded = true;
          checkpointRef.current = cp;
          void queryClient.invalidateQueries({
            queryKey: ["projects", projectId, "assets"],
          });
        } catch (err) {
          setFormError(
            apiErrorMessage(
              err,
              "Upload failed. Your draft is saved; retry the upload or add the photo later.",
            ),
          );
          setPendingIntent(completeIntent ? "complete" : "draft");
          return;
        }
      }

      // (3) Optional supplier offer + price via the existing nested endpoints.
      if (values.supplier_id && !cp.offerId && currentDraftId) {
        try {
          const offer = await createOffer.mutateAsync({
            optionId: currentDraftId,
            body: { supplier: values.supplier_id, availability: "unknown" },
          });
          cp.offerId = offer.id;
          checkpointRef.current = cp;
        } catch (err) {
          setFieldErrors(fieldErrorsFrom(err));
          setFormError(apiErrorMessage(err, "Could not record the supplier."));
          setPendingIntent(completeIntent ? "complete" : "draft");
          return;
        }
      }
      if (
        cp.offerId &&
        values.price_amount &&
        !cp.priceAdded &&
        currentDraftId
      ) {
        try {
          await createOfferPrice.mutateAsync({
            optionId: currentDraftId,
            offerId: cp.offerId,
            body: {
              amount: values.price_amount,
              currency: (
                values.price_currency?.trim() ||
                project.currency ||
                ""
              ).toUpperCase(),
              tax_basis: project.price_basis ?? "inclusive",
              tax_rate: null,
              captured_on: today,
              valid_until: null,
              source: "manual",
              source_reference: "",
            } as Parameters<typeof createOfferPrice.mutateAsync>[0]["body"],
          });
          cp.priceAdded = true;
          checkpointRef.current = cp;
        } catch (err) {
          setFieldErrors(fieldErrorsFrom(err));
          setFormError(apiErrorMessage(err, "Could not record the price."));
          setPendingIntent(completeIntent ? "complete" : "draft");
          return;
        }
      }

      // (4) Optional immediate completion.
      if (completeIntent && currentDraftId && values.requirement_id) {
        try {
          await completeOption.mutateAsync({
            id: currentDraftId,
            body: { requirement: values.requirement_id },
          });
        } catch (err) {
          setFieldErrors(fieldErrorsFrom(err));
          setFormError(apiErrorMessage(err, "Could not complete the option."));
          setPendingIntent("complete");
          return;
        }
      }

      setStatusMessage(
        completeIntent ? "Saved and completed." : "Draft saved.",
      );
      reset(defaultValues(project, initialRequirementId, initialSupplierId));
      setSelectedFile(null);
      checkpointRef.current = emptyCheckpoint();
      setDraftId(null);
      setPendingIntent(null);
    } finally {
      setPending(false);
      setUploadProgress(null);
    }
  }

  async function submit(values: CaptureValues, completeIntent: boolean) {
    if (completeIntent && !values.requirement_id) {
      setFieldError(
        "requirement_id",
        "Choose a requirement to complete, or save as draft.",
      );
      return;
    }
    await runPipeline(values, completeIntent);
  }

  const onSaveDraft = handleSubmit(async (values) => {
    await submit(values, false);
  });
  const onSaveComplete = handleSubmit(async (values) => {
    await submit(values, true);
  });

  function retry() {
    const parsed = captureSchema.safeParse(getValues());
    if (!parsed.success) {
      const mapped: Record<string, string> = {};
      for (const issue of parsed.error.issues) {
        const key = String(issue.path[0] ?? "");
        if (key && !mapped[key]) mapped[key] = issue.message;
      }
      setFieldErrors(mapped);
      return;
    }
    if (pendingIntent === "complete" && !parsed.data.requirement_id) {
      setFieldError(
        "requirement_id",
        "Choose a requirement to complete, or save as draft.",
      );
      return;
    }
    // Resume PATCH is safely re-runnable; reset it so edits made after a failed
    // step are persisted before completion is retried.
    checkpointRef.current = { ...checkpointRef.current, patched: false };
    void runPipeline(parsed.data, pendingIntent === "complete");
  }

  function resumeDraft(option: ProductOption) {
    checkpointRef.current = {
      ...emptyCheckpoint(),
      draftId: option.id,
      resumed: true,
    };
    setDraftId(option.id);
    setSelectedFile(null);
    setPendingIntent(null);
    setFormError(null);
    setFieldErrors({});
    setStatusMessage(null);
    setAmbiguous(false);
    reset({
      name: option.name ?? "",
      description: option.description ?? "",
      barcode: option.barcode ?? "",
      requirement_id: option.requirement ?? "",
      room_id: "",
      supplier_id: "",
      price_amount: "",
      price_currency: project.currency ?? "",
    });
  }

  const showRetry = pendingIntent !== null && !pending && draftId !== null;

  return (
    <div className="space-y-4">
      <h2 className="text-xl font-semibold">Capture an alternative</h2>
      <p className="text-sm text-neutral-600">
        Add a product photo and label, then save it as a draft or attach it to
        the selected renovation item. Product details can be reviewed on the
        alternative page.
      </p>

      <Card>
        <form className="space-y-3" noValidate onSubmit={onSaveDraft}>
          <div className="space-y-1">
            <Label htmlFor="capture-label">Label</Label>
            <Input id="capture-label" maxLength={200} {...register("name")} />
            <FieldError message={fieldErrors.name ?? errors.name?.message} />
          </div>

          {canUpload ? (
            <div className="space-y-1">
              <Label htmlFor="capture-photo">Photo (JPEG, PNG or WebP)</Label>
              <input
                id="capture-photo"
                type="file"
                accept="image/jpeg,image/png,image/webp"
                capture="environment"
                onChange={(event) =>
                  setSelectedFile(event.target.files?.[0] ?? null)
                }
                className="flex min-h-11 w-full rounded-md border border-neutral-300 bg-white px-3 py-2 text-sm focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-neutral-900"
              />
              {selectedFile ? (
                <p className="text-sm text-neutral-600">
                  Selected: {selectedFile.name}
                </p>
              ) : null}
              {uploadProgress !== null ? (
                <div>
                  <div
                    role="progressbar"
                    aria-valuenow={uploadProgress}
                    aria-valuemin={0}
                    aria-valuemax={100}
                    aria-label="Upload progress"
                    className="h-2 w-full rounded bg-neutral-200"
                  >
                    <div
                      className="h-2 rounded bg-neutral-900"
                      style={{ width: `${uploadProgress}%` }}
                    />
                  </div>
                  <p className="mt-1 text-sm text-neutral-600">
                    Uploading… {uploadProgress}%
                  </p>
                </div>
              ) : null}
            </div>
          ) : (
            <p className="text-sm text-neutral-600">
              Photo upload requires upload permission; you can still save the
              draft.
            </p>
          )}

          <div className="space-y-1">
            <Label htmlFor="capture-notes">Notes (optional)</Label>
            <textarea
              id="capture-notes"
              className={textareaClass}
              rows={3}
              {...register("description")}
            />
            <FieldError
              message={fieldErrors.description ?? errors.description?.message}
            />
          </div>

          <BarcodeField
            value={barcodeValue}
            onChange={(value) => {
              // Keep react-hook-form's value in sync with the manual/scanned entry.
              setValue("barcode", value, { shouldDirty: true });
            }}
            error={fieldErrors.barcode ?? errors.barcode?.message}
          />

          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
            <div className="space-y-1">
              <Label htmlFor="capture-room">Room (filters requirements)</Label>
              <select
                id="capture-room"
                className={selectClass}
                {...register("room_id")}
              >
                <option value="">All rooms</option>
                {(roomsData?.results ?? []).map((room) => (
                  <option key={room.id} value={room.id}>
                    {room.name}
                  </option>
                ))}
              </select>
            </div>
            <div className="space-y-1">
              <Label htmlFor="capture-requirement">
                Requirement (optional)
              </Label>
              <select
                id="capture-requirement"
                className={selectClass}
                {...register("requirement_id")}
              >
                <option value="">No requirement yet (save as draft)</option>
                {filteredRequirements.map((requirement) => (
                  <option key={requirement.id} value={requirement.id}>
                    {requirement.name}
                  </option>
                ))}
              </select>
              <FieldError
                message={
                  fieldErrors.requirement_id ?? errors.requirement_id?.message
                }
              />
            </div>
          </div>

          <fieldset className="space-y-3 rounded-md border border-neutral-200 p-3">
            <legend className="px-1 text-sm font-medium">
              Supplier and price (optional)
            </legend>
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
              <div className="space-y-1">
                <Label htmlFor="capture-supplier">Supplier (optional)</Label>
                <select
                  id="capture-supplier"
                  className={selectClass}
                  disabled={!canViewSuppliers}
                  {...register("supplier_id")}
                >
                  <option value="">No supplier</option>
                  {canViewSuppliers
                    ? (suppliersData?.results ?? []).map((supplier) => (
                        <option key={supplier.id} value={supplier.id}>
                          {supplier.name}
                        </option>
                      ))
                    : null}
                </select>
                <FieldError
                  message={
                    fieldErrors.supplier_id ?? errors.supplier_id?.message
                  }
                />
              </div>
              <div className="space-y-1">
                <Label htmlFor="capture-price-amount">
                  Price amount (optional)
                </Label>
                <Input
                  id="capture-price-amount"
                  inputMode="decimal"
                  {...register("price_amount")}
                />
                <FieldError
                  message={
                    fieldErrors.price_amount ?? errors.price_amount?.message
                  }
                />
              </div>
              <div className="space-y-1">
                <Label htmlFor="capture-price-currency">
                  Currency (optional)
                </Label>
                <Input
                  id="capture-price-currency"
                  maxLength={3}
                  {...register("price_currency")}
                />
                <FieldError
                  message={
                    fieldErrors.price_currency ?? errors.price_currency?.message
                  }
                />
              </div>
              <div className="space-y-1">
                <Label htmlFor="capture-price-basis">Tax basis</Label>
                <Input
                  id="capture-price-basis"
                  value={
                    project.price_basis === "exclusive" ? "ex. tax" : "inc. tax"
                  }
                  readOnly
                />
                <p className="text-sm text-neutral-600">
                  Captured date: {new Date().toISOString().slice(0, 10)}
                </p>
              </div>
            </div>
          </fieldset>

          {formError ? (
            <p role="alert" className="text-sm text-red-700">
              {formError}
            </p>
          ) : null}
          {ambiguous ? (
            <p
              role="alert"
              className="rounded-md border border-amber-300 bg-amber-50 p-3 text-sm text-amber-900"
            >
              Could not confirm whether this was saved. Check the draft list
              below or the{" "}
              <Link className="underline" href={`/projects/${projectId}/files`}>
                Files library
              </Link>{" "}
              (unassigned) before trying again.
            </p>
          ) : null}
          {statusMessage ? (
            <p role="status" className="text-sm text-green-800">
              {statusMessage}
            </p>
          ) : null}

          <div className="flex flex-wrap gap-2">
            <Button type="submit" disabled={pending}>
              {pending ? "Saving…" : "Save draft"}
            </Button>
            <Button
              type="button"
              variant="outline"
              disabled={pending}
              onClick={() => void onSaveComplete()}
            >
              {pending ? "Saving…" : "Save and complete"}
            </Button>
            {showRetry ? (
              <Button
                type="button"
                variant="outline"
                disabled={pending}
                onClick={retry}
              >
                Retry
              </Button>
            ) : null}
          </div>
        </form>
      </Card>

      <section aria-labelledby="capture-drafts-heading" className="space-y-2">
        <h3 id="capture-drafts-heading" className="font-semibold">
          Drafts
        </h3>
        {draftsLoading ? (
          <LoadingState label="Loading drafts…" />
        ) : draftsError ? (
          <ErrorState
            message={apiErrorMessage(draftsError, "Could not load drafts.")}
          />
        ) : drafts.length === 0 ? (
          <p
            role="status"
            className="rounded-md border border-dashed border-neutral-300 p-4 text-sm text-neutral-700"
          >
            No drafts yet.
          </p>
        ) : (
          <ul className="space-y-2">
            {drafts.map((draft) => (
              <li
                key={draft.id}
                className="flex flex-wrap items-center justify-between gap-2 rounded-md border border-neutral-200 p-3"
              >
                <div className="min-w-0">
                  <p className="break-words font-medium">{draft.name}</p>
                  {draft.barcode ? (
                    <p className="text-sm text-neutral-600">
                      Barcode: {draft.barcode}
                    </p>
                  ) : null}
                  {draft.description ? (
                    <p className="break-words text-sm text-neutral-600">
                      {draft.description}
                    </p>
                  ) : null}
                </div>
                <Button
                  type="button"
                  variant="outline"
                  onClick={() => resumeDraft(draft)}
                >
                  Resume
                </Button>
              </li>
            ))}
          </ul>
        )}
      </section>
    </div>
  );
}
