"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { useState } from "react";
import { useForm } from "react-hook-form";

import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { ApiError } from "@/lib/api/client";

import { apiErrorMessage, getMyMembership, hasCapability, type PatchedProject, type ProjectDetail } from "../api";
import { useUpdateProject } from "../hooks";
import { updateProjectSchema, type UpdateProjectValues } from "../schemas";
import { ForbiddenState } from "./states";

export function ProjectSettingsForm({ project }: { project: ProjectDetail }) {
  const membership = getMyMembership(project);
  const canManage = hasCapability(membership, "project.manage");
  const updateProject = useUpdateProject(project.id);
  const [formError, setFormError] = useState<string | null>(null);
  const [lockedHint, setLockedHint] = useState(false);
  const [saved, setSaved] = useState(false);

  const {
    register,
    handleSubmit,
    formState: { errors, isSubmitting },
  } = useForm<UpdateProjectValues>({
    resolver: zodResolver(updateProjectSchema),
    defaultValues: {
      name: project.name ?? "",
      description: project.description ?? "",
      address: project.address ?? "",
      currency: project.currency ?? "",
      price_basis: project.price_basis ?? undefined,
      default_tax_rate: project.default_tax_rate ?? "",
      timezone: project.timezone ?? "",
    },
  });

  if (!canManage) {
    return <ForbiddenState message="Only project managers can change project settings." />;
  }

  async function onSubmit(values: UpdateProjectValues) {
    setFormError(null);
    setLockedHint(false);
    setSaved(false);
    const body: PatchedProject = {
      name: values.name.trim(),
      description: values.description?.trim() || undefined,
      address: values.address?.trim() || undefined,
      currency: values.currency?.trim().toUpperCase() || undefined,
      price_basis: values.price_basis ? values.price_basis : undefined,
      default_tax_rate: values.default_tax_rate || undefined,
      timezone: values.timezone?.trim() || undefined,
    };
    try {
      await updateProject.mutateAsync(body);
      setSaved(true);
    } catch (err) {
      if (err instanceof ApiError && err.status === 409) {
        setLockedHint(true);
        setFormError(
          "Currency and price basis are locked because prices, allocations or orders already exist for this project. Other settings can still be changed.",
        );
      } else {
        setFormError(apiErrorMessage(err, "Could not save project settings."));
      }
    }
  }

  return (
    <Card>
      <h2 className="font-semibold">Project settings</h2>
      <form className="mt-3 space-y-3" noValidate onSubmit={handleSubmit(onSubmit)}>
        <div className="space-y-1">
          <Label htmlFor="settings-name">Project name</Label>
          <Input id="settings-name" {...register("name")} />
          {errors.name ? <p className="text-sm text-red-700">{errors.name.message}</p> : null}
        </div>
        <div className="space-y-1">
          <Label htmlFor="settings-description">Description</Label>
          <Input id="settings-description" {...register("description")} />
        </div>
        <div className="space-y-1">
          <Label htmlFor="settings-address">Address</Label>
          <Input id="settings-address" {...register("address")} />
        </div>
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
          <div className="space-y-1">
            <Label htmlFor="settings-currency">Currency</Label>
            <Input id="settings-currency" maxLength={3} {...register("currency")} />
            {errors.currency ? <p className="text-sm text-red-700">{errors.currency.message}</p> : null}
          </div>
          <div className="space-y-1">
            <Label htmlFor="settings-price-basis">Price basis</Label>
            <select
              id="settings-price-basis"
              className="flex h-11 w-full rounded-md border border-neutral-300 bg-white px-3 py-2 text-sm focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-neutral-900"
              {...register("price_basis")}
            >
              <option value="">Not set</option>
              <option value="inclusive">Inclusive of tax</option>
              <option value="exclusive">Exclusive of tax</option>
            </select>
          </div>
        </div>
        {lockedHint ? (
          <p role="alert" className="rounded-md border border-amber-300 bg-amber-50 p-3 text-sm text-amber-900">
            Currency and price basis are locked for this project. Remove the locked fields or contact the project
            owner if they must change.
          </p>
        ) : null}
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
          <div className="space-y-1">
            <Label htmlFor="settings-tax-rate">Default tax rate %</Label>
            <Input id="settings-tax-rate" inputMode="decimal" {...register("default_tax_rate")} />
            {errors.default_tax_rate ? <p className="text-sm text-red-700">{errors.default_tax_rate.message}</p> : null}
          </div>
          <div className="space-y-1">
            <Label htmlFor="settings-timezone">Timezone</Label>
            <Input id="settings-timezone" {...register("timezone")} />
          </div>
        </div>
        {formError ? (
          <p role="alert" className="text-sm text-red-700">
            {formError}
          </p>
        ) : null}
        {saved ? (
          <p role="status" className="text-sm text-neutral-800">
            Settings saved.
          </p>
        ) : null}
        <Button type="submit" disabled={isSubmitting || updateProject.isPending}>
          Save settings
        </Button>
      </form>
    </Card>
  );
}
