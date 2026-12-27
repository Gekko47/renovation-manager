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
import {
  useCategories,
  useCreateRequirement,
  useRooms,
  useUpdateRequirement,
} from "../hooks";
import {
  priorities,
  requirementSchema,
  units,
  type RequirementValues,
} from "../schemas";

function valuesFrom(item?: Requirement, roomId?: string): RequirementValues {
  return {
    name: item?.name ?? "",
    category: item?.category ?? "",
    room: item ? (item.room ?? "") : (roomId ?? ""),
    description: item?.description ?? "",
    quantity: item?.quantity ?? "1",
    unit: item?.unit ?? "each",
    priority: item?.priority ?? "normal",
    estimated_unit_cost: item?.estimated_unit_cost ?? "",
    needed_by: item?.needed_by ?? "",
    allow_multiple_selections: Boolean(item?.allow_multiple_selections),
    installation_notes: item?.installation_notes ?? "",
    technical_notes: item?.technical_notes ?? "",
    internal_notes: item?.internal_notes ?? "",
  };
}

function ItemForm({
  projectId,
  item,
  roomId,
  categories,
  rooms,
  onSaved,
}: {
  projectId: string;
  item?: Requirement;
  roomId?: string;
  categories: Category[];
  rooms: Room[];
  onSaved: (item: Requirement) => void;
}) {
  const createItem = useCreateRequirement(projectId);
  const updateItem = useUpdateRequirement(projectId);
  // The version these fields came from; the item itself may refresh behind the form.
  const [version, setVersion] = useState(item?.updated_at);
  const [moreOpen, setMoreOpen] = useState(Boolean(item));
  const {
    register,
    handleSubmit,
    reset,
    formState: { errors, isSubmitting },
  } = useForm<RequirementValues>({
    resolver: zodResolver(requirementSchema),
    defaultValues: valuesFrom(item, roomId),
  });

  const { error, submit, conflict } = useSubmit(
    "Could not save the item.",
    async () => {
      if (!item) return;
      const latest = await getRequirement(projectId, item.id);
      reset(valuesFrom(latest));
      setVersion(latest.updated_at);
    },
  );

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
        item
          ? await updateItem.mutateAsync({
              id: item.id,
              body,
              version: overwrite ? undefined : version,
            })
          : await createItem.mutateAsync(body as Requirement),
      );
    });
  }

  const suffix = item ? "-edit" : "";
  return (
    <form className="space-y-4" noValidate onSubmit={handleSubmit(onSubmit)}>
      <Field
        id={`req-name${suffix}`}
        label="Renovation item"
        error={errors.name?.message}
      >
        <Input {...register("name")} />
      </Field>
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
        <Field
          id={`req-category${suffix}`}
          label="Renovation type"
          error={errors.category?.message}
        >
          <Select {...register("category")}>
            <option value="">Choose a type</option>
            {categories.map((category) => (
              <option key={category.id} value={category.id}>
                {category.name}
              </option>
            ))}
          </Select>
        </Field>
        <Field id={`req-room${suffix}`} label="Room">
          <Select {...register("room")}>
            <option value="">No room</option>
            {item?.room && !rooms.some((room) => room.id === item.room) ? (
              <option value={item.room}>Current room (archived)</option>
            ) : null}
            {rooms.map((room) => (
              <option key={room.id} value={room.id}>
                {room.name}
              </option>
            ))}
          </Select>
        </Field>
        <Field
          id={`req-quantity${suffix}`}
          label="Quantity"
          error={errors.quantity?.message}
        >
          <Input inputMode="decimal" {...register("quantity")} />
        </Field>
        <Field id={`req-unit${suffix}`} label="Unit">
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
            <Field id={`req-priority${suffix}`} label="Priority">
              <Select {...register("priority")}>
                {priorities.map((priority) => (
                  <option key={priority} value={priority}>
                    {priority}
                  </option>
                ))}
              </Select>
            </Field>
            <Field id={`req-needed${suffix}`} label="Needed by (optional)">
              <Input type="date" {...register("needed_by")} />
            </Field>
            <Field
              id={`req-cost${suffix}`}
              label="Estimated unit cost (optional)"
              error={errors.estimated_unit_cost?.message}
            >
              <Input inputMode="decimal" {...register("estimated_unit_cost")} />
            </Field>
          </div>
          <Field id={`req-description${suffix}`} label="Description (optional)">
            <Textarea rows={2} {...register("description")} />
          </Field>
          <Field
            id={`req-install${suffix}`}
            label="Installation notes (optional)"
          >
            <Textarea rows={2} {...register("installation_notes")} />
          </Field>
          <Field id={`req-tech${suffix}`} label="Technical notes (optional)">
            <Textarea rows={2} {...register("technical_notes")} />
          </Field>
          <Field
            id={`req-internal${suffix}`}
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
        label={item ? "Save item" : "Create item"}
        pending={isSubmitting}
      />
    </form>
  );
}

/** Selects only keep a preset value once their choices exist, so load first. */
function ItemFormLoader(props: {
  projectId: string;
  item?: Requirement;
  roomId?: string;
  onSaved: (item: Requirement) => void;
}) {
  const categories = useCategories(props.projectId);
  const rooms = useRooms(props.projectId);
  const error = categories.error ?? rooms.error;
  if (error)
    return (
      <ErrorState
        message={apiErrorMessage(error, "Could not load the form.")}
      />
    );
  if (!categories.data || !rooms.data)
    return <LoadingState label="Loading form…" />;
  return (
    <ItemForm
      {...props}
      categories={categories.data.results}
      rooms={rooms.data.results}
    />
  );
}

/** Add a renovation item, or edit one when `item` is given. */
export function ItemSheet({
  projectId,
  item,
  roomId,
  open,
  onOpenChange,
  onSaved,
  onCloseAutoFocus,
}: {
  projectId: string;
  item?: Requirement;
  roomId?: string;
  open: boolean;
  onOpenChange: (open: boolean) => void;
  onSaved?: (item: Requirement) => void;
  onCloseAutoFocus?: (event: Event) => void;
}) {
  return (
    <Sheet
      open={open}
      onOpenChange={onOpenChange}
      onCloseAutoFocus={onCloseAutoFocus}
      title={item ? "Edit item" : "Add item"}
      description={
        item
          ? undefined
          : "Something this project needs. Compare products for it later."
      }
    >
      <ItemFormLoader
        projectId={projectId}
        item={item}
        roomId={roomId}
        onSaved={(saved) => {
          onOpenChange(false);
          onSaved?.(saved);
        }}
      />
    </Sheet>
  );
}
