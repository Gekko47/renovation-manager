"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { useState } from "react";
import { useForm, useWatch } from "react-hook-form";

import { useSubmit } from "@/components/form-submit";
import { Button } from "@/components/ui/button";
import { Disclosure } from "@/components/ui/disclosure";
import { Field } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { Select } from "@/components/ui/select";
import { EmptyState, ErrorState, LoadingState } from "@/components/ui/states";
import { TypeChip, TypeIcon } from "@/components/ui/type-icon";
import {
  ConfirmDialog,
  getMyMembership,
  hasCapability,
  useProject,
} from "@/features/projects";
import { ITEM_KINDS, type ItemKind } from "@/lib/ui/item-types";

import { apiErrorMessage, type Category } from "../api";
import {
  useArchiveCategory,
  useCategories,
  useCreateCategory,
  useRestoreCategory,
} from "../hooks";
import { categorySchema, type CategoryValues } from "../schemas";

function AddType({ projectId }: { projectId: string }) {
  const createCategory = useCreateCategory(projectId);
  const { error, submit } = useSubmit("Could not add the type.");
  const {
    register,
    handleSubmit,
    reset,
    control,
    formState: { errors, isSubmitting },
  } = useForm<CategoryValues>({
    resolver: zodResolver(categorySchema),
    defaultValues: { name: "", kind: "other" },
  });
  const kind = useWatch({ control, name: "kind" });
  return (
    <form
      className="flex flex-wrap items-end gap-2"
      noValidate
      onSubmit={handleSubmit((values) =>
        submit(async () => {
          await createCategory.mutateAsync({
            name: values.name.trim(),
            kind: values.kind,
          } as unknown as Category);
          reset();
        }),
      )}
    >
      <Field
        id="category-name"
        label="New type"
        error={errors.name?.message}
        className="min-w-0 flex-1 basis-56"
      >
        <Input {...register("name")} />
      </Field>
      <Field id="category-kind" label="Icon" className="basis-56">
        <Select {...register("kind")}>
          {(Object.keys(ITEM_KINDS) as ItemKind[]).map((kind) => (
            <option key={kind} value={kind}>
              {ITEM_KINDS[kind].label}
            </option>
          ))}
        </Select>
      </Field>
      <span className="flex h-11 w-11 items-center justify-center text-ink">
        <TypeIcon kind={kind} />
      </span>
      <Button type="submit" variant="secondary" disabled={isSubmitting}>
        Add type
      </Button>
      {error ? (
        <p role="alert" className="basis-full text-secondary font-medium text-danger">
          {error}
        </p>
      ) : null}
    </form>
  );
}

/** Types, such as Tiling or Lighting: used to group items and budgets. */
export function CategoriesManager({ projectId }: { projectId: string }) {
  const { data: project } = useProject(projectId);
  const canWrite = hasCapability(getMyMembership(project), "catalog.write");
  const { data, isLoading, error } = useCategories(projectId);
  const { data: archivedData } = useCategories(projectId, true);
  const archiveCategory = useArchiveCategory(projectId);
  const restoreCategory = useRestoreCategory(projectId);
  const [archiving, setArchiving] = useState<Category | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);

  if (isLoading) return <LoadingState label="Loading types…" rows={1} />;
  if (error)
    return <ErrorState message={apiErrorMessage(error, "Could not load the types.")} />;
  const types = data?.results ?? [];
  const archived = archivedData?.results ?? [];

  async function run(action: () => Promise<unknown>, fallback: string) {
    setActionError(null);
    try {
      await action();
    } catch (err) {
      setActionError(apiErrorMessage(err, fallback));
    }
    setArchiving(null);
  }

  const row = (type: Category, action: string, onClick: () => void) => (
    <li key={type.id} className="flex min-h-11 items-center justify-between gap-3">
      <span className="flex min-w-0 items-center gap-3 break-words py-1">
        <TypeChip kind={type.kind} />
        {type.name}
      </span>
      {canWrite ? (
        <Button
          variant="ghost"
          size="compact"
          aria-label={`${action} ${type.name}`}
          onClick={onClick}
        >
          {action}
        </Button>
      ) : null}
    </li>
  );

  return (
    <Disclosure title="Types" count={types.length}>
      {types.length === 0 ? (
        <EmptyState message="No types yet." />
      ) : (
        <ul className="divide-y divide-line text-secondary text-ink">
          {types.map((type) => row(type, "Archive", () => setArchiving(type)))}
        </ul>
      )}
      {actionError ? (
        <p role="alert" className="text-secondary font-medium text-danger">
          {actionError}
        </p>
      ) : null}
      {canWrite ? <AddType projectId={projectId} /> : null}
      {archived.length > 0 ? (
        <section aria-labelledby="archived-types" className="space-y-1">
          <h3 id="archived-types" className="text-secondary font-medium text-slate">
            Archived types
          </h3>
          <ul className="divide-y divide-line text-secondary text-ink">
            {archived.map((type) =>
              row(
                type,
                "Restore",
                () =>
                  void run(
                    () => restoreCategory.mutateAsync(type.id),
                    "Could not restore the type.",
                  ),
              ),
            )}
          </ul>
        </section>
      ) : null}
      <ConfirmDialog
        open={archiving !== null}
        title={`Archive ${archiving?.name ?? "this type"}?`}
        description="New items can no longer use it. Existing items keep it, and you can restore it."
        confirmLabel="Archive type"
        pending={archiveCategory.isPending}
        onCancel={() => setArchiving(null)}
        onConfirm={() => {
          if (archiving)
            void run(
              () => archiveCategory.mutateAsync(archiving.id),
              "Could not archive the type.",
            );
        }}
      />
    </Disclosure>
  );
}
