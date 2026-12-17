"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import Link from "next/link";
import { useEffect, useId, useRef, useState } from "react";
import { useForm } from "react-hook-form";

import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { ConfirmDialog } from "@/features/projects/components/confirm-dialog";
import {
  EmptyState,
  ErrorState,
  LoadingState,
} from "@/features/projects/components/states";
import {
  AssetUploader,
  PhotoGallery,
  contentUrl,
  isImageAsset,
  useAssetsForTarget,
  type MediaAsset,
} from "@/features/media";
import {
  getMyMembership,
  hasCapability,
  useProject,
} from "@/features/projects";
import { RequirementCreateDialog } from "./requirements";

import { apiErrorMessage, type Room } from "../api";
import {
  useArchiveRoom,
  useCreateRoom,
  useRequirements,
  useRestoreRoom,
  useRoom,
  useRooms,
  useUpdateRoom,
} from "../hooks";
import { roomSchema, roomTypes, type RoomValues } from "../schemas";

const selectClass =
  "flex h-11 w-full rounded-md border border-neutral-300 bg-white px-3 py-2 text-sm focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-neutral-900";

function RoomForm({
  projectId,
  initial,
  roomId,
  onDone,
}: {
  projectId: string;
  initial?: RoomValues;
  roomId?: string;
  onDone?: () => void;
}) {
  const createRoom = useCreateRoom(projectId);
  const updateRoom = useUpdateRoom(projectId);
  const [formError, setFormError] = useState<string | null>(null);
  const {
    register,
    handleSubmit,
    formState: { errors, isSubmitting },
  } = useForm<RoomValues>({
    resolver: zodResolver(roomSchema),
    defaultValues: initial ?? {
      name: "",
      room_type: "other",
      level: "",
      description: "",
      internal_notes: "",
    },
  });

  async function onSubmit(values: RoomValues) {
    setFormError(null);
    const body = {
      name: values.name.trim(),
      room_type: values.room_type,
      level: values.level?.trim() || "",
      description: values.description?.trim() || "",
      internal_notes: values.internal_notes?.trim() || "",
    };
    try {
      if (roomId) {
        await updateRoom.mutateAsync({
          id: roomId,
          body: body as unknown as Room,
        });
      } else {
        await createRoom.mutateAsync(body as unknown as Room);
      }
      onDone?.();
    } catch (err) {
      setFormError(apiErrorMessage(err, "Could not save the room."));
    }
  }

  return (
    <form
      className="mt-3 space-y-3"
      noValidate
      onSubmit={handleSubmit(onSubmit)}
    >
      <div className="space-y-1">
        <Label htmlFor={roomId ? "room-name-edit" : "room-name"}>
          Room name
        </Label>
        <Input
          id={roomId ? "room-name-edit" : "room-name"}
          {...register("name")}
        />
        {errors.name ? (
          <p className="text-sm text-red-700">{errors.name.message}</p>
        ) : null}
      </div>
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
        <div className="space-y-1">
          <Label htmlFor={roomId ? "room-type-edit" : "room-type"}>
            Room type
          </Label>
          <select
            id={roomId ? "room-type-edit" : "room-type"}
            className={selectClass}
            {...register("room_type")}
          >
            {roomTypes.map((t) => (
              <option key={t} value={t}>
                {t.replaceAll("_", " ")}
              </option>
            ))}
          </select>
        </div>
        <div className="space-y-1">
          <Label htmlFor={roomId ? "room-level-edit" : "room-level"}>
            Level (optional)
          </Label>
          <Input
            id={roomId ? "room-level-edit" : "room-level"}
            maxLength={40}
            {...register("level")}
          />
          {errors.level ? (
            <p className="text-sm text-red-700">{errors.level.message}</p>
          ) : null}
        </div>
      </div>
      <div className="space-y-1">
        <Label htmlFor={roomId ? "room-description-edit" : "room-description"}>
          Description (optional)
        </Label>
        <Input
          id={roomId ? "room-description-edit" : "room-description"}
          {...register("description")}
        />
      </div>
      <div className="space-y-1">
        <Label htmlFor={roomId ? "room-notes-edit" : "room-notes"}>
          Internal notes (optional)
        </Label>
        <Input
          id={roomId ? "room-notes-edit" : "room-notes"}
          {...register("internal_notes")}
        />
      </div>
      {formError ? (
        <p role="alert" className="text-sm text-red-700">
          {formError}
        </p>
      ) : null}
      <Button type="submit" disabled={isSubmitting}>
        {roomId ? "Save room" : "Create room"}
      </Button>
    </form>
  );
}

function RoomCard({
  projectId,
  room,
  canWrite,
  onArchive,
}: {
  projectId: string;
  room: Room;
  canWrite: boolean;
  onArchive: () => void;
}) {
  const { assets } = useAssetsForTarget(projectId, "room", room.id);
  const photo = assets.find(
    (asset: MediaAsset) => asset.status === "ready" && isImageAsset(asset),
  );

  return (
    <Card className="h-full transition-colors duration-150 hover:border-emerald-800/40 motion-reduce:transition-none">
      <div className="flex items-start gap-4">
        {photo ? (
          // eslint-disable-next-line @next/next/no-img-element -- authorised private content via proxy
          <img
            src={contentUrl(projectId, photo.id, "thumb")}
            alt={photo.label || `${room.name} photo`}
            className="h-24 w-28 shrink-0 rounded-md object-cover"
            loading="lazy"
          />
        ) : null}
        <div className="min-w-0 flex-1">
          <Link
            className="rounded-sm font-medium text-neutral-900 underline decoration-neutral-300 underline-offset-4 hover:decoration-emerald-900 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-emerald-900"
            href={`/projects/${projectId}/rooms/${room.id}`}
          >
            {room.name}
          </Link>
          <p className="mt-2 text-sm capitalize text-neutral-600">
            {(room.room_type ?? "").replaceAll("_", " ")}
            {room.level ? ` · ${room.level}` : ""}
          </p>
          {room.description ? (
            <p className="mt-2 line-clamp-2 text-sm text-neutral-700">
              {room.description}
            </p>
          ) : null}
        </div>
      </div>
      {canWrite ? (
        <div className="mt-4 border-t border-neutral-100 pt-3">
          <Button variant="outline" size="sm" onClick={onArchive}>
            Archive room
          </Button>
        </div>
      ) : null}
    </Card>
  );
}

export function RoomsList({ projectId }: { projectId: string }) {
  const { data: project } = useProject(projectId);
  const canWrite = hasCapability(getMyMembership(project), "catalog.write");
  const { data, isLoading, error } = useRooms(projectId);
  const archiveRoom = useArchiveRoom(projectId);
  const [createOpen, setCreateOpen] = useState(false);
  const [confirmId, setConfirmId] = useState<string | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);

  if (isLoading) return <LoadingState label="Loading rooms…" />;
  if (error)
    return (
      <ErrorState message={apiErrorMessage(error, "Could not load rooms.")} />
    );
  const rooms = data?.results ?? [];

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h2 className="text-xl font-semibold">Rooms</h2>
          <p className="mt-1 text-sm text-neutral-600">
            Choose a room to see its renovation items and progress.
          </p>
        </div>
        <span className="text-sm text-neutral-600">{rooms.length} rooms</span>
      </div>
      {rooms.length === 0 ? (
        <EmptyState message="No rooms yet. Create a room to start planning." />
      ) : (
        <ul className="grid grid-cols-1 gap-3 sm:grid-cols-2">
          {rooms.map((room) => (
            <li key={room.id}>
              <RoomCard
                projectId={projectId}
                room={room}
                canWrite={canWrite}
                onArchive={() => setConfirmId(room.id)}
              />
            </li>
          ))}
        </ul>
      )}
      {actionError ? (
        <p role="alert" className="text-sm text-red-700">
          {actionError}
        </p>
      ) : null}
      {canWrite ? (
        <div className="flex justify-center border-t border-neutral-200 pt-4">
          <Button
            className="w-full sm:w-auto"
            onClick={() => setCreateOpen(true)}
          >
            Create a room
          </Button>
        </div>
      ) : null}
      <RoomCreateDialog
        projectId={projectId}
        open={createOpen}
        onClose={() => setCreateOpen(false)}
      />
      <ConfirmDialog
        open={confirmId !== null}
        title="Archive this room?"
        description="Archiving hides this room from lists and choices. Existing requirements keep their room. You can restore it later."
        confirmLabel="Archive room"
        pending={archiveRoom.isPending}
        onCancel={() => setConfirmId(null)}
        onConfirm={async () => {
          if (!confirmId) return;
          setActionError(null);
          try {
            await archiveRoom.mutateAsync(confirmId);
            setConfirmId(null);
          } catch (err) {
            setConfirmId(null);
            setActionError(apiErrorMessage(err, "Could not archive the room."));
          }
        }}
      />
    </div>
  );
}

export function RoomDetail({
  projectId,
  roomId,
}: {
  projectId: string;
  roomId: string;
}) {
  const { data: project } = useProject(projectId);
  const canWrite = hasCapability(getMyMembership(project), "catalog.write");
  const { data: room, isLoading, error } = useRoom(projectId, roomId);
  const {
    data: itemsData,
    isLoading: itemsLoading,
    error: itemsError,
  } = useRequirements(projectId, {
    room: roomId,
    ordering: "name",
    limit: 200,
  });
  const canUpload = hasCapability(getMyMembership(project), "media.upload");
  const { assets: roomAssets } = useAssetsForTarget(projectId, "room", roomId);
  const archiveRoom = useArchiveRoom(projectId);
  const restoreRoom = useRestoreRoom(projectId);
  const [confirmArchive, setConfirmArchive] = useState(false);
  const [confirmRestore, setConfirmRestore] = useState(false);
  const [actionError, setActionError] = useState<string | null>(null);
  const [createItemOpen, setCreateItemOpen] = useState(false);

  if (isLoading) return <LoadingState label="Loading room…" />;
  if (error)
    return (
      <ErrorState
        message={apiErrorMessage(error, "Could not load this room.")}
      />
    );
  if (!room) return <ErrorState message="Room not found." />;

  const archived = Boolean(room.archived_at);
  return (
    <div className="space-y-4">
      <h2 className="text-xl font-semibold">{room.name}</h2>
      <Card>
        <dl className="space-y-1 text-sm">
          <div>
            <dt className="font-medium">Type</dt>
            <dd>{(room.room_type ?? "").replaceAll("_", " ")}</dd>
          </div>
          {room.level ? (
            <div>
              <dt className="font-medium">Level</dt>
              <dd>{room.level}</dd>
            </div>
          ) : null}
          {room.description ? (
            <div>
              <dt className="font-medium">Description</dt>
              <dd>{room.description}</dd>
            </div>
          ) : null}
          {room.internal_notes ? (
            <div>
              <dt className="font-medium">Internal notes</dt>
              <dd>{room.internal_notes}</dd>
            </div>
          ) : null}
        </dl>
        {canWrite ? (
          <div className="mt-4 flex flex-wrap gap-2">
            {archived ? (
              <Button variant="outline" onClick={() => setConfirmRestore(true)}>
                Restore room
              </Button>
            ) : (
              <Button variant="outline" onClick={() => setConfirmArchive(true)}>
                Archive room
              </Button>
            )}
          </div>
        ) : null}
        {actionError ? (
          <p role="alert" className="mt-2 text-sm text-red-700">
            {actionError}
          </p>
        ) : null}
      </Card>
      <div className="space-y-3">
        <div className="flex flex-wrap items-end justify-between gap-3">
          <div>
            <h3 className="text-lg font-semibold">Renovation items</h3>
            <p className="mt-1 text-sm text-neutral-600">
              Track what this room needs, then compare product alternatives for
              each item.
            </p>
          </div>
          <span className="text-sm text-neutral-600">
            {itemsData?.count ?? 0} items
          </span>
        </div>
        {itemsLoading ? (
          <LoadingState label="Loading room items…" />
        ) : itemsError ? (
          <ErrorState
            message={apiErrorMessage(itemsError, "Could not load room items.")}
          />
        ) : (itemsData?.results.length ?? 0) === 0 ? (
          <EmptyState message="No renovation items in this room yet." />
        ) : (
          <ul className="grid grid-cols-1 gap-3 sm:grid-cols-2">
            {(itemsData?.results ?? []).map((item) => (
              <li key={item.id}>
                <Card>
                  <Link
                    className="font-medium underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-neutral-900"
                    href={`/projects/${projectId}/requirements/${item.id}`}
                  >
                    {item.name}
                  </Link>
                  <p className="mt-2 text-sm text-neutral-600">
                    {String(item.status).replaceAll("_", " ")} · {item.priority}{" "}
                    · {item.quantity} {item.unit}
                  </p>
                  <p className="mt-2 text-sm text-neutral-600">
                    View alternatives and details
                  </p>
                </Card>
              </li>
            ))}
          </ul>
        )}
        {canWrite && !archived ? (
          <div className="flex justify-center border-t border-neutral-200 pt-4">
            <Button
              className="w-full sm:w-auto"
              onClick={() => setCreateItemOpen(true)}
            >
              Add renovation item
            </Button>
          </div>
        ) : null}
        <RequirementCreateDialog
          projectId={projectId}
          roomId={roomId}
          open={createItemOpen}
          onClose={() => setCreateItemOpen(false)}
        />
      </div>
      <div className="space-y-3">
        <h3 className="font-semibold">Photos and files</h3>
        <PhotoGallery
          projectId={projectId}
          assets={roomAssets}
          canUpload={canUpload}
          canCatalog={canWrite}
          emptyMessage="No files linked to this room yet."
        />
        {canUpload && canWrite && !archived ? (
          <AssetUploader
            projectId={projectId}
            linkType="room"
            linkId={roomId}
          />
        ) : null}
      </div>
      {canWrite && !archived ? (
        <Card>
          <h3 className="font-semibold">Edit room</h3>
          <RoomForm
            projectId={projectId}
            roomId={room.id}
            initial={{
              name: room.name,
              room_type: (room.room_type ?? "other") as RoomValues["room_type"],
              level: room.level ?? "",
              description: room.description ?? "",
              internal_notes: room.internal_notes ?? "",
            }}
          />
        </Card>
      ) : null}
      <ConfirmDialog
        open={confirmArchive}
        title="Archive this room?"
        description="Archiving hides this room. You can restore it later."
        confirmLabel="Archive room"
        pending={archiveRoom.isPending}
        onCancel={() => setConfirmArchive(false)}
        onConfirm={async () => {
          setActionError(null);
          try {
            await archiveRoom.mutateAsync(room.id);
            setConfirmArchive(false);
          } catch (err) {
            setConfirmArchive(false);
            setActionError(apiErrorMessage(err, "Could not archive the room."));
          }
        }}
      />
      <ConfirmDialog
        open={confirmRestore}
        title="Restore this room?"
        description="Restoring makes this room available again."
        confirmLabel="Restore room"
        pending={restoreRoom.isPending}
        onCancel={() => setConfirmRestore(false)}
        onConfirm={async () => {
          setActionError(null);
          try {
            await restoreRoom.mutateAsync(room.id);
            setConfirmRestore(false);
          } catch (err) {
            setConfirmRestore(false);
            setActionError(apiErrorMessage(err, "Could not restore the room."));
          }
        }}
      />
    </div>
  );
}

function RoomCreateDialog({
  projectId,
  open,
  onClose,
}: {
  projectId: string;
  open: boolean;
  onClose: () => void;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  const uid = useId().replace(/:/g, "");
  const titleId = `${uid}-create-room-title`;
  const descriptionId = `${uid}-create-room-description`;

  useEffect(() => {
    const dialog = ref.current;
    if (!dialog) return;
    if (open && !dialog.open) dialog.showModal();
    if (!open && dialog.open) dialog.close();
  }, [open]);

  return (
    <dialog
      ref={ref}
      aria-labelledby={titleId}
      aria-describedby={descriptionId}
      className="w-[calc(100%-2rem)] max-h-[calc(100%-2rem)] max-w-2xl overflow-y-auto rounded-lg border border-neutral-200 bg-white p-5 shadow-lg backdrop:bg-black/40"
      onCancel={(event) => {
        event.preventDefault();
        onClose();
      }}
      onClose={() => {
        if (open) onClose();
      }}
    >
      <div className="flex items-start justify-between gap-4">
        <div>
          <h2 id={titleId} className="text-lg font-semibold">
            Create a room
          </h2>
          <p id={descriptionId} className="mt-1 text-sm text-neutral-600">
            Add a room to this project.
          </p>
        </div>
        <Button type="button" variant="outline" onClick={onClose}>
          Close
        </Button>
      </div>
      <RoomForm projectId={projectId} onDone={onClose} />
    </dialog>
  );
}
