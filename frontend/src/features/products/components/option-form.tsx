"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { Trash2 } from "lucide-react";
import { useState } from "react";
import {
  useFieldArray,
  useForm,
  type Control,
  type FieldErrors,
  type FieldPath,
} from "react-hook-form";

import { FormFooter, useSubmit } from "@/components/form-submit";
import { Button } from "@/components/ui/button";
import { Field } from "@/components/ui/field";
import { FormDetails } from "@/components/ui/form-details";
import { Input } from "@/components/ui/input";
import { Select } from "@/components/ui/select";
import { Textarea } from "@/components/ui/textarea";
import { ImportFromUrlPanel } from "@/features/imports";
import { FillFromPhoto } from "@/features/ocr";

import { getOption, type ProductOption } from "../api";
import { useCreateOption, useUpdateOption } from "../hooks";
import { asSpecifications } from "../labels";
import {
  dimensionUnits,
  optionSchema,
  type OptionValues,
  type SpecificationEntry,
} from "../schemas";

const TEXT_FIELDS = [
  "description",
  "manufacturer",
  "model_number",
  "sku",
  "barcode",
  "range_name",
  "variant",
  "style",
  "colour",
  "colour_code",
  "finish",
  "material",
  "warranty_info",
  "certifications",
  "product_url",
  "installation_notes",
  "technical_notes",
  "internal_notes",
] as const;
type TextField = (typeof TEXT_FIELDS)[number];

const LOOKS: TextField[] = [
  "sku",
  "barcode",
  "range_name",
  "variant",
  "style",
  "colour",
  "colour_code",
  "finish",
  "material",
];
const NOTES: TextField[] = [
  "description",
  "installation_notes",
  "technical_notes",
  "warranty_info",
  "certifications",
  "internal_notes",
];

const LABELS: Record<TextField, string> = {
  description: "Description",
  manufacturer: "Manufacturer",
  model_number: "Model number",
  sku: "Article code (SKU)",
  barcode: "Barcode",
  range_name: "Range",
  variant: "Variant",
  style: "Style",
  colour: "Colour",
  colour_code: "Colour code",
  finish: "Finish",
  material: "Material",
  warranty_info: "Warranty",
  certifications: "Certifications",
  product_url: "Web page",
  installation_notes: "Installation notes",
  technical_notes: "Technical notes",
  internal_notes: "Private notes",
};

export function SpecificationsEditor({
  control,
  errors,
}: {
  control: Control<OptionValues>;
  errors: FieldErrors<OptionValues>;
}) {
  const { fields, append, remove } = useFieldArray({ control, name: "specifications" });
  const listError =
    errors.specifications?.message ?? errors.specifications?.root?.message;
  return (
    <fieldset className="space-y-3">
      <legend className="text-secondary font-medium text-ink">Specifications</legend>
      {fields.map((field, index) => {
        const problems = errors.specifications?.[index];
        const part = (key: "name" | "value" | "unit", label: string) => (
          <Field
            id={`spec-${key}-${index}`}
            label={`${label} ${index + 1}`}
            error={problems?.[key]?.message}
          >
            <Input
              maxLength={200}
              {...control.register(`specifications.${index}.${key}`)}
            />
          </Field>
        );
        return (
          <div key={field.id} className="space-y-3 rounded-card border border-line p-3">
            <div className="flex items-end gap-2">
              <div className="min-w-0 flex-1">{part("name", "Specification")}</div>
              <Button
                variant="ghost"
                iconOnly
                aria-label={`Remove specification ${index + 1}`}
                onClick={() => remove(index)}
              >
                <Trash2 aria-hidden="true" className="h-5 w-5" strokeWidth={1.75} />
              </Button>
            </div>
            <div className="grid grid-cols-2 gap-3">
              {part("value", "Value")}
              {part("unit", "Unit")}
            </div>
          </div>
        );
      })}
      {listError ? (
        <p className="text-secondary font-medium text-danger">{listError}</p>
      ) : null}
      <Button
        variant="secondary"
        disabled={fields.length >= 50}
        onClick={() => append({ name: "", value: "" })}
      >
        Add specification
      </Button>
    </fieldset>
  );
}

function valuesFrom(option?: ProductOption): OptionValues {
  const values: OptionValues = {
    name: option?.name ?? "",
    width: option?.width ?? "",
    height: option?.height ?? "",
    depth: option?.depth ?? "",
    dimension_unit: option?.dimension_unit ?? "mm",
    specifications: asSpecifications(option?.specifications),
  };
  for (const field of TEXT_FIELDS) values[field] = option?.[field] ?? "";
  return values;
}

function bodyFrom(values: OptionValues) {
  const body = {
    name: values.name.trim(),
    width: values.width || null,
    height: values.height || null,
    depth: values.depth || null,
    dimension_unit: values.dimension_unit ?? "mm",
    specifications: (values.specifications ?? []).map((entry) => ({
      name: entry.name.trim(),
      value: entry.value.trim(),
      ...(entry.unit?.trim() ? { unit: entry.unit.trim() } : {}),
    })) as SpecificationEntry[],
  };
  const text = Object.fromEntries(
    TEXT_FIELDS.map((field) => [field, values[field]?.trim() || ""]),
  ) as Record<TextField, string>;
  return { ...body, ...text };
}

/** Adds an alternative to an item, or edits an existing one. */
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
  const createOption = useCreateOption(projectId);
  const updateOption = useUpdateOption(projectId);
  // The version these fields came from; the product may refresh behind the form.
  const [version, setVersion] = useState(initial?.updated_at);
  const {
    register,
    handleSubmit,
    control,
    reset,
    setValue,
    formState: { errors, isSubmitting },
  } = useForm<OptionValues>({
    resolver: zodResolver(optionSchema),
    defaultValues: valuesFrom(initial),
  });

  const { error, submit, conflict } = useSubmit(
    "Could not save the alternative.",
    async () => {
      if (!initial) return;
      const latest = await getOption(projectId, initial.id);
      reset(valuesFrom(latest));
      setVersion(latest.updated_at);
    },
  );

  const save = (values: OptionValues) =>
    submit(async (overwrite) => {
      const body = bodyFrom(values);
      // The item is only set when adding: moving a draft product to an item
      // has its own step, so an edit leaves it alone.
      const saved = initial
        ? await updateOption.mutateAsync({
            id: initial.id,
            body,
            version: overwrite ? undefined : version,
          })
        : await createOption.mutateAsync({
            ...body,
            requirement: requirementId ?? null,
            is_draft: false,
          });
      onSaved?.(saved);
    });

  const has = (names: FieldPath<OptionValues>[]) => names.some((name) => name in errors);
  const input = (name: TextField, maxLength = 200) => (
    <Field
      key={name}
      id={`option-${name}`}
      label={LABELS[name]}
      error={errors[name]?.message}
    >
      <Input maxLength={maxLength} {...register(name)} />
    </Field>
  );

  return (
    <div className="space-y-4">
      <FillFromPhoto
        projectId={projectId}
        target="product"
        kinds={["name", "model_number", "sku", "barcode", "size"]}
        hint="Take a photo of the label."
        onUse={({ values }) => {
          for (const [field, value] of Object.entries(values)) {
            setValue(field as keyof OptionValues, value, {
              shouldDirty: true,
              shouldValidate: true,
            });
          }
        }}
      />
      <ImportFromUrlPanel
        projectId={projectId}
        onUseSuggestion={(field, value) =>
          setValue(field, value, { shouldDirty: true, shouldValidate: true })
        }
      />
      <form className="space-y-4" noValidate onSubmit={handleSubmit(save)}>
        <Field id="option-name" label="Name" error={errors.name?.message}>
          <Input maxLength={200} {...register("name")} />
        </Field>
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
          {input("manufacturer")}
          {input("model_number")}
        </div>
        {input("product_url", 500)}
        <FormDetails
          summary="Size and specifications"
          open={has(["width", "height", "depth", "specifications"])}
        >
          <div className="grid grid-cols-2 gap-4 sm:grid-cols-4">
            {(["width", "height", "depth"] as const).map((name) => (
              <Field
                key={name}
                id={`option-${name}`}
                label={name.charAt(0).toUpperCase() + name.slice(1)}
                error={errors[name]?.message}
              >
                <Input inputMode="decimal" {...register(name)} />
              </Field>
            ))}
            <Field id="option-dimension_unit" label="Unit">
              <Select {...register("dimension_unit")}>
                {dimensionUnits.map((unit) => (
                  <option key={unit} value={unit}>
                    {unit}
                  </option>
                ))}
              </Select>
            </Field>
          </div>
          <SpecificationsEditor control={control} errors={errors} />
        </FormDetails>
        <FormDetails summary="Codes, colour and material" open={has(LOOKS)}>
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
            {LOOKS.map((name) => input(name, name === "barcode" ? 64 : 200))}
          </div>
        </FormDetails>
        <FormDetails summary="Description and notes" open={has(NOTES)}>
          {NOTES.map((name) => (
            <Field
              key={name}
              id={`option-${name}`}
              label={LABELS[name]}
              hint={
                name === "internal_notes"
                  ? "Builders and viewers never see these."
                  : undefined
              }
              error={errors[name]?.message}
            >
              <Textarea rows={2} {...register(name)} />
            </Field>
          ))}
        </FormDetails>
        <FormFooter
          error={error}
          conflict={conflict}
          label={initial ? "Save changes" : "Add alternative"}
          pending={isSubmitting}
        />
      </form>
    </div>
  );
}
