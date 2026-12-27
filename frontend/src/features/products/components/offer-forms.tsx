"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { useState } from "react";
import { useForm, useWatch } from "react-hook-form";

import { FormFooter, useSubmit } from "@/components/form-submit";
import { Field } from "@/components/ui/field";
import { FormDetails } from "@/components/ui/form-details";
import { Input } from "@/components/ui/input";
import { Select } from "@/components/ui/select";
import { Textarea } from "@/components/ui/textarea";
import type { ProjectDetail } from "@/features/projects";
import { useBranches, useSuppliers } from "@/features/suppliers";
import { todayIso } from "@/lib/dates";

import type { Offer } from "../api";
import { useCreateOffer, useCreateOfferPrice, useUpdateOffer } from "../hooks";
import { AVAILABILITY_LABELS, PRICE_SOURCE_LABELS, taxBasisLabel } from "../labels";
import {
  availabilities,
  newOfferSchema,
  offerPriceSchema,
  priceSources,
  taxBases,
  type NewOfferValues,
  type OfferPriceValues,
} from "../schemas";

/** Links a store to a product, with its price when adding; or edits the link. */
export function OfferForm({
  project,
  optionId,
  offer,
  onDone,
}: {
  project: ProjectDetail;
  optionId: string;
  offer?: Offer;
  onDone: () => void;
}) {
  const createOffer = useCreateOffer(project.id);
  const updateOffer = useUpdateOffer(project.id);
  const createPrice = useCreateOfferPrice(project.id);
  const { error, submit } = useSubmit("Could not save the store.");
  // The store can be saved while its price fails; a retry must not add it twice.
  const [savedId, setSavedId] = useState(offer?.id ?? null);
  const { data: stores } = useSuppliers(project.id, { ordering: "name", limit: 200 });
  const {
    register,
    handleSubmit,
    control,
    setValue,
    formState: { errors, isSubmitting },
  } = useForm<NewOfferValues>({
    resolver: zodResolver(newOfferSchema),
    defaultValues: {
      supplier: offer?.supplier ?? "",
      branch: offer?.branch ?? "",
      supplier_sku: offer?.supplier_sku ?? "",
      availability: offer?.availability ?? "unknown",
      lead_time_days: offer?.lead_time_days != null ? String(offer.lead_time_days) : "",
      internal_notes: offer?.internal_notes ?? "",
      amount: "",
    },
  });
  const storeId = useWatch({ control, name: "supplier" });
  const { data: branches } = useBranches(project.id, storeId ?? "", {}, Boolean(storeId));
  // An edited offer may point to a store that was archived since.
  const storeOptions = [...(stores?.results ?? [])];
  if (offer && !storeOptions.some((store) => store.id === offer.supplier))
    storeOptions.unshift({
      id: offer.supplier,
      name: offer.supplier_summary?.name ?? "Current store",
    } as (typeof storeOptions)[number]);

  const save = (values: NewOfferValues) =>
    submit(async () => {
      const body = {
        supplier: values.supplier,
        branch: values.branch || null,
        supplier_sku: values.supplier_sku?.trim() || "",
        availability: values.availability ?? "unknown",
        lead_time_days: values.lead_time_days ? Number(values.lead_time_days) : null,
        internal_notes: values.internal_notes?.trim() || "",
      };
      const { id } = savedId
        ? await updateOffer.mutateAsync({ optionId, id: savedId, body })
        : await createOffer.mutateAsync({ optionId, body });
      setSavedId(id);
      if (values.amount)
        await createPrice.mutateAsync({
          optionId,
          offerId: id,
          body: {
            amount: values.amount,
            currency: project.currency ?? "",
            tax_basis: project.price_basis ?? "inclusive",
            captured_on: todayIso(),
            source: "manual",
          },
        });
      onDone();
    });

  const supplierField = register("supplier");
  return (
    <form className="space-y-4" noValidate onSubmit={handleSubmit(save)}>
      <Field id="offer-supplier" label="Store" error={errors.supplier?.message}>
        <Select
          {...supplierField}
          onChange={(event) => {
            void supplierField.onChange(event);
            setValue("branch", "");
          }}
        >
          <option value="">Choose a store</option>
          {storeOptions.map((store) => (
            <option key={store.id} value={store.id}>
              {store.name}
            </option>
          ))}
        </Select>
      </Field>
      {(branches?.results ?? []).length > 0 ? (
        <Field id="offer-branch" label="Branch (optional)">
          <Select {...register("branch")}>
            <option value="">Any branch</option>
            {branches?.results.map((branch) => (
              <option key={branch.id} value={branch.id}>
                {branch.name}
              </option>
            ))}
          </Select>
        </Field>
      ) : null}
      {offer ? null : (
        <Field
          id="offer-amount"
          label={`Price per unit (${project.currency}, ${taxBasisLabel(project.price_basis)}, optional)`}
          error={errors.amount?.message}
        >
          <Input inputMode="decimal" {...register("amount")} />
        </Field>
      )}
      <FormDetails
        summary="Availability, code and notes"
        open={Boolean(offer || errors.lead_time_days || errors.supplier_sku)}
      >
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
          <Field id="offer-availability" label="Availability">
            <Select {...register("availability")}>
              {availabilities.map((value) => (
                <option key={value} value={value}>
                  {AVAILABILITY_LABELS[value]}
                </option>
              ))}
            </Select>
          </Field>
          <Field
            id="offer-lead"
            label="Delivery time in days"
            error={errors.lead_time_days?.message}
          >
            <Input inputMode="numeric" {...register("lead_time_days")} />
          </Field>
        </div>
        <Field
          id="offer-sku"
          label="Code at this store"
          error={errors.supplier_sku?.message}
        >
          <Input maxLength={200} {...register("supplier_sku")} />
        </Field>
        <Field
          id="offer-notes"
          label="Private notes"
          hint="Builders and viewers never see these."
        >
          <Textarea rows={2} {...register("internal_notes")} />
        </Field>
      </FormDetails>
      <FormFooter
        error={error}
        label={offer ? "Save changes" : "Add store"}
        pending={isSubmitting}
      />
    </form>
  );
}

/** Prices are never edited: a new one is added and becomes the current price. */
export function PriceForm({
  project,
  optionId,
  offerId,
  onDone,
}: {
  project: ProjectDetail;
  optionId: string;
  offerId: string;
  onDone: () => void;
}) {
  const createPrice = useCreateOfferPrice(project.id);
  const { error, submit } = useSubmit("Could not add the price.");
  const {
    register,
    handleSubmit,
    formState: { errors, isSubmitting },
  } = useForm<OfferPriceValues>({
    resolver: zodResolver(offerPriceSchema),
    defaultValues: {
      amount: "",
      currency: project.currency ?? "",
      tax_basis: project.price_basis ?? "inclusive",
      tax_rate: "",
      captured_on: todayIso(),
      valid_until: "",
      source: "manual",
      source_reference: "",
    },
  });

  const save = (values: OfferPriceValues) =>
    submit(async () => {
      await createPrice.mutateAsync({
        optionId,
        offerId,
        body: {
          amount: values.amount,
          currency: values.currency,
          tax_basis: values.tax_basis ?? "inclusive",
          tax_rate: values.tax_rate || null,
          captured_on: values.captured_on,
          valid_until: values.valid_until || null,
          source: values.source ?? "manual",
          source_reference: values.source_reference?.trim() || "",
        },
      });
      onDone();
    });

  return (
    <form className="space-y-4" noValidate onSubmit={handleSubmit(save)}>
      <Field id="price-amount" label="Price per unit" error={errors.amount?.message}>
        <Input inputMode="decimal" {...register("amount")} />
      </Field>
      <div className="grid grid-cols-2 gap-4">
        <Field id="price-currency" label="Currency" error={errors.currency?.message}>
          <Input maxLength={3} {...register("currency")} />
        </Field>
        <Field id="price-basis" label="Tax">
          <Select {...register("tax_basis")}>
            {taxBases.map((basis) => (
              <option key={basis} value={basis}>
                {taxBasisLabel(basis)}
              </option>
            ))}
          </Select>
        </Field>
      </div>
      <FormDetails
        summary="Date, source and tax rate"
        open={Boolean(
          errors.captured_on || errors.valid_until || errors.tax_rate || errors.source_reference,
        )}
      >
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
          <Field id="price-captured" label="Seen on" error={errors.captured_on?.message}>
            <Input type="date" {...register("captured_on")} />
          </Field>
          <Field
            id="price-valid"
            label="Valid until (optional)"
            error={errors.valid_until?.message}
          >
            <Input type="date" {...register("valid_until")} />
          </Field>
          <Field id="price-source" label="Where it came from">
            <Select {...register("source")}>
              {priceSources.map((source) => (
                <option key={source} value={source}>
                  {PRICE_SOURCE_LABELS[source]}
                </option>
              ))}
            </Select>
          </Field>
          <Field
            id="price-reference"
            label="Quote number or link (optional)"
            error={errors.source_reference?.message}
          >
            <Input maxLength={200} {...register("source_reference")} />
          </Field>
          <Field
            id="price-rate"
            label="Tax rate in % (optional)"
            error={errors.tax_rate?.message}
          >
            <Input inputMode="decimal" {...register("tax_rate")} />
          </Field>
        </div>
      </FormDetails>
      <FormFooter error={error} label="Add price" pending={isSubmitting} />
    </form>
  );
}
