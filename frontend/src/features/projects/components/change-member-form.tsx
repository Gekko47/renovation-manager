"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { useState } from "react";
import { useForm } from "react-hook-form";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";

import { apiErrorMessage, type Membership, type PatchedMembership } from "../api";
import { useUpdateMember } from "../hooks";
import { changeMemberSchema, type ChangeMemberValues } from "../schemas";

const selectClass =
  "flex h-11 w-full rounded-md border border-neutral-300 bg-white px-3 py-2 text-sm focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-neutral-900";

function toLocalInput(iso: string | null | undefined): string {
  if (!iso) return "";
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return "";
  const pad = (n: number) => String(n).padStart(2, "0");
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}T${pad(date.getHours())}:${pad(date.getMinutes())}`;
}

export function ChangeMemberForm({
  projectId,
  member,
  onDone,
}: {
  projectId: string;
  member: Membership;
  onDone?: () => void;
}) {
  const updateMember = useUpdateMember(projectId);
  const [formError, setFormError] = useState<string | null>(null);
  const {
    register,
    handleSubmit,
    formState: { errors, isSubmitting },
  } = useForm<ChangeMemberValues>({
    resolver: zodResolver(changeMemberSchema),
    defaultValues: {
      role: member.role,
      can_approve: member.can_approve ?? false,
      can_view_prices: member.can_view_prices ?? false,
      can_view_budget: member.can_view_budget ?? false,
      can_view_orders: member.can_view_orders ?? false,
      expires_at: toLocalInput(member.expires_at),
    },
  });

  async function onSubmit(values: ChangeMemberValues) {
    setFormError(null);
    const body: PatchedMembership = {
      role: values.role,
      can_approve: values.can_approve ?? false,
      can_view_prices: values.can_view_prices ?? false,
      can_view_budget: values.can_view_budget ?? false,
      can_view_orders: values.can_view_orders ?? false,
      expires_at: values.expires_at ? new Date(values.expires_at).toISOString() : null,
    };
    try {
      await updateMember.mutateAsync({ memberId: member.id, body });
      onDone?.();
    } catch (err) {
      setFormError(apiErrorMessage(err, "Could not update this member."));
    }
  }

  const prefix = member.id;
  return (
    <form className="mt-3 space-y-3" noValidate onSubmit={handleSubmit(onSubmit)}>
      <div className="space-y-1">
        <Label htmlFor={`role-${prefix}`}>Role for {member.user_email}</Label>
        <select id={`role-${prefix}`} className={selectClass} {...register("role")}>
          <option value="owner">Owner</option>
          <option value="editor">Editor</option>
          <option value="builder">Builder</option>
          <option value="viewer">Viewer</option>
        </select>
        {errors.role ? <p className="text-sm text-red-700">{errors.role.message}</p> : null}
      </div>
      <fieldset className="space-y-2">
        <legend className="text-sm font-medium">Permissions</legend>
        <label className="flex min-h-11 items-center gap-2 text-sm">
          <input type="checkbox" className="h-5 w-5" {...register("can_approve")} />
          Can approve decisions (editor only)
        </label>
        {errors.can_approve ? <p className="text-sm text-red-700">{errors.can_approve.message}</p> : null}
        <label className="flex min-h-11 items-center gap-2 text-sm">
          <input type="checkbox" className="h-5 w-5" {...register("can_view_prices")} />
          Can view prices (builder/viewer only)
        </label>
        {errors.can_view_prices ? <p className="text-sm text-red-700">{errors.can_view_prices.message}</p> : null}
        <label className="flex min-h-11 items-center gap-2 text-sm">
          <input type="checkbox" className="h-5 w-5" {...register("can_view_budget")} />
          Can view budget (builder/viewer only)
        </label>
        {errors.can_view_budget ? <p className="text-sm text-red-700">{errors.can_view_budget.message}</p> : null}
        <label className="flex min-h-11 items-center gap-2 text-sm">
          <input type="checkbox" className="h-5 w-5" {...register("can_view_orders")} />
          Can view orders (builder/viewer only)
        </label>
        {errors.can_view_orders ? <p className="text-sm text-red-700">{errors.can_view_orders.message}</p> : null}
      </fieldset>
      <div className="space-y-1">
        <Label htmlFor={`expires-${prefix}`}>Membership expires (optional)</Label>
        <Input id={`expires-${prefix}`} type="datetime-local" {...register("expires_at")} />
      </div>
      {formError ? (
        <p role="alert" className="text-sm text-red-700">
          {formError}
        </p>
      ) : null}
      <div className="flex flex-wrap gap-2">
        <Button type="submit" size="sm" disabled={isSubmitting || updateMember.isPending}>
          Save member changes
        </Button>
        {onDone ? (
          <Button type="button" variant="outline" size="sm" onClick={onDone}>
            Cancel
          </Button>
        ) : null}
      </div>
    </form>
  );
}
