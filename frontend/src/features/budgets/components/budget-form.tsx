"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { useForm } from "react-hook-form";

import { FormFooter, useSubmit } from "@/components/form-submit";
import { ChipGroup } from "@/components/ui/chip-group";
import { Field } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { Select } from "@/components/ui/select";
import { Textarea } from "@/components/ui/textarea";
import { useCategories, useRooms } from "@/features/requirements";

import type { BudgetAllocation } from "../api";
import { useCreateAllocation, useUpdateAllocation } from "../hooks";
import { allocationCreateSchema, type AllocationCreateValues } from "../schemas";

export type BudgetScope = AllocationCreateValues["scope"];

/** What a budget is being set for; null lets the user choose. */
export interface BudgetTarget {
  scope: BudgetScope;
  id: string | null;
  name: string;
}

export function BudgetForm({
  projectId,
  currency,
  target,
  allocation,
  onDone,
}: {
  projectId: string;
  currency: string;
  target: BudgetTarget | null;
  /** The amount set before, if any. */
  allocation?: BudgetAllocation;
  onDone: () => void;
}) {
  const types = useCategories(projectId);
  const rooms = useRooms(projectId);
  const create = useCreateAllocation(projectId);
  const update = useUpdateAllocation(projectId);
  const { error, submit } = useSubmit("Could not save the budget.");
  const {
    register,
    handleSubmit,
    setValue,
    watch,
    formState: { errors, isSubmitting },
  } = useForm<AllocationCreateValues>({
    resolver: zodResolver(allocationCreateSchema),
    defaultValues: {
      scope: target?.scope ?? "room",
      category: target?.scope === "category" ? (target.id ?? "") : "",
      room: target?.scope === "room" ? (target.id ?? "") : "",
      amount: allocation?.amount ?? "",
      contingency_amount:
        target?.scope === "project" ? (allocation?.contingency_amount ?? "") : "",
      notes: allocation?.notes ?? "",
    },
  });
  // eslint-disable-next-line react-hooks/incompatible-library -- react-hook-form
  const scope = watch("scope");

  const save = (values: AllocationCreateValues) =>
    submit(async () => {
      const reserve = values.contingency_amount?.trim() || "0";
      const amount = values.amount.trim();
      const notes = values.notes?.trim() || "";
      if (allocation) {
        await update.mutateAsync({
          id: allocation.id,
          body: {
            amount,
            notes,
            contingency_amount: scope === "project" ? reserve : undefined,
          },
        });
      } else {
        await create.mutateAsync({
          scope: values.scope,
          category: values.scope === "category" ? values.category || null : null,
          room: values.scope === "room" ? values.room || null : null,
          amount,
          contingency_amount: values.scope === "project" ? reserve : "0",
          notes,
        });
      }
      onDone();
    });

  return (
    <form className="space-y-4" noValidate onSubmit={handleSubmit(save)}>
      {target ? null : (
        <ChipGroup
          label="Budget for"
          options={[
            { value: "room", label: "A room" },
            { value: "category", label: "A type" },
          ]}
          value={scope}
          onChange={(value) => setValue("scope", value as BudgetScope)}
        />
      )}
      {!target && scope === "room" ? (
        <Field id="budget-room" label="Room" error={errors.room?.message}>
          <Select {...register("room")}>
            <option value="">Choose a room</option>
            {(rooms.data?.results ?? []).map((room) => (
              <option key={room.id} value={room.id}>
                {room.name}
              </option>
            ))}
          </Select>
        </Field>
      ) : null}
      {!target && scope === "category" ? (
        <Field id="budget-type" label="Type" error={errors.category?.message}>
          <Select {...register("category")}>
            <option value="">Choose a type</option>
            {(types.data?.results ?? []).map((type) => (
              <option key={type.id} value={type.id}>
                {type.name}
              </option>
            ))}
          </Select>
        </Field>
      ) : null}
      <Field
        id="budget-amount"
        label={`Amount (${currency})`}
        error={errors.amount?.message}
      >
        <Input inputMode="decimal" {...register("amount")} />
      </Field>
      {scope === "project" ? (
        <Field
          id="budget-reserve"
          label={`Reserve (${currency}, optional)`}
          hint="Part of the budget you keep back for surprises."
          error={errors.contingency_amount?.message}
        >
          <Input inputMode="decimal" {...register("contingency_amount")} />
        </Field>
      ) : null}
      <Field
        id="budget-notes"
        label="Notes (optional)"
        hint="Builders and viewers never see these."
      >
        <Textarea rows={3} {...register("notes")} />
      </Field>
      <FormFooter error={error} label="Save budget" pending={isSubmitting} />
    </form>
  );
}
