"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { useForm } from "react-hook-form";

import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { defaultProjectLanding } from "@/features/navigation";

import {
  apiErrorMessage,
  getMyMembership,
  type Project,
  type ProjectDetail,
} from "../api";
import { useCreateProject } from "../hooks";
import { createProjectSchema, type CreateProjectValues } from "../schemas";

export function CreateProjectForm() {
  const router = useRouter();
  const createProject = useCreateProject();
  const [formError, setFormError] = useState<string | null>(null);
  const {
    register,
    handleSubmit,
    formState: { errors, isSubmitting },
  } = useForm<CreateProjectValues>({
    resolver: zodResolver(createProjectSchema),
  });

  async function onSubmit(values: CreateProjectValues) {
    setFormError(null);
    // Only writable fields are sent; the generated Project type also lists read-only fields.
    const body = {
      name: values.name.trim(),
      description: values.description?.trim() || undefined,
      address: values.address?.trim() || undefined,
      currency: values.currency?.trim().toUpperCase() || undefined,
      price_basis: values.price_basis ? values.price_basis : undefined,
      default_tax_rate: values.default_tax_rate || undefined,
      timezone: values.timezone?.trim() || undefined,
    } as unknown as Project;
    try {
      const created = await createProject.mutateAsync(body);
      if (created.id) {
        const detail = created as unknown as ProjectDetail;
        router.push(
          defaultProjectLanding({
            projectId: created.id,
            viewportWidth:
              typeof window === "undefined" ? 1024 : window.innerWidth,
            membership: getMyMembership(detail),
          }),
        );
      } else {
        router.push("/projects");
      }
    } catch (err) {
      setFormError(apiErrorMessage(err, "Could not create the project."));
    }
  }

  return (
    <Card>
      <h2 className="font-semibold">Create a project</h2>
      <form
        className="mt-3 space-y-3"
        noValidate
        onSubmit={handleSubmit(onSubmit)}
      >
        <div className="space-y-1">
          <Label htmlFor="project-name">Project name</Label>
          <Input id="project-name" {...register("name")} />
          {errors.name ? (
            <p className="text-sm text-red-700">{errors.name.message}</p>
          ) : null}
        </div>
        <div className="space-y-1">
          <Label htmlFor="project-description">Description (optional)</Label>
          <Input id="project-description" {...register("description")} />
          {errors.description ? (
            <p className="text-sm text-red-700">{errors.description.message}</p>
          ) : null}
        </div>
        <div className="space-y-1">
          <Label htmlFor="project-address">Address (optional)</Label>
          <Input id="project-address" {...register("address")} />
        </div>
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
          <div className="space-y-1">
            <Label htmlFor="project-currency">Currency (optional)</Label>
            <Input
              id="project-currency"
              placeholder="EUR"
              maxLength={3}
              {...register("currency")}
            />
            {errors.currency ? (
              <p className="text-sm text-red-700">{errors.currency.message}</p>
            ) : null}
          </div>
          <div className="space-y-1">
            <Label htmlFor="project-price-basis">Price basis</Label>
            <select
              id="project-price-basis"
              className="flex h-11 w-full rounded-md border border-neutral-300 bg-white px-3 py-2 text-sm focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-neutral-900"
              {...register("price_basis")}
            >
              <option value="">Not set</option>
              <option value="inclusive">Inclusive of tax</option>
              <option value="exclusive">Exclusive of tax</option>
            </select>
          </div>
        </div>
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
          <div className="space-y-1">
            <Label htmlFor="project-tax-rate">
              Default tax rate % (optional)
            </Label>
            <Input
              id="project-tax-rate"
              inputMode="decimal"
              placeholder="23"
              {...register("default_tax_rate")}
            />
            {errors.default_tax_rate ? (
              <p className="text-sm text-red-700">
                {errors.default_tax_rate.message}
              </p>
            ) : null}
          </div>
          <div className="space-y-1">
            <Label htmlFor="project-timezone">Timezone (optional)</Label>
            <Input
              id="project-timezone"
              placeholder="Europe/Dublin"
              {...register("timezone")}
            />
          </div>
        </div>
        {formError ? (
          <p role="alert" className="text-sm text-red-700">
            {formError}
          </p>
        ) : null}
        <Button
          type="submit"
          disabled={isSubmitting || createProject.isPending}
        >
          Create project
        </Button>
      </form>
    </Card>
  );
}
