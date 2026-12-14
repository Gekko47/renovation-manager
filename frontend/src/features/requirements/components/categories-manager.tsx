"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { useState } from "react";
import { useForm } from "react-hook-form";

import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { ConfirmDialog } from "@/features/projects/components/confirm-dialog";
import { EmptyState, ErrorState, LoadingState } from "@/features/projects/components/states";
import { getMyMembership, hasCapability, useProject } from "@/features/projects";

import { apiErrorMessage, type Category } from "../api";
import { useArchiveCategory, useCategories, useCreateCategory, useRestoreCategory } from "../hooks";
import { categorySchema, type CategoryValues } from "../schemas";

export function CategoriesManager({ projectId }: { projectId: string }) {
  const { data: project } = useProject(projectId);
  const canWrite = hasCapability(getMyMembership(project), "catalog.write");
  const { data, isLoading, error } = useCategories(projectId);
  const { data: archivedData } = useCategories(projectId, true);
  const createCategory = useCreateCategory(projectId);
  const archiveCategory = useArchiveCategory(projectId);
  const restoreCategory = useRestoreCategory(projectId);
  const [confirmId, setConfirmId] = useState<string | null>(null);
  const [restoreId, setRestoreId] = useState<string | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);
  const [formError, setFormError] = useState<string | null>(null);
  const {
    register,
    handleSubmit,
    reset,
    formState: { errors, isSubmitting },
  } = useForm<CategoryValues>({ resolver: zodResolver(categorySchema) });

  if (isLoading) return <LoadingState label="Loading categories…" />;
  if (error) return <ErrorState message={apiErrorMessage(error, "Could not load categories.")} />;
  const categories = data?.results ?? [];
  const archived = archivedData?.results ?? [];

  async function onSubmit(values: CategoryValues) {
    setFormError(null);
    try {
      await createCategory.mutateAsync({ name: values.name.trim() } as unknown as Category);
      reset({ name: "" });
    } catch (err) {
      setFormError(apiErrorMessage(err, "Could not create the category."));
    }
  }

  return (
    <Card>
      <h3 className="font-semibold">Categories</h3>
      {categories.length === 0 ? (
        <EmptyState message="No categories yet." />
      ) : (
        <ul className="mt-2 space-y-2 text-sm">
          {categories.map((c) => (
            <li key={c.id} className="flex flex-wrap items-center justify-between gap-2">
              <span>{c.name}</span>
              {canWrite ? (
                <Button variant="outline" onClick={() => setConfirmId(c.id)}>
                  Archive
                </Button>
              ) : null}
            </li>
          ))}
        </ul>
      )}
      {archived.length > 0 ? (
        <>
          <h4 className="mt-4 text-sm font-medium">Archived categories</h4>
          <ul className="mt-2 space-y-2 text-sm">
            {archived.map((c) => (
              <li key={c.id} className="flex flex-wrap items-center justify-between gap-2">
                <span>{c.name}</span>
                {canWrite ? (
                  <Button variant="outline" onClick={() => setRestoreId(c.id)}>
                    Restore
                  </Button>
                ) : null}
              </li>
            ))}
          </ul>
        </>
      ) : null}
      {actionError ? (
        <p role="alert" className="mt-2 text-sm text-red-700">
          {actionError}
        </p>
      ) : null}
      {canWrite ? (
        <form className="mt-4 space-y-3" noValidate onSubmit={handleSubmit(onSubmit)}>
          <div className="space-y-1">
            <Label htmlFor="category-name">New category name</Label>
            <Input id="category-name" {...register("name")} />
            {errors.name ? <p className="text-sm text-red-700">{errors.name.message}</p> : null}
          </div>
          {formError ? (
            <p role="alert" className="text-sm text-red-700">
              {formError}
            </p>
          ) : null}
          <Button type="submit" disabled={isSubmitting}>
            Create category
          </Button>
        </form>
      ) : null}
      <ConfirmDialog
        open={confirmId !== null}
        title="Archive this category?"
        description="Archiving hides this category from choices. You can restore it later."
        confirmLabel="Archive category"
        pending={archiveCategory.isPending}
        onCancel={() => setConfirmId(null)}
        onConfirm={async () => {
          if (!confirmId) return;
          setActionError(null);
          try {
            await archiveCategory.mutateAsync(confirmId);
            setConfirmId(null);
          } catch (err) {
            setConfirmId(null);
            setActionError(apiErrorMessage(err, "Could not archive the category."));
          }
        }}
      />
      <ConfirmDialog
        open={restoreId !== null}
        title="Restore this category?"
        description="Restoring makes this category available again."
        confirmLabel="Restore category"
        pending={restoreCategory.isPending}
        onCancel={() => setRestoreId(null)}
        onConfirm={async () => {
          if (!restoreId) return;
          setActionError(null);
          try {
            await restoreCategory.mutateAsync(restoreId);
            setRestoreId(null);
          } catch (err) {
            setRestoreId(null);
            setActionError(apiErrorMessage(err, "Could not restore the category."));
          }
        }}
      />
    </Card>
  );
}
