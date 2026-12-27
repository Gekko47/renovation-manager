"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { useState } from "react";
import { useForm } from "react-hook-form";

import { FormFooter } from "@/components/form-submit";
import { Card } from "@/components/ui/card";
import { Field } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { Select } from "@/components/ui/select";
import { Textarea } from "@/components/ui/textarea";
import { ApiError } from "@/lib/api/client";

import { apiErrorMessage, type PatchedProject, type ProjectDetail } from "../api";
import { useUpdateProject } from "../hooks";
import { updateProjectSchema, type UpdateProjectValues } from "../schemas";

const LOCKED =
  "The currency and price basis are fixed, because this project already has prices, budgets or orders. Change them back to save the rest.";

export function ProjectSettingsForm({ project }: { project: ProjectDetail }) {
  const updateProject = useUpdateProject(project.id);
  const [error, setError] = useState<string | null>(null);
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
      price_basis: project.price_basis ?? "inclusive",
      default_tax_rate: project.default_tax_rate ?? "",
      timezone: project.timezone ?? "",
    },
  });

  async function save(values: UpdateProjectValues) {
    setError(null);
    setSaved(false);
    const body: PatchedProject = {
      name: values.name.trim(),
      description: values.description?.trim() ?? "",
      address: values.address?.trim() ?? "",
      currency: values.currency?.trim().toUpperCase() || undefined,
      price_basis: values.price_basis || undefined,
      default_tax_rate: values.default_tax_rate || undefined,
      timezone: values.timezone?.trim() || undefined,
    };
    try {
      await updateProject.mutateAsync(body);
      setSaved(true);
    } catch (err) {
      setError(
        err instanceof ApiError && err.status === 409
          ? LOCKED
          : apiErrorMessage(err, "Could not save the settings."),
      );
    }
  }

  return (
    <Card>
      <form className="space-y-6" noValidate onSubmit={handleSubmit(save)}>
        <section aria-labelledby="settings-details" className="space-y-4">
          <h2 id="settings-details" className="text-section-title font-[620] text-ink">
            Details
          </h2>
          <Field id="settings-name" label="Project name" error={errors.name?.message}>
            <Input {...register("name")} />
          </Field>
          <Field id="settings-address" label="Address (optional)">
            <Input {...register("address")} />
          </Field>
          <Field id="settings-description" label="Description (optional)">
            <Textarea rows={2} {...register("description")} />
          </Field>
        </section>
        <section aria-labelledby="settings-money" className="space-y-4">
          <h2 id="settings-money" className="text-section-title font-[620] text-ink">
            Money and region
          </h2>
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
            <Field
              id="settings-currency"
              label="Currency"
              hint="Fixed once the project has a price."
              error={errors.currency?.message}
            >
              <Input
                maxLength={3}
                autoCapitalize="characters"
                className="uppercase"
                {...register("currency")}
              />
            </Field>
            <Field
              id="settings-price-basis"
              label="Show prices"
              hint="Fixed once the project has a price."
            >
              <Select {...register("price_basis")}>
                <option value="inclusive">With tax</option>
                <option value="exclusive">Without tax</option>
              </Select>
            </Field>
            <Field
              id="settings-tax-rate"
              label="Tax rate (%)"
              hint="Used when a price has no rate of its own."
              error={errors.default_tax_rate?.message}
            >
              <Input inputMode="decimal" {...register("default_tax_rate")} />
            </Field>
            <Field id="settings-timezone" label="Time zone">
              <Input {...register("timezone")} />
            </Field>
          </div>
        </section>
        {saved ? (
          <p role="status" className="text-secondary font-medium text-sage">
            Settings saved.
          </p>
        ) : null}
        <FormFooter error={error} label="Save settings" pending={isSubmitting} />
      </form>
    </Card>
  );
}
