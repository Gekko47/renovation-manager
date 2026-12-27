"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { useState } from "react";
import { useForm } from "react-hook-form";

import { FormFooter, useSubmit } from "@/components/form-submit";
import { Field } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { Select } from "@/components/ui/select";
import { Sheet } from "@/components/ui/sheet";
import { ErrorState, LoadingState } from "@/components/ui/states";
import { Textarea } from "@/components/ui/textarea";

import {
  apiErrorMessage,
  getRequirement,
  type Category,
  type Requirement,
  type Room,
} from "../api";
import { useCategories, useRooms, useUpdateRequirement } from "../hooks";
import { priorities, requirementSchema, units, type RequirementValues } from "../schemas";
import { plainQuantity } from "@/lib/quantity";

function valuesFrom(item: Requirement): RequirementValues {
  return {
    name: item.name ?? "",
    category: item.category ?? "",
    room: item.room ?? "",
    description: item.description ?? "",
    quantity: plainQuantity(item.quantity ?? "1"),
    unit: item.unit ?? "each",
    priority: item.priority ?? "normal",
    estimated_unit_cost: item.estimated_unit_cost ?? "",
    needed_by: item.needed_by ?? "",
    allow_multiple_selections: Boolean(item.allow_multiple_selections),
    installation_notes: item.installation_notes ?? "",
    technical_notes: item.technical_notes ?? "",
    internal_notes: item.internal_notes ?? "",
  };
}

function ItemForm({
  projectId,
  item,
  categories,
  rooms,
  onSaved,
}: {
  projectId: string;
  item: Requirement;
  categories: Category[];
  rooms: Room[];
  onSaved: (item: Requirement) => void;
}) {
  const updateItem = useUpdateRequirement(projectId);
  // The version these fields came from; the item itself may refresh behind the form.
  const [version, setVersion] = useState(item.updated_at);
  const [moreOpen, setMoreOpen] = useState(true);
  const {
    register,
    handleSubmit,
    reset,
    formState: { errors, isSubmitting },
  } = useForm<RequirementValues>({
    resolver: zodResolver(requirementSchema),
    defaultValues: valuesFrom(item),
  });

  const { error, submit, conflict } = useSubmit("Could not save the item.", async () => {
    const latest = await getRequirement(projectId, item.id);
    reset(valuesFrom(latest));
    setVersion(latest.updated_at);
  });

  function onSubmit(values: RequirementValues) {
    const body = {
      name: values.name.trim(),
      category: values.category,
      room: values.room || null,
      description: values.description?.trim() || "",
      quantity: values.quantity,
      unit: values.unit,
      priority: values.priority,
      estimated_unit_cost: values.estimated_unit_cost || null,
      needed_by: values.needed_by || null,
      allow_multiple_selections: Boolean(values.allow_multiple_selections),
      installation_notes: values.installation_notes?.trim() || "",
      technical_notes: values.technical_notes?.trim() || "",
      internal_notes: values.internal_notes?.trim() || "",
    };
    return submit(async (overwrite) => {
      onSaved(
        await updateItem.mutateAsync({
          id: item.id,
          body,
          version: overwrite ? undefined : version,
        }),
      );
    });
  }

  return (
    <form className="space-y-4" noValidate onSubmit={handleSubmit(onSubmit)}>
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
        <Field id="req-room-edit" label="Room">
          <Select {...register("room")}>
            <option value="">No room</option>
            {item.room && !rooms.some((room) => room.id === item.room) ? (
              <option value={item.room}>Current room (archived)</option>
            ) : null}
            {rooms.map((room) => (
              <option key={room.id} value={room.id}>
                {room.name}
              </option>
            ))}
          </Select>
        </Field>
        <Field id="req-category-edit" label="Type" error={errors.category?.message}>
          <Select {...register("category")}>
            {categories.some((category) => category.id === item.category) ? null : (
              <option value={item.category}>Current type (archived)</option>
            )}
            {categories.map((category) => (
              <option key={category.id} value={category.id}>
                {category.name}
              </option>
            ))}
          </Select>
        </Field>
      </div>
      <Field id="req-name-edit" label="Name" error={errors.name?.message}>
        <Input {...register("name")} />
      </Field>
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
        <Field id="req-quantity-edit" label="Quantity" error={errors.quantity?.message}>
          <Input inputMode="decimal" {...register("quantity")} />
        </Field>
        <Field id="req-unit-edit" label="Unit">
          <Select {...register("unit")}>
            {units.map((unit) => (
              <option key={unit} value={unit}>
                {unit.replaceAll("_", " ")}
              </option>
            ))}
          </Select>
        </Field>
      </div>
      <details
        open={moreOpen || Boolean(errors.estimated_unit_cost)}
        onToggle={(event) => setMoreOpen(event.currentTarget.open)}
      >
        <summary className="flex min-h-11 cursor-pointer items-center text-secondary font-medium text-blueprint focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blueprint">
          More details
        </summary>
        <div className="space-y-4 pt-2">
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
            <Field id="req-priority-edit" label="Priority">
              <Select {...register("priority")}>
                {priorities.map((priority) => (
                  <option key={priority} value={priority}>
                    {priority}
                  </option>
                ))}
              </Select>
            </Field>
            <Field id="req-needed-edit" label="Needed by (optional)">
              <Input type="date" {...register("needed_by")} />
            </Field>
            <Field
              id="req-cost-edit"
              label="Estimated unit cost (optional)"
              error={errors.estimated_unit_cost?.message}
            >
              <Input inputMode="decimal" {...register("estimated_unit_cost")} />
            </Field>
          </div>
          <Field id="req-description-edit" label="Description (optional)">
            <Textarea rows={2} {...register("description")} />
          </Field>
          <Field id="req-install-edit" label="Installation notes (optional)">
            <Textarea rows={2} {...register("installation_notes")} />
          </Field>
          <Field id="req-tech-edit" label="Technical notes (optional)">
            <Textarea rows={2} {...register("technical_notes")} />
          </Field>
          <Field
            id="req-internal-edit"
            label="Internal notes (optional)"
            hint="Builders never see internal notes."
          >
            <Textarea rows={2} {...register("internal_notes")} />
          </Field>
          <label className="flex min-h-11 items-center gap-2 text-secondary text-ink">
            <input
              type="checkbox"
              className="h-5 w-5 accent-blueprint"
              {...register("allow_multiple_selections")}
            />
            More than one alternative can be chosen
          </label>
        </div>
      </details>
      <FormFooter
        error={error}
        conflict={conflict}
        label="Save item"
        pending={isSubmitting}
      />
    </form>
  );
}

/** Selects only keep a preset value once their choices exist, so load first. */
function ItemFormLoader(props: {
  projectId: string;
  item: Requirement;
  onSaved: (item: Requirement) => void;
}) {
  const categories = useCategories(props.projectId);
  const rooms = useRooms(props.projectId);
  const error = categories.error ?? rooms.error;
  if (error)
    return <ErrorState message={apiErrorMessage(error, "Could not load the form.")} />;
  if (!categories.data || !rooms.data) return <LoadingState label="Loading form…" />;
  return (
    <ItemForm
      {...props}
      categories={categories.data.results}
      rooms={rooms.data.results}
    />
  );
}

/** Edit an item. New items come from the Add sheet. */
export function ItemSheet({
  projectId,
  item,
  open,
  onOpenChange,
}: {
  projectId: string;
  item: Requirement;
  open: boolean;
  onOpenChange: (open: boolean) => void;
}) {
  return (
    <Sheet open={open} onOpenChange={onOpenChange} title="Edit item">
      <ItemFormLoader
        projectId={projectId}
        item={item}
        onSaved={() => onOpenChange(false)}
      />
    </Sheet>
  );
}
