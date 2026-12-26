"use client";

import { ArrowDown, ArrowUp } from "lucide-react";
import { useState } from "react";

import { Button } from "@/components/ui/button";
import { ListRow, RowGroup } from "@/components/ui/list-row";
import { Sheet } from "@/components/ui/sheet";
import { ErrorState, LoadingState } from "@/components/ui/states";

import { apiErrorMessage, type Room } from "../api";
import { useRestoreRoom, useRooms, useUpdateRoom } from "../hooks";

function ManageRooms({ projectId }: { projectId: string }) {
  const active = useRooms(projectId);
  const archived = useRooms(projectId, true);
  const updateRoom = useUpdateRoom(projectId);
  const restoreRoom = useRestoreRoom(projectId);
  const [busy, setBusy] = useState(false);
  const [actionError, setActionError] = useState<string | null>(null);

  const error = active.error ?? archived.error;
  if (error)
    return <ErrorState message={apiErrorMessage(error, "Could not load rooms.")} />;
  if (active.isLoading || archived.isLoading)
    return <LoadingState label="Loading rooms…" />;
  const rooms = active.data?.results ?? [];
  const oldRooms = archived.data?.results ?? [];

  async function run(action: () => Promise<unknown>, fallback: string) {
    setBusy(true);
    setActionError(null);
    try {
      await action();
    } catch (err) {
      setActionError(apiErrorMessage(err, fallback));
    }
    setBusy(false);
  }

  function move(index: number, step: -1 | 1) {
    const next: Room[] = [...rooms];
    const [room] = next.splice(index, 1);
    next.splice(index + step, 0, room);
    return run(async () => {
      // Rooms start with equal sort orders, so number the whole list once.
      for (const [position, item] of next.entries()) {
        if (item.sort_order !== position) {
          await updateRoom.mutateAsync({
            id: item.id,
            body: { sort_order: position },
          });
        }
      }
    }, "Could not change the room order.");
  }

  return (
    <div className="space-y-5">
      {actionError ? (
        <p role="alert" className="text-secondary font-medium text-danger">
          {actionError}
        </p>
      ) : null}
      {rooms.length > 0 ? (
        <RowGroup aria-label="Room order">
          {rooms.map((room, index) => (
            <ListRow
              key={room.id}
              title={room.name}
              trailing={
                <>
                  <Button
                    variant="ghost"
                    iconOnly
                    aria-label={`Move ${room.name} up`}
                    disabled={busy || index === 0}
                    onClick={() => void move(index, -1)}
                  >
                    <ArrowUp aria-hidden="true" className="h-5 w-5" strokeWidth={1.75} />
                  </Button>
                  <Button
                    variant="ghost"
                    iconOnly
                    aria-label={`Move ${room.name} down`}
                    disabled={busy || index === rooms.length - 1}
                    onClick={() => void move(index, 1)}
                  >
                    <ArrowDown aria-hidden="true" className="h-5 w-5" strokeWidth={1.75} />
                  </Button>
                </>
              }
            />
          ))}
        </RowGroup>
      ) : null}
      <div className="space-y-2">
        <h3 className="text-row-title font-semibold text-ink">Archived rooms</h3>
        {oldRooms.length === 0 ? (
          <p className="text-secondary text-slate">No archived rooms.</p>
        ) : (
          <RowGroup aria-label="Archived rooms">
            {oldRooms.map((room) => (
              <ListRow
                key={room.id}
                title={room.name}
                trailing={
                  <Button
                    variant="secondary"
                    size="compact"
                    aria-label={`Restore ${room.name}`}
                    disabled={busy}
                    onClick={() =>
                      void run(
                        () => restoreRoom.mutateAsync(room.id),
                        "Could not restore the room.",
                      )
                    }
                  >
                    Restore
                  </Button>
                }
              />
            ))}
          </RowGroup>
        )}
      </div>
    </div>
  );
}

export function ManageRoomsSheet({
  projectId,
  open,
  onOpenChange,
}: {
  projectId: string;
  open: boolean;
  onOpenChange: (open: boolean) => void;
}) {
  return (
    <Sheet
      open={open}
      onOpenChange={onOpenChange}
      title="Manage rooms"
      description="Change the order rooms are shown in, or restore an archived room."
    >
      <ManageRooms projectId={projectId} />
    </Sheet>
  );
}
