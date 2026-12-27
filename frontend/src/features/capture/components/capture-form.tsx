"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { useQueryClient } from "@tanstack/react-query";
import { useId, useRef, useState } from "react";
import { Controller, useForm } from "react-hook-form";

import { Button } from "@/components/ui/button";
import { ChipGroup } from "@/components/ui/chip-group";
import { Combobox } from "@/components/ui/combobox";
import { Field } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { LoadingState } from "@/components/ui/states";
import { Textarea } from "@/components/ui/textarea";
import { PhotoField } from "@/features/media";
import { PhotoReader, type OcrSuggestion } from "@/features/ocr";
import {
  BarcodeField,
  captureSchema,
  type CaptureValues,
  type ProductOption,
} from "@/features/products";
import {
  getMyMembership,
  hasCapability,
  useProject,
  type ProjectDetail,
} from "@/features/projects";
import { apiErrorMessage } from "@/features/projects/api";
import { useRequirements, useRooms } from "@/features/requirements";
import { useSuppliers } from "@/features/suppliers";
import { ApiError } from "@/lib/api/client";
import { todayIso } from "@/lib/dates";

import { useCaptureQueue } from "../queue";
import {
  isTemporary,
  newCaptureId,
  newProgress,
  sendCapture,
  type Capture,
} from "../send";

const SERVER_FIELDS: Record<string, keyof CaptureValues> = {
  name: "name",
  description: "description",
  barcode: "barcode",
  requirement: "requirement_id",
  supplier: "supplier_id",
  amount: "price_amount",
  currency: "price_currency",
};

export interface CaptureContext {
  /** The visit the product is added to; also fixes the store. */
  visitId?: string;
  supplierId?: string;
  requirementId?: string;
  /** Items of the visit, offered first. */
  visitItemIds?: string[];
}

export interface CaptureResult {
  name: string;
  /** False when it is kept on the device for now. */
  uploaded: boolean;
  /** The user wants to add the next product straight away. */
  another: boolean;
}

interface CaptureFormProps {
  projectId: string;
  context?: CaptureContext;
  /** An earlier product without an item, to finish now. */
  draft?: ProductOption;
  onSaved?: (result: CaptureResult) => void;
}

function CaptureFields({
  projectId,
  project,
  context = {},
  draft,
  onSaved,
}: CaptureFormProps & { project: ProjectDetail }) {
  // Two forms can be on one page, so field ids must differ.
  const uid = `capture-${useId().replace(/:/g, "")}`;
  const queryClient = useQueryClient();
  const queue = useCaptureQueue();
  const membership = getMyMembership(project);
  const canUpload = hasCapability(membership, "media.upload");
  const canViewStores = hasCapability(membership, "internal.view");
  const { data: items } = useRequirements(projectId, { ordering: "name", limit: 200 });
  const { data: rooms } = useRooms(projectId);
  const { data: stores } = useSuppliers(
    projectId,
    { ordering: "name", limit: 200 },
    canViewStores && !context.visitId,
  );
  const blank: CaptureValues = {
    name: "",
    description: "",
    barcode: "",
    requirement_id: context.requirementId ?? "",
    supplier_id: context.supplierId ?? "",
    price_amount: "",
    price_currency: project.currency ?? "",
  };
  const {
    register,
    control,
    handleSubmit,
    reset,
    setError,
    setValue,
    formState: { errors },
  } = useForm<CaptureValues>({
    resolver: zodResolver(captureSchema),
    defaultValues: draft
      ? {
          ...blank,
          name: draft.name,
          description: draft.description ?? "",
          barcode: draft.barcode ?? "",
        }
      : blank,
  });
  const [photo, setPhoto] = useState<Blob | null>(null);
  const [saving, setSaving] = useState(false);
  const [percent, setPercent] = useState<number | null>(null);
  const [formError, setFormError] = useState<string | null>(null);
  const [saved, setSaved] = useState<string | null>(null);
  const [allItems, setAllItems] = useState(false);
  // What the server already confirmed when a save was rejected half way.
  const unfinished = useRef<Capture | null>(null);

  function buildCapture(values: CaptureValues): Capture {
    const previous = unfinished.current;
    const progress = previous
      ? { ...previous.progress, textChanged: Boolean(previous.progress.optionId) }
      : { ...newProgress(), optionId: draft?.id ?? null, textChanged: Boolean(draft) };
    if (previous && previous.photo !== photo) progress.photoSent = false;
    if (previous && previous.fields.supplierId !== values.supplier_id) {
      progress.offerId = null;
      progress.priceSent = false;
    }
    return {
      // A new id after a rejection: the corrected request is a different one.
      id: newCaptureId(),
      projectId,
      visitId: context.visitId ?? "",
      photo,
      progress,
      fields: {
        name: values.name.trim(),
        description: values.description?.trim() ?? "",
        barcode: values.barcode?.trim() ?? "",
        requirementId: values.requirement_id ?? "",
        supplierId: values.supplier_id ?? "",
        amount: values.price_amount ?? "",
        currency: (values.price_currency || project.currency || "").toUpperCase(),
        taxBasis: project.price_basis ?? "inclusive",
        capturedOn: todayIso(),
      },
    };
  }

  function showRejection(error: unknown) {
    const other: string[] = [];
    let marked = false;
    if (error instanceof ApiError) {
      for (const [key, messages] of Object.entries(error.details)) {
        const field = SERVER_FIELDS[key];
        const message = Array.isArray(messages) ? messages.join(" ") : String(messages);
        if (field) {
          setError(field, { message });
          marked = true;
        } else other.push(message);
      }
    }
    setFormError(
      other.join(" ") ||
        (marked
          ? "Not saved yet. Check the marked field."
          : apiErrorMessage(error, "Could not save the product.")),
    );
  }

  async function save(values: CaptureValues, another: boolean) {
    setSaving(true);
    setFormError(null);
    setSaved(null);
    let capture = buildCapture(values);
    let uploaded = true;
    try {
      await sendCapture(capture, {
        onStep: (next) => {
          capture = next;
        },
        onPhotoProgress: setPercent,
      });
    } catch (error) {
      const signedOut = error instanceof ApiError && error.status === 401;
      if (!isTemporary(error) && !signedOut) {
        unfinished.current = capture;
        showRejection(error);
        setSaving(false);
        setPercent(null);
        return;
      }
      try {
        await queue.add(capture, signedOut ? "Sign in again to upload this." : null);
        uploaded = false;
      } catch (keepError) {
        unfinished.current = capture;
        setFormError(
          `Not saved: the upload failed and this device could not keep it. ${
            keepError instanceof Error ? keepError.message : ""
          } Your entries are still here.`,
        );
        setSaving(false);
        setPercent(null);
        return;
      }
    }
    void queryClient.invalidateQueries({ queryKey: ["projects", projectId] });
    unfinished.current = null;
    setPhoto(null);
    setSaving(false);
    setPercent(null);
    // Same item and store for the next product; everything else starts empty.
    reset({
      ...blank,
      requirement_id: values.requirement_id,
      supplier_id: values.supplier_id,
    });
    const name = capture.fields.name;
    setSaved(
      uploaded
        ? `Saved ${name}.`
        : `${name} is saved on this device. Uploading when connection returns.`,
    );
    onSaved?.({ name, uploaded, another });
  }

  function applySuggestion({ values }: OcrSuggestion) {
    const fill = (field: keyof CaptureValues, value?: string) => {
      if (value) setValue(field, value, { shouldDirty: true, shouldValidate: true });
    };
    fill("name", values.name);
    fill("barcode", values.barcode);
    fill("price_amount", values.amount);
    fill("price_currency", values.currency);
  }

  const submit = (another: boolean) => handleSubmit((values) => save(values, another));
  const roomNames = new Map(rooms?.results.map((room) => [room.id, room.name]));
  const itemOptions = [
    { value: "", label: "No item yet" },
    ...(items?.results ?? []).map((item) => ({
      value: item.id,
      label: item.name,
      description: item.room ? roomNames.get(item.room) : "No room",
    })),
  ];
  const visitItems = (context.visitItemIds ?? []).flatMap((id) =>
    itemOptions.filter((option) => option.value === id),
  );
  const basis = project.price_basis === "exclusive" ? "without tax" : "with tax";

  return (
    <form
      className="space-y-4"
      noValidate
      onSubmit={(event) => void submit(false)(event)}
    >
      {canUpload ? (
        <>
          <PhotoField value={photo} onChange={setPhoto} />
          <PhotoReader
            projectId={projectId}
            photo={photo}
            target="product"
            kinds={canViewStores ? ["name", "price", "barcode"] : ["name", "barcode"]}
            onUse={applySuggestion}
          />
        </>
      ) : (
        <p className="text-secondary text-slate">Your role cannot upload photos.</p>
      )}
      <Field id={`${uid}-name`} label="Product name" error={errors.name?.message}>
        <Input maxLength={200} autoComplete="off" {...register("name")} />
      </Field>
      <Controller
        control={control}
        name="requirement_id"
        render={({ field }) =>
          visitItems.length > 0 && !allItems ? (
            <div>
              <ChipGroup
                label="For which item?"
                options={[...visitItems, itemOptions[0]].map(({ value, label }) => ({
                  value,
                  label,
                }))}
                value={field.value ?? ""}
                onChange={field.onChange}
                error={errors.requirement_id?.message}
              />
              <Button variant="ghost" onClick={() => setAllItems(true)}>
                Another item
              </Button>
            </div>
          ) : (
            <Combobox
              id={`${uid}-item`}
              label="For which item?"
              options={itemOptions}
              value={field.value ?? ""}
              onValueChange={field.onChange}
              searchPlaceholder="Search items"
              hint="Without an item, the product waits on the Add product page."
              error={errors.requirement_id?.message}
            />
          )
        }
      />
      {canViewStores && !context.visitId ? (
        <Controller
          control={control}
          name="supplier_id"
          render={({ field }) => (
            <Combobox
              id={`${uid}-store`}
              label="Store (optional)"
              options={[
                { value: "", label: "No store" },
                ...(stores?.results ?? []).map((store) => ({
                  value: store.id,
                  label: store.name,
                })),
              ]}
              value={field.value ?? ""}
              onValueChange={field.onChange}
              searchPlaceholder="Search stores"
              error={errors.supplier_id?.message}
            />
          )}
        />
      ) : null}
      {canViewStores ? (
        <div className="grid grid-cols-[1fr_6rem] gap-3">
          <Field
            id={`${uid}-price`}
            label="Price (optional)"
            hint={`For one unit, ${basis}.`}
            error={errors.price_amount?.message}
          >
            <Input inputMode="decimal" autoComplete="off" {...register("price_amount")} />
          </Field>
          <Field
            id={`${uid}-currency`}
            label="Currency"
            error={errors.price_currency?.message}
          >
            <Input
              maxLength={3}
              autoCapitalize="characters"
              className="uppercase"
              {...register("price_currency")}
            />
          </Field>
        </div>
      ) : null}
      <details open={Boolean(errors.barcode || draft?.barcode || draft?.description) || undefined}>
        <summary className="flex min-h-11 cursor-pointer items-center text-secondary font-medium text-blueprint focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blueprint">
          Barcode and notes
        </summary>
        <div className="space-y-4 pt-2">
          <Controller
            control={control}
            name="barcode"
            render={({ field }) => (
              <BarcodeField
                id={`${uid}-barcode`}
                value={field.value ?? ""}
                onChange={field.onChange}
                error={errors.barcode?.message}
              />
            )}
          />
          <Field
            id={`${uid}-notes`}
            label="Notes (optional)"
            error={errors.description?.message}
          >
            <Textarea rows={2} {...register("description")} />
          </Field>
        </div>
      </details>
      {/* In a sheet the actions stay in reach while the fields scroll. */}
      <div className="space-y-2 [[role=dialog]_&]:sticky [[role=dialog]_&]:bottom-0 [[role=dialog]_&]:bg-surface [[role=dialog]_&]:py-2">
        {formError ? (
          <p role="alert" className="text-secondary font-medium text-danger">
            {formError}
          </p>
        ) : null}
        <p role="status" className={saved ? "text-secondary font-medium text-sage" : "sr-only"}>
          {saving && percent !== null ? `Uploading photo: ${percent}%` : (saved ?? "")}
        </p>
        <div className="flex flex-wrap gap-2">
          <Button type="submit" disabled={saving} className="flex-1 sm:flex-none">
            {saving ? "Saving…" : "Save"}
          </Button>
          <Button
            variant="secondary"
            disabled={saving}
            className="flex-1 sm:flex-none"
            onClick={() => void submit(true)()}
          >
            Save and add another
          </Button>
        </div>
      </div>
    </form>
  );
}

/** Add one product: photo, name, item, price. Everything but the name is optional. */
export function CaptureForm(props: CaptureFormProps) {
  const { data: project } = useProject(props.projectId);
  if (!project) return <LoadingState label="Loading form…" />;
  return <CaptureFields {...props} project={project} />;
}
