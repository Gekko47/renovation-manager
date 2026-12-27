"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { useForm, useWatch } from "react-hook-form";

import { FormFooter, useSubmit } from "@/components/form-submit";
import { Field } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { Select } from "@/components/ui/select";
import { Sheet } from "@/components/ui/sheet";
import { Textarea } from "@/components/ui/textarea";

import type { Room } from "../api";
import { useCreateRoom, useRooms, useUpdateRoom } from "../hooks";
import { roomTypeLabel } from "../labels";
import { roomSchema, roomTypes, type RoomValues } from "../schemas";

function RoomForm({
  projectId,
  room,
  onSaved,
}: {
  projectId: string;
  room?: Room;
  onSaved: (room: Room) => void;
}) {
  const { data: rooms } = useRooms(projectId);
  const createRoom = useCreateRoom(projectId);
  const updateRoom = useUpdateRoom(projectId);
  const { error, submit } = useSubmit("Could not save the room.");
  const {
    register,
    handleSubmit,
    control,
    formState: { errors, isSubmitting },
  } = useForm<RoomValues>({
    resolver: zodResolver(roomSchema),
    defaultValues: {
      name: room?.name ?? "",
      room_type: room?.room_type,
      level: room?.level ?? "",
      description: room?.description ?? "",
      internal_notes: room?.internal_notes ?? "",
    },
  });

  const type = useWatch({ control, name: "room_type" });

  /** "Bedroom", then "Bedroom 2". */
  function nameFor(roomType: RoomValues["room_type"]): string {
    const label = roomTypeLabel(roomType);
    const taken = new Set(
      rooms?.results.filter(({ id }) => id !== room?.id).map(({ name }) => name),
    );
    let name = label;
    for (let next = 2; taken.has(name); next += 1) name = `${label} ${next}`;
    return name;
  }

  function onSubmit(values: RoomValues) {
    const body = {
      name: values.name || nameFor(values.room_type),
      room_type: values.room_type,
      level: values.level?.trim() || "",
      description: values.description?.trim() || "",
      internal_notes: values.internal_notes?.trim() || "",
    };
    return submit(async () => {
      onSaved(
        room
          ? await updateRoom.mutateAsync({ id: room.id, body })
          : await createRoom.mutateAsync(body as Room),
      );
    });
  }

  const suffix = room ? "-edit" : "";
  return (
    <form className="space-y-4" noValidate onSubmit={handleSubmit(onSubmit)}>
      <Field
        id={`room-type${suffix}`}
        label="Room type"
        error={errors.room_type?.message}
      >
        <Select {...register("room_type")}>
          {room ? null : <option value="">Choose a room type</option>}
          {roomTypes.map((type) => (
            <option key={type} value={type}>
              {roomTypeLabel(type)}
            </option>
          ))}
        </Select>
      </Field>
      <Field
        id={`room-name${suffix}`}
        label="Name (optional)"
        error={errors.name?.message}
      >
        <Input
          maxLength={150}
          autoComplete="off"
          placeholder={type ? nameFor(type) : undefined}
          {...register("name")}
        />
      </Field>
      <details open={Boolean(room) || undefined}>
        <summary className="flex min-h-11 cursor-pointer items-center text-secondary font-medium text-blueprint focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blueprint">
          Level and notes
        </summary>
        <div className="space-y-4 pt-2">
          <Field
            id={`room-level${suffix}`}
            label="Level (optional)"
            error={errors.level?.message}
          >
            <Input maxLength={40} {...register("level")} />
          </Field>
          <Field id={`room-description${suffix}`} label="Description (optional)">
            <Textarea rows={2} {...register("description")} />
          </Field>
          <Field
            id={`room-notes${suffix}`}
            label="Internal notes (optional)"
            hint="Builders never see internal notes."
          >
            <Textarea rows={2} {...register("internal_notes")} />
          </Field>
        </div>
      </details>
      <FormFooter
        error={error}
        label={room ? "Save room" : "Add room"}
        pending={isSubmitting}
      />
    </form>
  );
}

/** Add a room, or edit one when `room` is given. */
export function RoomSheet({
  projectId,
  room,
  open,
  onOpenChange,
  onSaved,
  onCloseAutoFocus,
}: {
  projectId: string;
  room?: Room;
  open: boolean;
  onOpenChange: (open: boolean) => void;
  onSaved?: (room: Room) => void;
  onCloseAutoFocus?: (event: Event) => void;
}) {
  return (
    <Sheet
      open={open}
      onOpenChange={onOpenChange}
      onCloseAutoFocus={onCloseAutoFocus}
      title={room ? "Edit room" : "Add room"}
    >
      <RoomForm
        projectId={projectId}
        room={room}
        onSaved={(saved) => {
          onOpenChange(false);
          onSaved?.(saved);
        }}
      />
    </Sheet>
  );
}
