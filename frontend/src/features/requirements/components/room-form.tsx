"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { useForm } from "react-hook-form";

import { FormFooter, useSubmit } from "@/components/form-submit";
import { Field } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { Select } from "@/components/ui/select";
import { Sheet } from "@/components/ui/sheet";
import { Textarea } from "@/components/ui/textarea";

import type { Room } from "../api";
import { useCreateRoom, useUpdateRoom } from "../hooks";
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
  const createRoom = useCreateRoom(projectId);
  const updateRoom = useUpdateRoom(projectId);
  const { error, submit } = useSubmit("Could not save the room.");
  const {
    register,
    handleSubmit,
    formState: { errors, isSubmitting },
  } = useForm<RoomValues>({
    resolver: zodResolver(roomSchema),
    defaultValues: {
      name: room?.name ?? "",
      room_type: room?.room_type ?? "other",
      level: room?.level ?? "",
      description: room?.description ?? "",
      internal_notes: room?.internal_notes ?? "",
    },
  });

  function onSubmit(values: RoomValues) {
    const body = {
      name: values.name.trim(),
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
        id={`room-name${suffix}`}
        label="Room name"
        error={errors.name?.message}
      >
        <Input {...register("name")} />
      </Field>
      <Field id={`room-type${suffix}`} label="Room type">
        <Select {...register("room_type")}>
          {roomTypes.map((type) => (
            <option key={type} value={type}>
              {roomTypeLabel(type)}
            </option>
          ))}
        </Select>
      </Field>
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
      <FormFooter
        error={error}
        label={room ? "Save room" : "Create room"}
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
