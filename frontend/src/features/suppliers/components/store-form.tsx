"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { useForm } from "react-hook-form";

import { FormFooter, useSubmit } from "@/components/form-submit";
import { Field } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { Select } from "@/components/ui/select";
import { Sheet } from "@/components/ui/sheet";
import { Textarea } from "@/components/ui/textarea";
import { FillFromPhoto } from "@/features/ocr";

import type { Supplier, SupplierBranch } from "../api";
import {
  useCreateBranch,
  useCreateSupplier,
  useUpdateBranch,
  useUpdateSupplier,
} from "../hooks";
import {
  branchSchema,
  storeTypeLabel,
  supplierSchema,
  supplierTypes,
  type BranchValues,
  type SupplierValues,
} from "../schemas";

function StoreForm({
  projectId,
  store,
  onSaved,
}: {
  projectId: string;
  store?: Supplier;
  onSaved: (saved: Supplier) => void;
}) {
  const createStore = useCreateSupplier(projectId);
  const updateStore = useUpdateSupplier(projectId);
  const { error, submit } = useSubmit("Could not save the store.");
  const {
    register,
    handleSubmit,
    setValue,
    formState: { errors, isSubmitting },
  } = useForm<SupplierValues>({
    resolver: zodResolver(supplierSchema),
    defaultValues: {
      name: store?.name ?? "",
      supplier_type: store?.supplier_type ?? "retailer",
      website: store?.website ?? "",
      phone: store?.phone ?? "",
      email: store?.email ?? "",
      internal_notes: store?.internal_notes ?? "",
    },
  });

  const save = (values: SupplierValues) =>
    submit(async () => {
      const body = {
        name: values.name.trim(),
        supplier_type: values.supplier_type,
        website: values.website?.trim() || "",
        phone: values.phone?.trim() || "",
        email: values.email?.trim() || "",
        internal_notes: values.internal_notes?.trim() || "",
      };
      onSaved(
        store
          ? await updateStore.mutateAsync({ id: store.id, body })
          : await createStore.mutateAsync(body),
      );
    });

  return (
    <form className="space-y-4" noValidate onSubmit={handleSubmit(save)}>
      <FillFromPhoto
        projectId={projectId}
        target="store"
        kinds={["name", "phone", "email", "website"]}
        hint="Take a photo of a business card."
        onUse={({ values }) => {
          for (const [field, value] of Object.entries(values)) {
            setValue(field as keyof SupplierValues, value, {
              shouldDirty: true,
              shouldValidate: true,
            });
          }
        }}
      />
      <Field id="store-name" label="Store name" error={errors.name?.message}>
        <Input maxLength={200} {...register("name")} />
      </Field>
      <Field id="store-type" label="Type of store">
        <Select {...register("supplier_type")}>
          {supplierTypes.map((type) => (
            <option key={type} value={type}>
              {storeTypeLabel(type)}
            </option>
          ))}
        </Select>
      </Field>
      <Field
        id="store-website"
        label="Website (optional)"
        error={errors.website?.message}
      >
        <Input type="url" maxLength={500} {...register("website")} />
      </Field>
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
        <Field id="store-phone" label="Phone (optional)" error={errors.phone?.message}>
          <Input type="tel" maxLength={40} {...register("phone")} />
        </Field>
        <Field id="store-email" label="Email (optional)" error={errors.email?.message}>
          <Input type="email" maxLength={254} {...register("email")} />
        </Field>
      </div>
      <Field
        id="store-notes"
        label="Notes (optional)"
        hint="Only your household and editors see these."
      >
        <Textarea rows={3} {...register("internal_notes")} />
      </Field>
      <FormFooter
        error={error}
        label={store ? "Save store" : "Add store"}
        pending={isSubmitting}
      />
    </form>
  );
}

/** Add a store, or edit the given one. */
export function StoreSheet({
  projectId,
  store,
  open,
  onOpenChange,
  onSaved,
  onCloseAutoFocus,
}: {
  projectId: string;
  store?: Supplier;
  open: boolean;
  onOpenChange: (open: boolean) => void;
  onSaved?: (supplier: Supplier) => void;
  onCloseAutoFocus?: (event: Event) => void;
}) {
  return (
    <Sheet
      open={open}
      onOpenChange={onOpenChange}
      onCloseAutoFocus={onCloseAutoFocus}
      title={store ? "Edit store" : "Add store"}
    >
      <StoreForm
        projectId={projectId}
        store={store}
        onSaved={(saved) => {
          onOpenChange(false);
          onSaved?.(saved);
        }}
      />
    </Sheet>
  );
}

function BranchForm({
  projectId,
  storeId,
  branch,
  onSaved,
}: {
  projectId: string;
  storeId: string;
  branch?: SupplierBranch;
  onSaved: () => void;
}) {
  const createBranch = useCreateBranch(projectId);
  const updateBranch = useUpdateBranch(projectId);
  const { error, submit } = useSubmit("Could not save the branch.");
  const {
    register,
    handleSubmit,
    formState: { errors, isSubmitting },
  } = useForm<BranchValues>({
    resolver: zodResolver(branchSchema),
    defaultValues: {
      name: branch?.name ?? "",
      address: branch?.address ?? "",
      phone: branch?.phone ?? "",
      email: branch?.email ?? "",
      internal_notes: branch?.internal_notes ?? "",
    },
  });

  const save = (values: BranchValues) =>
    submit(async () => {
      const body = {
        name: values.name.trim(),
        address: values.address?.trim() || "",
        phone: values.phone?.trim() || "",
        email: values.email?.trim() || "",
        internal_notes: values.internal_notes?.trim() || "",
      };
      if (branch) {
        await updateBranch.mutateAsync({ supplierId: storeId, id: branch.id, body });
      } else {
        await createBranch.mutateAsync({ supplierId: storeId, body });
      }
      onSaved();
    });

  return (
    <form className="space-y-4" noValidate onSubmit={handleSubmit(save)}>
      <Field id="branch-name" label="Branch name" error={errors.name?.message}>
        <Input maxLength={200} {...register("name")} />
      </Field>
      <Field id="branch-address" label="Address (optional)">
        <Textarea rows={2} {...register("address")} />
      </Field>
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
        <Field id="branch-phone" label="Phone (optional)" error={errors.phone?.message}>
          <Input type="tel" maxLength={40} {...register("phone")} />
        </Field>
        <Field id="branch-email" label="Email (optional)" error={errors.email?.message}>
          <Input type="email" maxLength={254} {...register("email")} />
        </Field>
      </div>
      <Field id="branch-notes" label="Notes (optional)">
        <Textarea rows={3} {...register("internal_notes")} />
      </Field>
      <FormFooter
        error={error}
        label={branch ? "Save branch" : "Add branch"}
        pending={isSubmitting}
      />
    </form>
  );
}

export function BranchSheet({
  projectId,
  storeId,
  branch,
  open,
  onOpenChange,
}: {
  projectId: string;
  storeId: string;
  branch?: SupplierBranch;
  open: boolean;
  onOpenChange: (open: boolean) => void;
}) {
  return (
    <Sheet
      open={open}
      onOpenChange={onOpenChange}
      title={branch ? "Edit branch" : "Add branch"}
    >
      <BranchForm
        projectId={projectId}
        storeId={storeId}
        branch={branch}
        onSaved={() => onOpenChange(false)}
      />
    </Sheet>
  );
}
