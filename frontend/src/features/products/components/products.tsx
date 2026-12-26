"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import Link from "next/link";
import { useState } from "react";
import {
  useFieldArray,
  useForm,
  useWatch,
  type Control,
  type FieldErrors,
} from "react-hook-form";

import { useSubmit } from "@/components/form-submit";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Sheet } from "@/components/ui/sheet";
import { CommentThread } from "@/features/comments";
import {
  ImportFromUrlPanel,
  type ImportSuggestionField,
} from "@/features/imports";
import {
  AssetUploader,
  PhotoGallery,
  contentUrl,
  isImageAsset,
  useAssetsForTarget,
  type MediaAsset,
} from "@/features/media";
import {
  ConfirmDialog,
  EmptyState,
  ErrorState,
  LoadingState,
  getMyMembership,
  hasCapability,
  useProject,
} from "@/features/projects";
import { useBranches, useSuppliers, safeHttpUrl } from "@/features/suppliers";
import { formatDecimalString } from "@/lib/money";

import { apiErrorMessage, type Offer, type ProductOption } from "../api";
import {
  useArchiveOffer,
  useArchiveOption,
  useChangeOptionStatus,
  useCreateOffer,
  useCreateOfferPrice,
  useCreateOption,
  useOfferPrices,
  useOffers,
  useOption,
  useOptions,
  useRestoreOffer,
  useRestoreOption,
  useSetPreferredOffer,
  useUpdateOffer,
  useUpdateOption,
} from "../hooks";
import {
  availabilities,
  dimensionUnits,
  offerPriceSchema,
  offerSchema,
  optionSchema,
  priceSources,
  taxBases,
  type OfferPriceValues,
  type OfferValues,
  type OptionValues,
  type SpecificationEntry,
} from "../schemas";

const selectClass =
  "flex h-11 w-full rounded-md border border-neutral-300 bg-white px-3 py-2 text-sm focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-neutral-900";

const textareaClass =
  "flex w-full rounded-md border border-neutral-300 bg-white px-3 py-2 text-sm focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-neutral-900";

export function taxBasisLabel(basis: string | null | undefined): string {
  return basis === "exclusive" ? "ex. tax" : "inc. tax";
}

function FieldError({ message }: { message?: string }) {
  return message ? <p className="text-sm text-red-700">{message}</p> : null;
}

/** Only http(s) URLs may be rendered as links; anything else stays plain text. */
export function ProductUrlLink({ url }: { url?: string | null }) {
  if (!url) return null;
  const safe = safeHttpUrl(url);
  if (!safe) return <span>{url}</span>;
  return (
    <a
      className="underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-neutral-900"
      href={safe}
      target="_blank"
      rel="noopener noreferrer"
    >
      {url}
    </a>
  );
}

function asSpecifications(value: unknown): SpecificationEntry[] {
  if (!Array.isArray(value)) return [];
  return value.filter(
    (e): e is SpecificationEntry =>
      typeof e === "object" && e !== null && "name" in e && "value" in e,
  );
}

export function SpecificationsEditor({
  control,
  errors,
}: {
  control: Control<OptionValues>;
  errors: FieldErrors<OptionValues>;
}) {
  const { fields, append, remove } = useFieldArray({
    control,
    name: "specifications",
  });
  return (
    <fieldset className="space-y-3">
      <legend className="font-medium">Specifications</legend>
      <p className="text-sm text-neutral-600">
        Up to 50 entries, each with a name, value and optional unit.
      </p>
      {fields.map((field, index) => (
        <div
          key={field.id}
          className="grid grid-cols-1 gap-3 rounded-md border border-neutral-200 p-3 sm:grid-cols-3"
        >
          <div className="space-y-1">
            <Label htmlFor={`spec-name-${index}`}>
              Specification name {index + 1}
            </Label>
            <Input
              id={`spec-name-${index}`}
              maxLength={200}
              {...control.register(`specifications.${index}.name`)}
            />
            <FieldError
              message={errors.specifications?.[index]?.name?.message}
            />
          </div>
          <div className="space-y-1">
            <Label htmlFor={`spec-value-${index}`}>
              Specification value {index + 1}
            </Label>
            <Input
              id={`spec-value-${index}`}
              maxLength={200}
              {...control.register(`specifications.${index}.value`)}
            />
            <FieldError
              message={errors.specifications?.[index]?.value?.message}
            />
          </div>
          <div className="space-y-1">
            <Label htmlFor={`spec-unit-${index}`}>
              Specification unit {index + 1} (optional)
            </Label>
            <Input
              id={`spec-unit-${index}`}
              maxLength={200}
              {...control.register(`specifications.${index}.unit`)}
            />
            <FieldError
              message={errors.specifications?.[index]?.unit?.message}
            />
          </div>
          <div className="sm:col-span-3">
            <Button
              type="button"
              variant="outline"
              aria-label={`Remove specification ${index + 1}`}
              onClick={() => remove(index)}
            >
              Remove specification {index + 1}
            </Button>
          </div>
        </div>
      ))}
      <FieldError
        message={
          errors.specifications?.message ?? errors.specifications?.root?.message
        }
      />
      <Button
        type="button"
        variant="outline"
        disabled={fields.length >= 50}
        onClick={() => append({ name: "", value: "" })}
      >
        Add specification
      </Button>
    </fieldset>
  );
}

function optionValuesFrom(option?: ProductOption): OptionValues {
  if (!option) {
    return {
      name: "",
      requirement: "",
      is_draft: false,
      description: "",
      manufacturer: "",
      model_number: "",
      sku: "",
      barcode: "",
      range_name: "",
      variant: "",
      style: "",
      colour: "",
      colour_code: "",
      finish: "",
      material: "",
      width: "",
      height: "",
      depth: "",
      dimension_unit: "mm",
      specifications: [],
      warranty_info: "",
      certifications: "",
      product_url: "",
      installation_notes: "",
      technical_notes: "",
      internal_notes: "",
    };
  }
  return {
    name: option.name ?? "",
    requirement: option.requirement ?? "",
    is_draft: Boolean(option.is_draft),
    description: option.description ?? "",
    manufacturer: option.manufacturer ?? "",
    model_number: option.model_number ?? "",
    sku: option.sku ?? "",
    barcode: option.barcode ?? "",
    range_name: option.range_name ?? "",
    variant: option.variant ?? "",
    style: option.style ?? "",
    colour: option.colour ?? "",
    colour_code: option.colour_code ?? "",
    finish: option.finish ?? "",
    material: option.material ?? "",
    width: option.width ?? "",
    height: option.height ?? "",
    depth: option.depth ?? "",
    dimension_unit: option.dimension_unit ?? "mm",
    specifications: asSpecifications(option.specifications),
    warranty_info: option.warranty_info ?? "",
    certifications: option.certifications ?? "",
    product_url: option.product_url ?? "",
    installation_notes: option.installation_notes ?? "",
    technical_notes: option.technical_notes ?? "",
    internal_notes: option.internal_notes ?? "",
  };
}

export function OptionForm({
  projectId,
  requirementId,
  initial,
  onSaved,
}: {
  projectId: string;
  requirementId?: string;
  initial?: ProductOption;
  onSaved?: (option: ProductOption) => void;
}) {
  const { data: project } = useProject(projectId);
  const canImportUrl = hasCapability(getMyMembership(project), "catalog.write");
  const createOption = useCreateOption(projectId);
  const updateOption = useUpdateOption(projectId);
  const { error: formError, submit } = useSubmit("Could not save the alternative.");
  const defaults = optionValuesFrom(initial);
  if (requirementId && !initial) defaults.requirement = requirementId;
  const {
    register,
    handleSubmit,
    control,
    reset,
    setValue,
    formState: { errors, isSubmitting },
  } = useForm<OptionValues>({
    resolver: zodResolver(optionSchema),
    defaultValues: defaults,
  });

  function onSubmit(values: OptionValues) {
    const requirement = values.requirement?.trim() ? values.requirement : null;
    const body = {
      name: values.name.trim(),
      // Create only: PATCH must not complete a draft or re-draft a non-draft
      // (draft completion is the Phase 13 endpoint), so updates omit both.
      ...(initial
        ? {}
        : {
            requirement,
            is_draft: requirement ? false : Boolean(values.is_draft),
          }),
      description: values.description?.trim() || "",
      manufacturer: values.manufacturer?.trim() || "",
      model_number: values.model_number?.trim() || "",
      sku: values.sku?.trim() || "",
      barcode: values.barcode?.trim() || "",
      range_name: values.range_name?.trim() || "",
      variant: values.variant?.trim() || "",
      style: values.style?.trim() || "",
      colour: values.colour?.trim() || "",
      colour_code: values.colour_code?.trim() || "",
      finish: values.finish?.trim() || "",
      material: values.material?.trim() || "",
      width: values.width ? values.width : null,
      height: values.height ? values.height : null,
      depth: values.depth ? values.depth : null,
      dimension_unit: values.dimension_unit ?? "mm",
      specifications: (values.specifications ?? []).map((s) => {
        const entry: SpecificationEntry = {
          name: s.name.trim(),
          value: s.value.trim(),
        };
        if (s.unit?.trim()) entry.unit = s.unit.trim();
        return entry;
      }),
      warranty_info: values.warranty_info?.trim() || "",
      certifications: values.certifications?.trim() || "",
      product_url: values.product_url?.trim() || "",
      installation_notes: values.installation_notes?.trim() || "",
      technical_notes: values.technical_notes?.trim() || "",
      internal_notes: values.internal_notes?.trim() || "",
    };
    return submit(async () => {
      if (initial) {
        const saved = await updateOption.mutateAsync({ id: initial.id, body });
        onSaved?.(saved);
        return;
      }
      const saved = await createOption.mutateAsync(body);
      reset({ ...optionValuesFrom(), requirement: requirementId ?? "" });
      onSaved?.(saved);
    });
  }

  function onUseImportSuggestion(field: ImportSuggestionField, value: string) {
    setValue(field, value, { shouldDirty: true, shouldValidate: true });
  }

  const suffix = initial ? "-edit" : "";
  const textField = (
    label: string,
    name: keyof OptionValues,
    opts: { maxLength?: number; optional?: boolean } = {},
  ) => (
    <div className="space-y-1">
      <Label htmlFor={`option-${name}${suffix}`}>
        {label}
        {opts.optional ? " (optional)" : ""}
      </Label>
      <Input
        id={`option-${name}${suffix}`}
        maxLength={opts.maxLength}
        {...register(name)}
      />
      <FieldError message={errors[name]?.message as string | undefined} />
    </div>
  );

  return (
    <div className="mt-3 space-y-4">
      {canImportUrl ? (
        <ImportFromUrlPanel
          projectId={projectId}
          onUseSuggestion={onUseImportSuggestion}
        />
      ) : null}
      <form className="space-y-4" noValidate onSubmit={handleSubmit(onSubmit)}>
        <fieldset className="space-y-3">
          <legend className="font-medium">Identity</legend>
          {textField("Alternative name", "name", { maxLength: 200 })}
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
            {textField("Manufacturer", "manufacturer", {
              maxLength: 200,
              optional: true,
            })}
            {textField("Model number", "model_number", {
              maxLength: 200,
              optional: true,
            })}
            {textField("SKU", "sku", { maxLength: 200, optional: true })}
            {textField("Barcode", "barcode", { maxLength: 64, optional: true })}
            {textField("Product URL", "product_url", {
              maxLength: 500,
              optional: true,
            })}
          </div>
          <div className="space-y-1">
            <Label htmlFor={`option-description${suffix}`}>
              Description (optional)
            </Label>
            <textarea
              id={`option-description${suffix}`}
              className={textareaClass}
              rows={3}
              {...register("description")}
            />
          </div>
        </fieldset>

        <fieldset className="space-y-3">
          <legend className="font-medium">Variant</legend>
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
            {textField("Range name", "range_name", {
              maxLength: 200,
              optional: true,
            })}
            {textField("Variant", "variant", {
              maxLength: 200,
              optional: true,
            })}
            {textField("Style", "style", { maxLength: 200, optional: true })}
            {textField("Colour", "colour", { maxLength: 200, optional: true })}
            {textField("Colour code", "colour_code", {
              maxLength: 200,
              optional: true,
            })}
            {textField("Finish", "finish", { maxLength: 200, optional: true })}
            {textField("Material", "material", {
              maxLength: 200,
              optional: true,
            })}
          </div>
        </fieldset>

        <fieldset className="space-y-3">
          <legend className="font-medium">Dimensions</legend>
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-4">
            {textField("Width", "width", { optional: true })}
            {textField("Height", "height", { optional: true })}
            {textField("Depth", "depth", { optional: true })}
            <div className="space-y-1">
              <Label htmlFor={`option-dimension_unit${suffix}`}>
                Dimension unit
              </Label>
              <select
                id={`option-dimension_unit${suffix}`}
                className={selectClass}
                {...register("dimension_unit")}
              >
                {dimensionUnits.map((u) => (
                  <option key={u} value={u}>
                    {u}
                  </option>
                ))}
              </select>
              <FieldError message={errors.dimension_unit?.message} />
            </div>
          </div>
        </fieldset>

        <SpecificationsEditor control={control} errors={errors} />

        <fieldset className="space-y-3">
          <legend className="font-medium">Notes</legend>
          <div className="space-y-1">
            <Label htmlFor={`option-warranty_info${suffix}`}>
              Warranty info (optional)
            </Label>
            <textarea
              id={`option-warranty_info${suffix}`}
              className={textareaClass}
              rows={2}
              {...register("warranty_info")}
            />
          </div>
          <div className="space-y-1">
            <Label htmlFor={`option-certifications${suffix}`}>
              Certifications (optional)
            </Label>
            <textarea
              id={`option-certifications${suffix}`}
              className={textareaClass}
              rows={2}
              {...register("certifications")}
            />
          </div>
          <div className="space-y-1">
            <Label htmlFor={`option-installation_notes${suffix}`}>
              Installation notes (optional)
            </Label>
            <textarea
              id={`option-installation_notes${suffix}`}
              className={textareaClass}
              rows={2}
              {...register("installation_notes")}
            />
          </div>
          <div className="space-y-1">
            <Label htmlFor={`option-technical_notes${suffix}`}>
              Technical notes (optional)
            </Label>
            <textarea
              id={`option-technical_notes${suffix}`}
              className={textareaClass}
              rows={2}
              {...register("technical_notes")}
            />
          </div>
          <div className="space-y-1">
            <Label htmlFor={`option-internal_notes${suffix}`}>
              Internal notes (optional)
            </Label>
            <textarea
              id={`option-internal_notes${suffix}`}
              className={textareaClass}
              rows={2}
              {...register("internal_notes")}
            />
          </div>
        </fieldset>

        {formError ? (
          <p role="alert" className="text-sm text-red-700">
            {formError}
          </p>
        ) : null}
        <Button type="submit" disabled={isSubmitting}>
          {initial ? "Save alternative" : "Create alternative"}
        </Button>
      </form>
    </div>
  );
}

export function RequirementOptionsSection({
  projectId,
  reqId,
}: {
  projectId: string;
  reqId: string;
}) {
  const { data: project } = useProject(projectId);
  const membership = getMyMembership(project);
  const canRead = hasCapability(membership, "project.view");
  const canWrite = hasCapability(membership, "catalog.write");
  const [showRejected, setShowRejected] = useState(false);
  const [addOpen, setAddOpen] = useState(false);
  const { data, isLoading, error } = useOptions(
    projectId,
    {
      requirement: reqId,
      include_rejected: showRejected || undefined,
      limit: 50,
    },
    canRead,
  );

  if (!project) return <LoadingState label="Loading alternatives…" />;

  const items = data?.results ?? [];

  return (
    <section
      aria-labelledby="requirement-options-heading"
      className="space-y-3"
    >
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2
          id="requirement-options-heading"
          className="text-section-title font-[620] text-ink"
        >
          Alternatives
        </h2>
        <div className="flex flex-wrap items-center gap-3">
          <Link
            className="inline-flex min-h-11 items-center underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-neutral-900"
            href={`/projects/${projectId}/requirements/${reqId}/compare`}
          >
            Compare alternatives
          </Link>
          {canWrite ? (
            <Button onClick={() => setAddOpen(true)}>Add alternative</Button>
          ) : null}
        </div>
      </div>
      <label className="flex min-h-11 items-center gap-2 text-sm">
        <input
          type="checkbox"
          checked={showRejected}
          onChange={(e) => setShowRejected(e.target.checked)}
        />{" "}
        Show rejected alternatives
      </label>
      {isLoading ? (
        <LoadingState label="Loading alternatives…" />
      ) : error ? (
        <ErrorState
          message={apiErrorMessage(error, "Could not load alternatives.")}
        />
      ) : items.length === 0 ? (
        <EmptyState message="No alternatives yet. Add the products you are considering." />
      ) : (
        <ul className="grid grid-cols-1 gap-3 sm:grid-cols-2">
          {items.map((option) => (
            <li key={option.id}>
              <AlternativeCard projectId={projectId} option={option} />
            </li>
          ))}
        </ul>
      )}
      {canWrite ? (
        <Sheet
          open={addOpen}
          onOpenChange={setAddOpen}
          title="Add alternative"
          description="A product you are considering for this item."
          className="md:w-[min(48rem,calc(100%-2rem))]"
        >
          <OptionForm
            projectId={projectId}
            requirementId={reqId}
            onSaved={() => setAddOpen(false)}
          />
        </Sheet>
      ) : null}
    </section>
  );
}

function AlternativeCard({
  projectId,
  option,
}: {
  projectId: string;
  option: ProductOption;
}) {
  const { assets } = useAssetsForTarget(projectId, "product_option", option.id);
  const photo = assets.find(
    (asset: MediaAsset) => asset.status === "ready" && isImageAsset(asset),
  );

  return (
    <Card className="h-full transition-colors duration-150 hover:border-emerald-800/40 motion-reduce:transition-none">
      <div className="flex items-start gap-4">
        {photo ? (
          // eslint-disable-next-line @next/next/no-img-element -- authorised private content via proxy
          <img
            src={contentUrl(projectId, photo.id, "thumb")}
            alt={photo.label || `${option.name} photo`}
            className="h-24 w-28 shrink-0 rounded-md object-cover"
            loading="lazy"
          />
        ) : null}
        <div className="min-w-0">
          <Link
            className="rounded-sm font-medium text-neutral-900 underline decoration-neutral-300 underline-offset-4 hover:decoration-emerald-900 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-emerald-900"
            href={`/projects/${projectId}/options/${option.id}`}
          >
            {option.name}
          </Link>
          <p className="mt-2 text-sm capitalize text-neutral-600">
            {String(option.status).replaceAll("_", " ")}
          </p>
          <p className="mt-1 text-sm text-neutral-700">
            {[option.manufacturer, option.model_number]
              .filter(Boolean)
              .join(" · ") || "Product details not added"}
          </p>
          {option.archived_at ? (
            <p className="mt-1 text-xs text-neutral-600">Archived</p>
          ) : null}
        </div>
      </div>
    </Card>
  );
}

function OfferForm({
  projectId,
  optionId,
  initial,
  offerId,
  onSaved,
}: {
  projectId: string;
  optionId: string;
  initial?: OfferValues;
  offerId?: string;
  onSaved?: () => void;
}) {
  const createOffer = useCreateOffer(projectId);
  const updateOffer = useUpdateOffer(projectId);
  const [formError, setFormError] = useState<string | null>(null);
  const { data: suppliersData } = useSuppliers(projectId, {
    ordering: "name",
    limit: 200,
  });
  const {
    register,
    handleSubmit,
    control,
    reset,
    formState: { errors, isSubmitting },
  } = useForm<OfferValues>({
    resolver: zodResolver(offerSchema),
    defaultValues: initial ?? {
      supplier: "",
      branch: "",
      supplier_sku: "",
      availability: "unknown",
      lead_time_days: "",
      internal_notes: "",
    },
  });
  const selectedSupplier = useWatch({ control, name: "supplier" });
  const { data: branchesData } = useBranches(
    projectId,
    selectedSupplier ?? "",
    {},
    Boolean(selectedSupplier),
  );

  async function onSubmit(values: OfferValues) {
    setFormError(null);
    const body = {
      supplier: values.supplier,
      branch: values.branch ? values.branch : null,
      supplier_sku: values.supplier_sku?.trim() || "",
      availability: values.availability ?? "unknown",
      lead_time_days: values.lead_time_days
        ? Number(values.lead_time_days)
        : null,
      internal_notes: values.internal_notes?.trim() || "",
    };
    try {
      if (offerId) {
        await updateOffer.mutateAsync({ optionId, id: offerId, body });
      } else {
        await createOffer.mutateAsync({ optionId, body });
        reset({
          supplier: "",
          branch: "",
          supplier_sku: "",
          availability: "unknown",
          lead_time_days: "",
          internal_notes: "",
        });
      }
      onSaved?.();
    } catch (err) {
      setFormError(apiErrorMessage(err, "Could not save the offer."));
    }
  }

  const suffix = offerId ? "-edit" : "";
  return (
    <form
      className="mt-3 space-y-3"
      noValidate
      onSubmit={handleSubmit(onSubmit)}
    >
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
        <div className="space-y-1">
          <Label htmlFor={`offer-supplier${suffix}`}>Supplier</Label>
          <select
            id={`offer-supplier${suffix}`}
            className={selectClass}
            {...register("supplier")}
          >
            <option value="">Choose a supplier</option>
            {(suppliersData?.results ?? []).map((s) => (
              <option key={s.id} value={s.id}>
                {s.name}
              </option>
            ))}
          </select>
          <FieldError message={errors.supplier?.message} />
        </div>
        <div className="space-y-1">
          <Label htmlFor={`offer-branch${suffix}`}>Branch (optional)</Label>
          <select
            id={`offer-branch${suffix}`}
            className={selectClass}
            {...register("branch")}
          >
            <option value="">No branch</option>
            {(branchesData?.results ?? []).map((b) => (
              <option key={b.id} value={b.id}>
                {b.name}
              </option>
            ))}
          </select>
        </div>
        <div className="space-y-1">
          <Label htmlFor={`offer-sku${suffix}`}>Supplier SKU (optional)</Label>
          <Input
            id={`offer-sku${suffix}`}
            maxLength={200}
            {...register("supplier_sku")}
          />
          <FieldError message={errors.supplier_sku?.message} />
        </div>
        <div className="space-y-1">
          <Label htmlFor={`offer-availability${suffix}`}>Availability</Label>
          <select
            id={`offer-availability${suffix}`}
            className={selectClass}
            {...register("availability")}
          >
            {availabilities.map((a) => (
              <option key={a} value={a}>
                {a.replaceAll("_", " ")}
              </option>
            ))}
          </select>
        </div>
        <div className="space-y-1">
          <Label htmlFor={`offer-lead${suffix}`}>
            Lead time (days, optional)
          </Label>
          <Input
            id={`offer-lead${suffix}`}
            inputMode="numeric"
            {...register("lead_time_days")}
          />
          <FieldError message={errors.lead_time_days?.message} />
        </div>
      </div>
      <div className="space-y-1">
        <Label htmlFor={`offer-notes${suffix}`}>
          Internal notes (optional)
        </Label>
        <textarea
          id={`offer-notes${suffix}`}
          className={textareaClass}
          rows={2}
          {...register("internal_notes")}
        />
      </div>
      {formError ? (
        <p role="alert" className="text-sm text-red-700">
          {formError}
        </p>
      ) : null}
      <Button type="submit" disabled={isSubmitting}>
        {offerId ? "Save offer" : "Create offer"}
      </Button>
    </form>
  );
}

function PriceForm({
  projectId,
  optionId,
  offerId,
  projectCurrency,
}: {
  projectId: string;
  optionId: string;
  offerId: string;
  projectCurrency?: string;
}) {
  const createPrice = useCreateOfferPrice(projectId);
  const [formError, setFormError] = useState<string | null>(null);
  const today = new Date().toISOString().slice(0, 10);
  const {
    register,
    handleSubmit,
    reset,
    formState: { errors, isSubmitting },
  } = useForm<OfferPriceValues>({
    resolver: zodResolver(offerPriceSchema),
    defaultValues: {
      amount: "",
      currency: projectCurrency ?? "",
      tax_basis: "inclusive",
      tax_rate: "",
      captured_on: today,
      valid_until: "",
      source: "manual",
      source_reference: "",
    },
  });

  async function onSubmit(values: OfferPriceValues) {
    setFormError(null);
    try {
      await createPrice.mutateAsync({
        optionId,
        offerId,
        body: {
          amount: values.amount,
          currency: values.currency,
          tax_basis: values.tax_basis ?? "inclusive",
          tax_rate: values.tax_rate ? values.tax_rate : null,
          captured_on: values.captured_on,
          valid_until: values.valid_until ? values.valid_until : null,
          source: values.source ?? "manual",
          source_reference: values.source_reference?.trim() || "",
        } as Parameters<typeof createPrice.mutateAsync>[0]["body"],
      });
      reset({
        amount: "",
        currency: projectCurrency ?? "",
        tax_basis: "inclusive",
        tax_rate: "",
        captured_on: today,
        valid_until: "",
        source: "manual",
        source_reference: "",
      });
    } catch (err) {
      setFormError(apiErrorMessage(err, "Could not add the price."));
    }
  }

  return (
    <form
      className="mt-3 space-y-3"
      noValidate
      onSubmit={handleSubmit(onSubmit)}
    >
      <h5 className="font-medium">Add a price</h5>
      <p className="text-sm text-neutral-600">
        Prices are append-only: adding a price never edits earlier prices.
      </p>
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
        <div className="space-y-1">
          <Label htmlFor={`price-amount-${offerId}`}>Amount</Label>
          <Input
            id={`price-amount-${offerId}`}
            inputMode="decimal"
            {...register("amount")}
          />
          <FieldError message={errors.amount?.message} />
        </div>
        <div className="space-y-1">
          <Label htmlFor={`price-currency-${offerId}`}>Currency</Label>
          <Input
            id={`price-currency-${offerId}`}
            maxLength={3}
            {...register("currency")}
          />
          <FieldError message={errors.currency?.message} />
        </div>
        <div className="space-y-1">
          <Label htmlFor={`price-basis-${offerId}`}>Tax basis</Label>
          <select
            id={`price-basis-${offerId}`}
            className={selectClass}
            {...register("tax_basis")}
          >
            {taxBases.map((b) => (
              <option key={b} value={b}>
                {taxBasisLabel(b)}
              </option>
            ))}
          </select>
        </div>
        <div className="space-y-1">
          <Label htmlFor={`price-rate-${offerId}`}>Tax rate % (optional)</Label>
          <Input
            id={`price-rate-${offerId}`}
            inputMode="decimal"
            {...register("tax_rate")}
          />
          <FieldError message={errors.tax_rate?.message} />
        </div>
        <div className="space-y-1">
          <Label htmlFor={`price-captured-${offerId}`}>Captured on</Label>
          <Input
            id={`price-captured-${offerId}`}
            type="date"
            {...register("captured_on")}
          />
          <FieldError message={errors.captured_on?.message} />
        </div>
        <div className="space-y-1">
          <Label htmlFor={`price-valid-${offerId}`}>
            Valid until (optional)
          </Label>
          <Input
            id={`price-valid-${offerId}`}
            type="date"
            {...register("valid_until")}
          />
          <FieldError message={errors.valid_until?.message} />
        </div>
        <div className="space-y-1">
          <Label htmlFor={`price-source-${offerId}`}>Source</Label>
          <select
            id={`price-source-${offerId}`}
            className={selectClass}
            {...register("source")}
          >
            {priceSources.map((s) => (
              <option key={s} value={s}>
                {s.replaceAll("_", " ")}
              </option>
            ))}
          </select>
        </div>
        <div className="space-y-1">
          <Label htmlFor={`price-ref-${offerId}`}>
            Source reference (optional)
          </Label>
          <Input
            id={`price-ref-${offerId}`}
            maxLength={200}
            {...register("source_reference")}
          />
          <FieldError message={errors.source_reference?.message} />
        </div>
      </div>
      {formError ? (
        <p role="alert" className="text-sm text-red-700">
          {formError}
        </p>
      ) : null}
      <Button type="submit" disabled={isSubmitting}>
        Add price
      </Button>
    </form>
  );
}

function OfferPrices({
  projectId,
  optionId,
  offer,
  canViewPrices,
  canWrite,
  projectCurrency,
}: {
  projectId: string;
  optionId: string;
  offer: Offer;
  canViewPrices: boolean;
  canWrite: boolean;
  projectCurrency?: string;
}) {
  // Never fetch price history without prices.view (backend would 403 anyway).
  const { data, isLoading, error } = useOfferPrices(
    projectId,
    optionId,
    offer.id,
    canViewPrices,
  );
  if (!canViewPrices) return null;
  const prices = data?.results ?? [];
  return (
    <div className="mt-3 border-t border-neutral-200 pt-3">
      <h4 className="font-medium">Price history</h4>
      {isLoading ? (
        <LoadingState label="Loading prices…" />
      ) : error ? (
        <ErrorState
          message={apiErrorMessage(error, "Could not load prices.")}
        />
      ) : prices.length === 0 ? (
        <p className="mt-1 text-sm text-neutral-600">
          No prices yet. <span className="font-medium">Unpriced</span>
        </p>
      ) : (
        <ul className="mt-2 space-y-1 text-sm">
          {prices.map((price, index) => (
            <li key={price.id}>
              <span className="font-medium">
                {formatDecimalString(price.amount, 4)} {price.currency} (
                {taxBasisLabel(price.tax_basis)})
              </span>{" "}
              · captured {price.captured_on} ·{" "}
              {String(price.source).replaceAll("_", " ")}
              {price.valid_until ? ` · valid until ${price.valid_until}` : ""}
              {price.source_reference ? ` · ${price.source_reference}` : ""}
              {index === 0 ? " · current" : ""}
              {projectCurrency && price.currency !== projectCurrency ? (
                <span className="ml-2 rounded bg-amber-100 px-2 py-0.5 text-xs font-medium text-amber-900">
                  Foreign currency
                </span>
              ) : null}
            </li>
          ))}
        </ul>
      )}
      {canWrite && !offer.archived_at ? (
        <PriceForm
          projectId={projectId}
          optionId={optionId}
          offerId={offer.id}
          projectCurrency={projectCurrency}
        />
      ) : null}
    </div>
  );
}

const transitionLabels: Record<string, { label: string; description: string }> =
  {
    shortlisted: {
      label: "Shortlist",
      description:
        "Shortlisting marks this alternative as a leading candidate. It stays visible in comparisons.",
    },
    rejected: {
      label: "Reject",
      description:
        "Rejecting hides this alternative from comparisons by default. You can restore it to candidate later.",
    },
    candidate: {
      label: "Restore to candidate",
      description:
        "This moves the alternative back to candidate so it can be shortlisted or rejected again.",
    },
  };

export function OptionDetail({
  projectId,
  optionId,
}: {
  projectId: string;
  optionId: string;
}) {
  const { data: project } = useProject(projectId);
  const membership = getMyMembership(project);
  const canRead = hasCapability(membership, "project.view");
  const canWrite = hasCapability(membership, "catalog.write");
  const canViewPrices = hasCapability(membership, "prices.view");
  const canUpload = hasCapability(membership, "media.upload");
  const {
    data: option,
    isLoading,
    error,
  } = useOption(projectId, optionId, canRead);
  const [showArchivedOffers, setShowArchivedOffers] = useState(false);
  const {
    data: offersData,
    isLoading: offersLoading,
    error: offersError,
  } = useOffers(
    projectId,
    optionId,
    { archived: showArchivedOffers || undefined, ordering: "created_at" },
    canRead,
  );
  const { assets: optionAssets } = useAssetsForTarget(
    projectId,
    "product_option",
    optionId,
    canRead,
  );
  const preferredId = option?.preferred_offer ?? null;
  const { assets: preferredAssets } = useAssetsForTarget(
    projectId,
    "offer",
    preferredId ?? "",
    canRead && Boolean(preferredId),
  );
  const changeStatus = useChangeOptionStatus(projectId);
  const archiveOption = useArchiveOption(projectId);
  const restoreOption = useRestoreOption(projectId);
  const setPreferred = useSetPreferredOffer(projectId);
  const archiveOffer = useArchiveOffer(projectId);
  const restoreOffer = useRestoreOffer(projectId);
  const [pendingTransition, setPendingTransition] = useState<string | null>(
    null,
  );
  const [reason, setReason] = useState("");
  const [confirmArchive, setConfirmArchive] = useState(false);
  const [confirmRestore, setConfirmRestore] = useState(false);
  const [offerToArchive, setOfferToArchive] = useState<Offer | null>(null);
  const [offerToRestore, setOfferToRestore] = useState<Offer | null>(null);
  const [editingOfferId, setEditingOfferId] = useState<string | null>(null);
  const [preferredSelection, setPreferredSelection] = useState("");
  const [actionError, setActionError] = useState<string | null>(null);

  if (!project) return <LoadingState label="Loading alternative…" />;
  if (isLoading) return <LoadingState label="Loading alternative…" />;
  if (error)
    return (
      <ErrorState
        message={apiErrorMessage(error, "Could not load this alternative.")}
      />
    );
  if (!option) return <ErrorState message="Alternative not found." />;

  const archived = Boolean(option.archived_at);
  const offers = offersData?.results ?? [];
  const activeOffers = offers.filter((o) => !o.archived_at);
  const allowed = (option.allowed_transitions ?? []).filter(
    (t) => t in transitionLabels,
  );
  const specs = asSpecifications(option.specifications);
  const projectCurrency = project.currency ?? undefined;

  async function runTransition() {
    if (!pendingTransition) return;
    setActionError(null);
    try {
      await changeStatus.mutateAsync({
        id: option!.id,
        body: {
          to: pendingTransition as ProductOption["status"],
          reason: reason.trim(),
        },
      });
      setPendingTransition(null);
      setReason("");
    } catch (err) {
      setPendingTransition(null);
      setActionError(
        apiErrorMessage(err, "Could not change the alternative status."),
      );
    }
  }

  return (
    <div className="space-y-4">
      <h2 className="text-xl font-semibold">{option.name}</h2>
      {canWrite && !archived ? (
        <p>
          <Link
            className="underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-neutral-900"
            href={`/projects/${projectId}/visits?option=${optionId}`}
          >
            Log a visit
          </Link>
        </p>
      ) : null}
      <Card>
        <dl className="space-y-1 text-sm">
          <div>
            <dt className="font-medium">Status</dt>
            <dd>
              {String(option.status).replaceAll("_", " ")}
              {archived ? " · archived" : ""}
              {option.is_draft ? " · draft" : ""}
            </dd>
          </div>
          {option.rejection_reason ? (
            <div>
              <dt className="font-medium">Rejection reason</dt>
              <dd>{option.rejection_reason}</dd>
            </div>
          ) : null}
          {option.manufacturer ? (
            <div>
              <dt className="font-medium">Manufacturer</dt>
              <dd>{option.manufacturer}</dd>
            </div>
          ) : null}
          {option.model_number ? (
            <div>
              <dt className="font-medium">Model number</dt>
              <dd>{option.model_number}</dd>
            </div>
          ) : null}
          {option.sku ? (
            <div>
              <dt className="font-medium">SKU</dt>
              <dd>{option.sku}</dd>
            </div>
          ) : null}
          {option.barcode ? (
            <div>
              <dt className="font-medium">Barcode</dt>
              <dd>{option.barcode}</dd>
            </div>
          ) : null}
          {option.description ? (
            <div>
              <dt className="font-medium">Description</dt>
              <dd>{option.description}</dd>
            </div>
          ) : null}
          {option.product_url ? (
            <div>
              <dt className="font-medium">Product URL</dt>
              <dd>
                <ProductUrlLink url={option.product_url} />
              </dd>
            </div>
          ) : null}
          {option.width || option.height || option.depth ? (
            <div>
              <dt className="font-medium">Dimensions</dt>
              <dd>
                {option.width
                  ? `W ${formatDecimalString(option.width, 3)}`
                  : ""}
                {option.height
                  ? ` H ${formatDecimalString(option.height, 3)}`
                  : ""}
                {option.depth
                  ? ` D ${formatDecimalString(option.depth, 3)}`
                  : ""}{" "}
                {option.dimension_unit}
              </dd>
            </div>
          ) : null}
          {option.internal_notes ? (
            <div>
              <dt className="font-medium">Internal notes</dt>
              <dd>{option.internal_notes}</dd>
            </div>
          ) : null}
        </dl>

        {specs.length > 0 ? (
          <div className="mt-3">
            <h3 className="font-medium">Specifications</h3>
            <ul className="mt-1 space-y-1 text-sm">
              {specs.map((s, i) => (
                <li key={i}>
                  {s.name}: {s.value}
                  {s.unit ? ` ${s.unit}` : ""}
                </li>
              ))}
            </ul>
          </div>
        ) : null}

        {canWrite && !archived && allowed.length > 0 ? (
          <div className="mt-4 space-y-3">
            <div className="space-y-1">
              <Label htmlFor="option-status-reason">Reason (optional)</Label>
              <Input
                id="option-status-reason"
                maxLength={500}
                value={reason}
                onChange={(e) => setReason(e.target.value)}
              />
            </div>
            <div className="flex flex-wrap gap-2">
              {allowed.map((to) => (
                <Button
                  key={to}
                  variant="outline"
                  onClick={() => setPendingTransition(to)}
                >
                  {transitionLabels[to].label}
                </Button>
              ))}
            </div>
          </div>
        ) : null}

        {canWrite ? (
          <div className="mt-4 flex flex-wrap gap-2">
            {archived ? (
              <Button variant="outline" onClick={() => setConfirmRestore(true)}>
                Restore alternative
              </Button>
            ) : (
              <Button variant="outline" onClick={() => setConfirmArchive(true)}>
                Archive alternative
              </Button>
            )}
          </div>
        ) : null}
        {actionError ? (
          <p role="alert" className="mt-2 text-sm text-red-700">
            {actionError}
          </p>
        ) : null}
      </Card>

      <div className="space-y-3">
        <h3 className="font-semibold">Photos and files</h3>
        <PhotoGallery
          projectId={projectId}
          assets={optionAssets}
          canUpload={canUpload}
          canCatalog={canWrite}
          emptyMessage="No files linked to this alternative yet."
        />
        {canUpload && canWrite && !archived ? (
          <AssetUploader
            projectId={projectId}
            linkType="product_option"
            linkId={optionId}
          />
        ) : null}
        {preferredId ? (
          <div className="space-y-2">
            <h4 className="font-medium">Preferred offer files</h4>
            <PhotoGallery
              projectId={projectId}
              assets={preferredAssets}
              canUpload={canUpload}
              canCatalog={canWrite}
              emptyMessage="No files linked to the preferred offer yet."
            />
            {canUpload && canWrite && !archived ? (
              <AssetUploader
                projectId={projectId}
                linkType="offer"
                linkId={preferredId}
              />
            ) : null}
          </div>
        ) : null}
      </div>

      <CommentThread projectId={projectId} optionId={optionId} />

      <section aria-labelledby="offers-heading" className="space-y-3">
        <h3 id="offers-heading" className="font-semibold">
          Offers
        </h3>
        <label className="flex min-h-11 items-center gap-2 text-sm">
          <input
            type="checkbox"
            checked={showArchivedOffers}
            onChange={(e) => setShowArchivedOffers(e.target.checked)}
          />{" "}
          Show archived offers
        </label>
        {offersLoading ? (
          <LoadingState label="Loading offers…" />
        ) : offersError ? (
          <ErrorState
            message={apiErrorMessage(offersError, "Could not load offers.")}
          />
        ) : offers.length === 0 ? (
          <EmptyState message="No offers yet for this alternative." />
        ) : (
          <ul className="space-y-3">
            {offers.map((offer) => {
              const isPreferred = preferredId === offer.id;
              return (
                <li key={offer.id}>
                  <Card>
                    <p className="font-medium">
                      {offer.supplier_summary?.name ?? "Supplier"}
                      {offer.branch_summary
                        ? ` — ${offer.branch_summary.name}`
                        : ""}
                      {isPreferred ? (
                        <span className="ml-2 rounded bg-neutral-900 px-2 py-0.5 text-xs font-medium text-white">
                          Preferred
                        </span>
                      ) : null}
                      {offer.archived_at ? (
                        <span className="ml-2 rounded bg-neutral-200 px-2 py-0.5 text-xs font-medium">
                          Archived
                        </span>
                      ) : null}
                    </p>
                    <p className="mt-1 text-sm text-neutral-600">
                      {String(offer.availability ?? "unknown").replaceAll(
                        "_",
                        " ",
                      )}
                      {offer.lead_time_days !== null &&
                      offer.lead_time_days !== undefined
                        ? ` · lead time ${offer.lead_time_days} days`
                        : ""}
                      {offer.supplier_sku ? ` · SKU ${offer.supplier_sku}` : ""}
                    </p>
                    {offer.internal_notes ? (
                      <p className="mt-1 text-sm">{offer.internal_notes}</p>
                    ) : null}
                    {canWrite && !archived ? (
                      <div className="mt-3 flex flex-wrap gap-2">
                        <Button
                          variant="outline"
                          onClick={() =>
                            setEditingOfferId(
                              editingOfferId === offer.id ? null : offer.id,
                            )
                          }
                        >
                          Edit offer
                        </Button>
                        {offer.archived_at ? (
                          <Button
                            variant="outline"
                            onClick={() => setOfferToRestore(offer)}
                          >
                            Restore offer
                          </Button>
                        ) : isPreferred ? null : (
                          <Button
                            variant="outline"
                            onClick={() => setOfferToArchive(offer)}
                          >
                            Archive offer
                          </Button>
                        )}
                      </div>
                    ) : null}
                    {editingOfferId === offer.id ? (
                      <OfferForm
                        projectId={projectId}
                        optionId={optionId}
                        offerId={offer.id}
                        initial={{
                          supplier: offer.supplier,
                          branch: offer.branch ?? "",
                          supplier_sku: offer.supplier_sku ?? "",
                          availability: offer.availability ?? "unknown",
                          lead_time_days:
                            offer.lead_time_days != null
                              ? String(offer.lead_time_days)
                              : "",
                          internal_notes: offer.internal_notes ?? "",
                        }}
                        onSaved={() => setEditingOfferId(null)}
                      />
                    ) : null}
                    <OfferPrices
                      projectId={projectId}
                      optionId={optionId}
                      offer={offer}
                      canViewPrices={canViewPrices}
                      canWrite={canWrite}
                      projectCurrency={projectCurrency}
                    />
                  </Card>
                </li>
              );
            })}
          </ul>
        )}

        {canWrite && activeOffers.length > 0 && !archived ? (
          <Card>
            <h4 className="font-semibold">Preferred offer</h4>
            <div className="mt-3 grid grid-cols-1 gap-3 sm:grid-cols-2">
              <div className="space-y-1">
                <Label htmlFor="preferred-offer-select">Preferred offer</Label>
                <select
                  id="preferred-offer-select"
                  className={selectClass}
                  value={preferredSelection || preferredId || ""}
                  onChange={(e) => setPreferredSelection(e.target.value)}
                >
                  <option value="">Choose an offer</option>
                  {activeOffers.map((o) => (
                    <option key={o.id} value={o.id}>
                      {o.supplier_summary?.name ?? "Supplier"}
                      {o.branch_summary ? ` — ${o.branch_summary.name}` : ""}
                    </option>
                  ))}
                </select>
              </div>
            </div>
            <div className="mt-3">
              <Button
                variant="outline"
                disabled={
                  !(preferredSelection || preferredId) ||
                  (preferredSelection || preferredId) === preferredId
                }
                onClick={async () => {
                  setActionError(null);
                  try {
                    await setPreferred.mutateAsync({
                      id: option.id,
                      offer: preferredSelection || preferredId || "",
                    });
                    setPreferredSelection("");
                  } catch (err) {
                    setActionError(
                      apiErrorMessage(
                        err,
                        "Could not set the preferred offer.",
                      ),
                    );
                  }
                }}
              >
                Set preferred offer
              </Button>
            </div>
          </Card>
        ) : null}

        {canWrite && !archived ? (
          <Card>
            <h4 className="font-semibold">Add an offer</h4>
            <OfferForm projectId={projectId} optionId={optionId} />
          </Card>
        ) : null}
      </section>

      {canWrite && !archived ? (
        <Card>
          <h3 className="font-semibold">Edit alternative</h3>
          <OptionForm projectId={projectId} initial={option} />
        </Card>
      ) : null}

      <ConfirmDialog
        open={pendingTransition !== null}
        title={
          pendingTransition
            ? `${transitionLabels[pendingTransition].label} this alternative?`
            : ""
        }
        description={
          pendingTransition
            ? `${transitionLabels[pendingTransition].description}${reason.trim() ? ` Reason: ${reason.trim()}` : ""}`
            : ""
        }
        confirmLabel={
          pendingTransition
            ? transitionLabels[pendingTransition].label
            : "Confirm"
        }
        pending={changeStatus.isPending}
        onCancel={() => setPendingTransition(null)}
        onConfirm={() => void runTransition()}
      />
      <ConfirmDialog
        open={confirmArchive}
        title="Archive this alternative?"
        description="Archiving hides this alternative. You can restore it later; its offers and prices are kept."
        confirmLabel="Archive alternative"
        pending={archiveOption.isPending}
        onCancel={() => setConfirmArchive(false)}
        onConfirm={async () => {
          setActionError(null);
          try {
            await archiveOption.mutateAsync(option.id);
            setConfirmArchive(false);
          } catch (err) {
            setConfirmArchive(false);
            setActionError(
              apiErrorMessage(err, "Could not archive the option."),
            );
          }
        }}
      />
      <ConfirmDialog
        open={confirmRestore}
        title="Restore this alternative?"
        description="Restoring makes this option available again."
        confirmLabel="Restore alternative"
        pending={restoreOption.isPending}
        onCancel={() => setConfirmRestore(false)}
        onConfirm={async () => {
          setActionError(null);
          try {
            await restoreOption.mutateAsync(option.id);
            setConfirmRestore(false);
          } catch (err) {
            setConfirmRestore(false);
            setActionError(
              apiErrorMessage(err, "Could not restore the option."),
            );
          }
        }}
      />
      <ConfirmDialog
        open={offerToArchive !== null}
        title="Archive this offer?"
        description="Archiving hides this offer. The preferred offer cannot be archived — choose another preferred offer first."
        confirmLabel="Archive offer"
        pending={archiveOffer.isPending}
        onCancel={() => setOfferToArchive(null)}
        onConfirm={async () => {
          if (!offerToArchive) return;
          setActionError(null);
          try {
            await archiveOffer.mutateAsync({ optionId, id: offerToArchive.id });
            setOfferToArchive(null);
          } catch (err) {
            setOfferToArchive(null);
            setActionError(
              apiErrorMessage(err, "Could not archive the offer."),
            );
          }
        }}
      />
      <ConfirmDialog
        open={offerToRestore !== null}
        title="Restore this offer?"
        description="Restoring makes this offer available again."
        confirmLabel="Restore offer"
        pending={restoreOffer.isPending}
        onCancel={() => setOfferToRestore(null)}
        onConfirm={async () => {
          if (!offerToRestore) return;
          setActionError(null);
          try {
            await restoreOffer.mutateAsync({ optionId, id: offerToRestore.id });
            setOfferToRestore(null);
          } catch (err) {
            setOfferToRestore(null);
            setActionError(
              apiErrorMessage(err, "Could not restore the offer."),
            );
          }
        }}
      />
    </div>
  );
}
