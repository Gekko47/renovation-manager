"use client";

import { useState } from "react";

import { Button } from "@/components/ui/button";
import { ChipGroup } from "@/components/ui/chip-group";
import { RowGroup } from "@/components/ui/list-row";
import { EmptyState, ErrorState, LoadingState } from "@/components/ui/states";
import { useProject } from "@/features/projects";

import { apiErrorMessage, type Room, type RoomItemScope } from "../api";
import { useRoomItems, useUpdateRequirement } from "../hooks";
import { GROUP_FILTERS } from "../labels";
import { RoomItemRow } from "./room-item-row";

/** Every renovation item in one room (or without a room), filtered by next step. */
export function RoomItems({
  projectId,
  scope,
  assignTo,
  emptyMessage,
  onAdd,
}: {
  projectId: string;
  scope: RoomItemScope;
  /** Rooms offered on each row, for items that have none yet. */
  assignTo?: Room[];
  emptyMessage: string;
  onAdd?: () => void;
}) {
  const { data: project } = useProject(projectId);
  const { data, isLoading, error } = useRoomItems(projectId, scope);
  const updateItem = useUpdateRequirement(projectId);
  const [filter, setFilter] = useState("all");
  const [assignError, setAssignError] = useState<string | null>(null);

  if (error)
    return (
      <ErrorState message={apiErrorMessage(error, "Could not load the items.")} />
    );
  if (isLoading || !data) return <LoadingState label="Loading items…" />;
  const items = data.results;
  if (items.length === 0)
    return (
      <EmptyState
        message={emptyMessage}
        action={onAdd ? <Button onClick={onAdd}>Add item</Button> : undefined}
      />
    );

  const shown =
    filter === "all" ? items : items.filter((item) => item.group === filter);

  async function assign(itemId: string, room: string) {
    setAssignError(null);
    try {
      await updateItem.mutateAsync({ id: itemId, body: { room } });
    } catch (err) {
      setAssignError(apiErrorMessage(err, "Could not assign the room."));
    }
  }

  return (
    <div className="space-y-4">
      <ChipGroup
        label="Show"
        options={GROUP_FILTERS.map(({ value, label }) => ({
          value,
          label,
          description: String(
            value === "all"
              ? items.length
              : items.filter((item) => item.group === value).length,
          ),
        }))}
        value={filter}
        onChange={setFilter}
      />
      {assignError ? (
        <p role="alert" className="text-secondary font-medium text-danger">
          {assignError}
        </p>
      ) : null}
      {shown.length === 0 ? (
        <EmptyState message="Nothing here right now." />
      ) : (
        <RowGroup aria-label="Items">
          {shown.map((item) => (
            <RoomItemRow
              key={item.id}
              projectId={projectId}
              item={item}
              currency={project?.currency ?? ""}
              rooms={assignTo}
              onAssign={
                assignTo ? (room) => void assign(item.id, room) : undefined
              }
            />
          ))}
        </RowGroup>
      )}
      {data.count > items.length ? (
        <p className="text-secondary text-slate">
          Showing the first {items.length} of {data.count} items.
        </p>
      ) : null}
    </div>
  );
}
