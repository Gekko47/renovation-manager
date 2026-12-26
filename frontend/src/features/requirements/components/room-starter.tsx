"use client";

import { useState } from "react";

import { useSubmit } from "@/components/form-submit";
import { Button } from "@/components/ui/button";
import { ChipGroup } from "@/components/ui/chip-group";

import type { Room } from "../api";
import { useCreateRooms } from "../hooks";
import { roomTypeLabel } from "../labels";
import { roomTypes } from "../schemas";

const options = roomTypes
  .filter((type) => type !== "other")
  .map((type) => ({ value: type, label: roomTypeLabel(type) }));

/** First rooms of a project: tick what you are renovating, names can change later. */
export function RoomStarter({
  projectId,
  framed = true,
  onDone,
}: {
  projectId: string;
  framed?: boolean;
  onDone?: () => void;
}) {
  const createRooms = useCreateRooms(projectId);
  const [selected, setSelected] = useState<string[]>([]);
  const { error, submit } = useSubmit("Could not add the rooms.");
  // Stays disabled after success until `/rooms` opens the first room.
  const pending = createRooms.isPending || createRooms.isSuccess;

  function create() {
    return submit(async () => {
      await createRooms.mutateAsync({
        bodies: selected.map(
          (type) => ({ name: roomTypeLabel(type), room_type: type }) as Room,
        ),
        // A retry after a failure must not create the same room twice.
        onCreated: (body) =>
          setSelected((current) =>
            current.filter((type) => type !== body.room_type),
          ),
      });
      onDone?.();
    });
  }

  return (
    <div
      className={
        framed
          ? "space-y-4 rounded-card border border-line bg-surface p-5"
          : "space-y-4"
      }
    >
      <ChipGroup
        multiple
        label="Which rooms are you renovating?"
        hint="You can rename them later."
        options={options}
        values={selected}
        onChange={setSelected}
        disabled={pending}
      />
      {error ? (
        <p role="alert" className="text-secondary font-medium text-danger">
          {error}
        </p>
      ) : null}
      <Button
        onClick={() => void create()}
        disabled={pending || selected.length === 0}
      >
        {selected.length > 1 ? `Add ${selected.length} rooms` : "Add selected room"}
      </Button>
    </div>
  );
}
