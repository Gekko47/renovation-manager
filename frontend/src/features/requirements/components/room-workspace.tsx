"use client";

import { MoreHorizontal } from "lucide-react";
import { useRouter, useSearchParams } from "next/navigation";
import { useEffect, useState } from "react";

import { useMe } from "@/components/auth-guard";
import { Button } from "@/components/ui/button";
import { Disclosure } from "@/components/ui/disclosure";
import { Menu, MenuContent, MenuItem, MenuTrigger } from "@/components/ui/menu";
import { PageHeader } from "@/components/ui/page-header";
import { EmptyState, ErrorState, LoadingState } from "@/components/ui/states";
import {
  AssetUploader,
  PhotoGallery,
  useAssetsForTarget,
} from "@/features/media";
import { readProjectUiState, writeLastRoom } from "@/features/navigation/storage";
import {
  ConfirmDialog,
  getMyMembership,
  hasCapability,
  useProject,
} from "@/features/projects";

import { apiErrorMessage, type Room } from "../api";
import {
  useArchiveRoom,
  useDashboard,
  useRestoreRoom,
  useRoom,
  useRoomItems,
  useRooms,
} from "../hooks";
import { roomTypeLabel } from "../labels";
import { ItemSheet } from "./item-form";
import { ManageRoomsSheet } from "./manage-rooms";
import { RoomSheet } from "./room-form";
import { RoomItems } from "./room-items";
import { RoomStarter } from "./room-starter";
import { RoomSwitcher } from "./room-switcher";

function useCanWrite(projectId: string) {
  const { data: project } = useProject(projectId);
  return hasCapability(getMyMembership(project), "catalog.write");
}

/** Room switcher plus its "Add room" sheet, shared by every rooms screen. */
function RoomBar({
  projectId,
  rooms,
  currentRoomId,
}: {
  projectId: string;
  rooms: Room[];
  currentRoomId: string | null;
}) {
  const router = useRouter();
  const canWrite = useCanWrite(projectId);
  const { data: dashboard } = useDashboard(projectId);
  const [addOpen, setAddOpen] = useState(false);
  return (
    <>
      <RoomSwitcher
        projectId={projectId}
        rooms={rooms}
        progress={dashboard?.by_room ?? []}
        currentRoomId={currentRoomId}
        onAdd={canWrite ? () => setAddOpen(true) : undefined}
      />
      {canWrite ? (
        <RoomSheet
          projectId={projectId}
          open={addOpen}
          onOpenChange={setAddOpen}
          onSaved={(room) => router.push(`/projects/${projectId}/rooms/${room.id}`)}
        />
      ) : null}
    </>
  );
}

function NoRooms({ projectId }: { projectId: string }) {
  const router = useRouter();
  const canWrite = useCanWrite(projectId);
  const { data: dashboard } = useDashboard(projectId);
  const [addOpen, setAddOpen] = useState(false);
  const [manageOpen, setManageOpen] = useState(false);
  const hasLooseItems = (dashboard?.by_room ?? []).some(
    (row) => row.room_id === null && row.total > 0,
  );
  const openRoom = (room: Room) =>
    router.push(`/projects/${projectId}/rooms/${room.id}`);

  return (
    <div className="space-y-5">
      <PageHeader
        title="Rooms"
        subtitle={
          canWrite
            ? "Start with the rooms you are renovating. Each room keeps its own list of what to choose and buy."
            : undefined
        }
      />
      {hasLooseItems ? (
        <RoomBar projectId={projectId} rooms={[]} currentRoomId="" />
      ) : null}
      {canWrite ? (
        <>
          <RoomStarter projectId={projectId} />
          <div className="flex flex-wrap gap-2">
            {hasLooseItems ? null : (
              <Button variant="secondary" onClick={() => setAddOpen(true)}>
                Add room with another name
              </Button>
            )}
            <Button variant="ghost" onClick={() => setManageOpen(true)}>
              Archived rooms
            </Button>
          </div>
          <RoomSheet
            projectId={projectId}
            open={addOpen}
            onOpenChange={setAddOpen}
            onSaved={openRoom}
          />
          <ManageRoomsSheet
            projectId={projectId}
            open={manageOpen}
            onOpenChange={setManageOpen}
          />
        </>
      ) : (
        <EmptyState message="No rooms have been added yet." />
      )}
    </div>
  );
}

function UnassignedItems({
  projectId,
  rooms,
}: {
  projectId: string;
  rooms: Room[];
}) {
  const canWrite = useCanWrite(projectId);
  return (
    <div className="space-y-5">
      <RoomBar projectId={projectId} rooms={rooms} currentRoomId={null} />
      <PageHeader
        title="No room"
        subtitle="Items that do not belong to a room yet."
      />
      <RoomItems
        projectId={projectId}
        scope={{ unassigned: true }}
        assignTo={canWrite ? rooms : undefined}
        emptyMessage="Every item has a room."
      />
    </div>
  );
}

/** `/rooms`: reopen the last-used room, or the first one. */
export function RoomsHome({ projectId }: { projectId: string }) {
  const router = useRouter();
  const unassigned = useSearchParams()?.get("unassigned") === "1";
  const { data: me } = useMe();
  const { data, isLoading, error } = useRooms(projectId);
  const rooms = data?.results ?? [];
  const lastRoomId = readProjectUiState(me?.id, projectId).lastRoomId;
  const target = unassigned
    ? undefined
    : (rooms.find((room) => room.id === lastRoomId) ?? rooms[0])?.id;

  useEffect(() => {
    if (target) router.replace(`/projects/${projectId}/rooms/${target}`);
  }, [projectId, router, target]);

  if (error)
    return <ErrorState message={apiErrorMessage(error, "Could not load rooms.")} />;
  if (isLoading || !data || target) return <LoadingState label="Loading rooms…" />;
  if (unassigned) return <UnassignedItems projectId={projectId} rooms={rooms} />;
  return <NoRooms projectId={projectId} />;
}

type RoomDialog = "item" | "edit" | "manage" | "archive" | null;

function RoomContent({ projectId, room }: { projectId: string; room: Room }) {
  const { data: project } = useProject(projectId);
  const membership = getMyMembership(project);
  const canWrite = hasCapability(membership, "catalog.write");
  const canUpload = hasCapability(membership, "media.upload");
  const { data: dashboard } = useDashboard(projectId);
  const { data: items } = useRoomItems(projectId, { room: room.id });
  const { assets } = useAssetsForTarget(projectId, "room", room.id);
  const archiveRoom = useArchiveRoom(projectId);
  const restoreRoom = useRestoreRoom(projectId);
  const [dialog, setDialog] = useState<RoomDialog>(null);
  const [actionError, setActionError] = useState<string | null>(null);

  const archived = Boolean(room.archived_at);
  const progress = dashboard?.by_room.find((row) => row.room_id === room.id);
  const closeDialog = (open: boolean) => {
    if (!open) setDialog(null);
  };

  async function run(action: () => Promise<unknown>, fallback: string) {
    setActionError(null);
    try {
      await action();
    } catch (err) {
      setActionError(apiErrorMessage(err, fallback));
    }
    setDialog(null);
  }

  return (
    <>
      <PageHeader
        title={room.name}
        subtitle={
          archived
            ? "This room is archived."
            : progress && progress.total > 0
              ? `${progress.decided} of ${progress.total} decided`
              : undefined
        }
        actions={
          !canWrite ? undefined : archived ? (
            <Button
              variant="secondary"
              disabled={restoreRoom.isPending}
              onClick={() =>
                void run(
                  () => restoreRoom.mutateAsync(room.id),
                  "Could not restore the room.",
                )
              }
            >
              Restore room
            </Button>
          ) : (
            <>
              {items && items.results.length > 0 ? (
                <Button onClick={() => setDialog("item")}>Add item</Button>
              ) : null}
              <Menu>
                <MenuTrigger asChild>
                  <Button variant="secondary" iconOnly aria-label="Room options">
                    <MoreHorizontal
                      aria-hidden="true"
                      className="h-5 w-5"
                      strokeWidth={1.75}
                    />
                  </Button>
                </MenuTrigger>
                <MenuContent align="end">
                  <MenuItem onSelect={() => setDialog("edit")}>Edit room</MenuItem>
                  <MenuItem onSelect={() => setDialog("manage")}>
                    Manage rooms
                  </MenuItem>
                  <MenuItem onSelect={() => setDialog("archive")}>
                    Archive room
                  </MenuItem>
                </MenuContent>
              </Menu>
            </>
          )
        }
      />
      {actionError ? (
        <p role="alert" className="text-secondary font-medium text-danger">
          {actionError}
        </p>
      ) : null}
      <RoomItems
        projectId={projectId}
        scope={{ room: room.id }}
        emptyMessage={
          canWrite
            ? "Nothing planned here yet. Add the first thing this room needs."
            : "Nothing has been shared for this room yet."
        }
        onAdd={canWrite && !archived ? () => setDialog("item") : undefined}
      />
      <Disclosure title="Photos and files" count={assets.length}>
        <PhotoGallery
          projectId={projectId}
          assets={assets}
          canUpload={canUpload}
          canCatalog={canWrite}
          emptyMessage="No photos or files for this room yet."
        />
        {canUpload && canWrite && !archived ? (
          <AssetUploader
            projectId={projectId}
            linkType="room"
            linkId={room.id}
          />
        ) : null}
      </Disclosure>
      <Disclosure title="Notes">
        <dl className="space-y-3 text-secondary">
          <div>
            <dt className="font-medium text-ink">Room type</dt>
            <dd className="text-slate">{roomTypeLabel(room.room_type)}</dd>
          </div>
          {[
            ["Level", room.level],
            ["Description", room.description],
            ["Internal notes", room.internal_notes],
          ].map(([label, value]) =>
            value ? (
              <div key={label}>
                <dt className="font-medium text-ink">{label}</dt>
                <dd className="whitespace-pre-line text-slate">{value}</dd>
              </div>
            ) : null,
          )}
        </dl>
      </Disclosure>
      {canWrite ? (
        <>
          <ItemSheet
            projectId={projectId}
            roomId={room.id}
            open={dialog === "item"}
            onOpenChange={closeDialog}
          />
          <RoomSheet
            projectId={projectId}
            room={room}
            open={dialog === "edit"}
            onOpenChange={closeDialog}
          />
          <ManageRoomsSheet
            projectId={projectId}
            open={dialog === "manage"}
            onOpenChange={closeDialog}
          />
          <ConfirmDialog
            open={dialog === "archive"}
            title="Archive this room?"
            description="The room disappears from your lists. Its items stay, and you can restore the room later."
            confirmLabel="Archive room"
            pending={archiveRoom.isPending}
            onCancel={() => setDialog(null)}
            onConfirm={() =>
              void run(
                () => archiveRoom.mutateAsync(room.id),
                "Could not archive the room.",
              )
            }
          />
        </>
      ) : null}
    </>
  );
}

/** One room: switcher on top, its renovation items directly below. */
export function RoomWorkspace({
  projectId,
  roomId,
}: {
  projectId: string;
  roomId: string;
}) {
  const { data: me } = useMe();
  const { data: rooms } = useRooms(projectId);
  const { data: room, isLoading, error } = useRoom(projectId, roomId);
  const userId = me?.id;
  const rememberable = room && !room.archived_at ? room.id : undefined;

  useEffect(() => {
    if (rememberable) writeLastRoom(userId, projectId, rememberable);
  }, [projectId, rememberable, userId]);

  return (
    <div className="space-y-5">
      <RoomBar
        projectId={projectId}
        rooms={rooms?.results ?? []}
        currentRoomId={roomId}
      />
      {isLoading ? (
        <LoadingState label="Loading room…" />
      ) : error ? (
        <ErrorState message={apiErrorMessage(error, "Could not load this room.")} />
      ) : room ? (
        <RoomContent key={room.id} projectId={projectId} room={room} />
      ) : (
        <ErrorState message="Room not found." />
      )}
    </div>
  );
}
