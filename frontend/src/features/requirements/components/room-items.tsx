"use client";

import { useState } from "react";

import { RowGroup } from "@/components/ui/list-row";
import { EmptyState, ErrorState, LoadingState } from "@/components/ui/states";
import { useProject } from "@/features/projects";

import { apiErrorMessage, type Room } from "../api";
import { useRoomItems, useUpdateRequirement } from "../hooks";
import { RoomItemRow } from "./room-item-row";

/** Items that never got a room, each with a way to choose one. */
export function LooseItems({
  projectId,
  rooms,
}: {
  projectId: string;
  /** Rooms offered on each row; missing for members who only look. */
  rooms?: Room[];
}) {
  const { data: project } = useProject(projectId);
  const { data, isLoading, error } = useRoomItems(projectId, { unassigned: true });
  const updateItem = useUpdateRequirement(projectId);
  const [assignError, setAssignError] = useState<string | null>(null);

  if (error)
    return <ErrorState message={apiErrorMessage(error, "Could not load the items.")} />;
  if (isLoading || !data) return <LoadingState label="Loading items…" />;
  if (data.results.length === 0) return <EmptyState message="Every item has a room." />;

  async function assign(itemId: string, room: string) {
    setAssignError(null);
    try {
      await updateItem.mutateAsync({ id: itemId, body: { room } });
    } catch (err) {
      setAssignError(apiErrorMessage(err, "Could not save the room."));
    }
  }

  return (
    <div className="space-y-4">
      {assignError ? (
        <p role="alert" className="text-secondary font-medium text-danger">
          {assignError}
        </p>
      ) : null}
      <RowGroup aria-label="Items">
        {data.results.map((item) => (
          <RoomItemRow
            key={item.id}
            projectId={projectId}
            item={item}
            currency={project?.currency ?? ""}
            rooms={rooms}
            onAssign={rooms ? (room) => void assign(item.id, room) : undefined}
          />
        ))}
      </RowGroup>
    </div>
  );
}
