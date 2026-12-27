"use client";

import { CircleAlert, Clock } from "lucide-react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { useState } from "react";

import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Field } from "@/components/ui/field";
import { PageHeader } from "@/components/ui/page-header";
import { Select } from "@/components/ui/select";
import { EmptyState, ErrorState, LoadingState } from "@/components/ui/states";
import { TypeIcon } from "@/components/ui/type-icon";
import { PendingUploads } from "@/features/capture";
import { useAdd } from "@/features/capture/add-context";
import {
  AssetSheet,
  AssetUploader,
  PhotoGallery,
  contentUrl,
  useAsset,
  useDeleteAssetLink,
  useOtherFiles,
} from "@/features/media";
import { useOptions } from "@/features/products";
import { getMyMembership, hasCapability, useProject } from "@/features/projects";
import { apiErrorMessage } from "@/features/projects/api";
import { useRooms } from "@/features/requirements";
import { SortPhotos } from "@/features/sorting";
import { usePhotosToSort } from "@/features/sorting/hooks";

import type { PhotoPlace, PlacedPhoto } from "../api";
import { usePhotos } from "../hooks";

const gridClass = "grid grid-cols-2 gap-x-3 gap-y-5 sm:grid-cols-3 lg:grid-cols-4";
const headingClass = "text-section-title font-[620] text-ink";
const ROOM_ITSELF = "The room itself";

const itemText = (place: PhotoPlace) =>
  place.option_name || place.item_name || ROOM_ITSELF;

function placeText(photo: PlacedPhoto): string {
  return photo.places
    .map((place) =>
      [place.room_name || "No room", place.item_name || ROOM_ITSELF, place.option_name]
        .filter(Boolean)
        .join(", "),
    )
    .join("; ");
}

function Picture({ projectId, photo }: { projectId: string; photo: PlacedPhoto }) {
  if (photo.status !== "ready")
    return (
      <span className="flex h-full w-full items-center justify-center bg-plaster text-slate">
        <Clock aria-hidden="true" className="h-6 w-6" strokeWidth={1.75} />
        <span className="sr-only">Processing</span>
      </span>
    );
  return (
    // eslint-disable-next-line @next/next/no-img-element -- authorised private content via proxy
    <img
      src={contentUrl(projectId, photo.asset, "thumb")}
      alt=""
      className="h-full w-full object-cover"
      loading="lazy"
    />
  );
}

const tileClass =
  "group block w-full rounded-card text-left focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blueprint focus-visible:ring-offset-2";

function PhotoTile({
  projectId,
  photo,
  text,
  kind,
  onOpen,
}: {
  projectId: string;
  photo: PlacedPhoto;
  text: string;
  /** The type it belongs to; none for the room itself. */
  kind?: string | null;
  onOpen: () => void;
}) {
  return (
    <button type="button" onClick={onOpen} className={tileClass}>
      <span className="relative block aspect-square overflow-hidden rounded-card border border-line">
        <Picture projectId={projectId} photo={photo} />
        {kind ? (
          <span className="absolute bottom-2 left-2 flex h-9 w-9 items-center justify-center rounded-field bg-surface text-ink">
            <TypeIcon kind={kind} />
          </span>
        ) : null}
      </span>
      <span className="mt-1.5 line-clamp-2 block break-words text-secondary text-ink group-hover:underline">
        {text}
      </span>
    </button>
  );
}

/** Loads the file behind a photo, because only its details need it. */
function OpenPhoto({
  projectId,
  photo,
  onClose,
}: {
  projectId: string;
  photo: PlacedPhoto;
  onClose: () => void;
}) {
  const { data: asset } = useAsset(projectId, photo.asset);
  const { data: project } = useProject(projectId);
  const membership = getMyMembership(project);
  if (!asset) return null;
  return (
    <AssetSheet
      projectId={projectId}
      asset={asset}
      open
      onClose={onClose}
      place={placeText(photo) || undefined}
      canUpload={hasCapability(membership, "media.upload")}
      canCatalog={hasCapability(membership, "catalog.write")}
    />
  );
}

/** A photo from before one place was the rule. Only a person knows which room is right. */
function SeveralRooms({
  projectId,
  photo,
  canChange,
}: {
  projectId: string;
  photo: PlacedPhoto;
  canChange: boolean;
}) {
  const removeLink = useDeleteAssetLink(projectId);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const rooms = [...new Map(photo.places.map((place) => [place.room, place])).values()];

  async function keep(room: string | null) {
    setBusy(true);
    setError(null);
    try {
      for (const place of photo.places.filter((entry) => entry.room !== room)) {
        await removeLink.mutateAsync({ assetId: photo.asset, linkId: place.link });
      }
    } catch (err) {
      setError(apiErrorMessage(err, "Could not change the place."));
    }
    setBusy(false);
  }

  return (
    <li>
      <Card className="flex gap-4 p-4">
        <span className="block h-24 w-24 shrink-0 overflow-hidden rounded-field">
          <Picture projectId={projectId} photo={photo} />
        </span>
        <div className="min-w-0 flex-1 space-y-2">
          <p className="break-words text-secondary text-ink">{placeText(photo)}</p>
          {canChange ? (
            <div className="flex flex-wrap gap-2">
              {rooms.map((place) => (
                <Button
                  key={place.room ?? "none"}
                  variant="secondary"
                  disabled={busy}
                  className="h-auto min-h-11 py-2"
                  onClick={() => void keep(place.room)}
                >
                  Only in {place.room_name || "no room"}
                </Button>
              ))}
            </div>
          ) : null}
          {error ? (
            <p role="alert" className="text-secondary font-medium text-danger">
              {error}
            </p>
          ) : null}
        </div>
      </Card>
    </li>
  );
}

function OtherFiles({ projectId }: { projectId: string }) {
  const { data: project } = useProject(projectId);
  const membership = getMyMembership(project);
  const canUpload = hasCapability(membership, "media.upload");
  const canCatalog = hasCapability(membership, "catalog.write");
  const { data, error, isLoading } = useOtherFiles(projectId, true);
  if (error)
    return <ErrorState message={apiErrorMessage(error, "Could not load the files.")} />;
  if (isLoading || !data) return <LoadingState label="Loading files…" rows={1} />;
  return (
    <>
      <PhotoGallery
        projectId={projectId}
        assets={data}
        canUpload={canUpload}
        canCatalog={canCatalog}
        emptyMessage="No quotes, receipts or other papers yet."
      />
      {canUpload ? <AssetUploader projectId={projectId} papers /> : null}
    </>
  );
}

/** All photos, room by room. What still needs a place comes first. */
export function PhotosPage({ projectId }: { projectId: string }) {
  const router = useRouter();
  const query = useSearchParams();
  const openAdd = useAdd();
  const { data: project } = useProject(projectId);
  const membership = getMyMembership(project);
  const canWrite = hasCapability(membership, "catalog.write");
  const canPlace = canWrite && hasCapability(membership, "media.upload");
  const { data: rooms } = useRooms(projectId);
  const { data: photos, isLoading, error } = usePhotos(projectId);
  const { data: sorting } = usePhotosToSort(projectId, canPlace);
  // Saved in an older version, before a room and a type were asked.
  const { data: drafts } = useOptions(
    projectId,
    { is_draft: true, limit: 200 },
    canWrite,
  );
  const [openPhoto, setOpenPhoto] = useState<string | null>(null);
  const [showOther, setShowOther] = useState(false);

  // In the address, so that a room can lead to its own photos.
  const roomId = query?.get("room") ?? "";
  const all = photos ?? [];
  const suggested = new Set(
    (sorting?.groups ?? []).flatMap((group) => group.photos.map(({ asset }) => asset)),
  );
  const unplaced = all.filter(
    (photo) =>
      photo.state === "unplaced" &&
      (!roomId || photo.taken_for === roomId) &&
      !suggested.has(photo.asset),
  );
  const pictured = new Set(all.map(({ draft }) => draft));
  const bareDrafts = roomId
    ? []
    : (drafts?.results ?? []).filter(
        (draft) => !draft.requirement && !pictured.has(draft.id),
      );
  const several = all.filter(
    (photo) =>
      photo.state === "several_rooms" &&
      (!roomId || photo.places.some((place) => place.room === roomId)),
  );

  const placed = all.filter((photo) => photo.state === "placed");
  const inRoom = (id: string | null) =>
    placed.filter((photo) => photo.places.length > 0 && photo.places[0].room === id);
  const known = rooms?.results ?? [];
  const sections = [
    ...known.map(({ id, name }) => ({ id, name, photos: inRoom(id) })),
    { id: "none", name: "No room", photos: inRoom(null) },
    {
      id: "elsewhere",
      name: "Stores and orders",
      photos: placed.filter((photo) => photo.places.length === 0),
    },
  ].filter((section) => section.photos.length > 0 && (!roomId || section.id === roomId));
  // A room that was archived after its photos were taken.
  const listed = new Set(sections.flatMap((section) => section.photos));
  const rest = roomId ? [] : placed.filter((photo) => !listed.has(photo));

  const names = new Map(known.map(({ id, name }) => [id, name]));
  const place = (photo: PlacedPhoto) =>
    openAdd({
      roomId: photo.taken_for ?? undefined,
      photo: {
        assetId: photo.asset,
        draftId: photo.draft,
        draftName: photo.draft_name,
      },
    });
  const opened = all.find((photo) => photo.asset === openPhoto);
  const nothing =
    unplaced.length +
      bareDrafts.length +
      several.length +
      sections.length +
      rest.length ===
      0 &&
    suggested.size === 0 &&
    !sorting?.waiting;

  const tiles = (list: PlacedPhoto[]) => (
    <ul className={gridClass}>
      {list.map((photo) => (
        <li key={photo.asset} className="min-w-0">
          <PhotoTile
            projectId={projectId}
            photo={photo}
            text={
              photo.places.length > 0
                ? photo.places.map(itemText).join(", ")
                : photo.label || "Photo"
            }
            kind={photo.places[0]?.category_kind}
            onOpen={() => setOpenPhoto(photo.asset)}
          />
        </li>
      ))}
    </ul>
  );

  return (
    <div className="space-y-7">
      <PageHeader title="Photos" />
      {known.length > 0 ? (
        <Field id="photos-room" label="Room" className="max-w-sm">
          <Select
            value={names.has(roomId) ? roomId : ""}
            onChange={(event) =>
              router.replace(
                `/projects/${projectId}/files${
                  event.target.value ? `?room=${event.target.value}` : ""
                }`,
                { scroll: false },
              )
            }
          >
            <option value="">All rooms</option>
            {known.map(({ id, name }) => (
              <option key={id} value={id}>
                {name}
              </option>
            ))}
          </Select>
        </Field>
      ) : null}
      {canWrite ? <PendingUploads projectId={projectId} /> : null}
      {canPlace ? <SortPhotos projectId={projectId} roomId={roomId} /> : null}
      {error ? (
        <ErrorState message={apiErrorMessage(error, "Could not load the photos.")} />
      ) : isLoading || !photos ? (
        <LoadingState label="Loading photos…" />
      ) : (
        <>
          {canWrite && unplaced.length + bareDrafts.length > 0 ? (
            <section
              aria-labelledby="photos-unplaced"
              className="space-y-3 rounded-card bg-rust-tint p-4"
            >
              <h2 id="photos-unplaced" className={headingClass}>
                Without a place{" "}
                <span className="numeric font-normal">
                  {unplaced.length + bareDrafts.length}
                </span>
              </h2>
              <ul className={gridClass}>
                {unplaced.map((photo, index) => (
                  <li key={photo.asset} className="min-w-0 space-y-2">
                    <PhotoTile
                      projectId={projectId}
                      photo={photo}
                      text={
                        photo.draft_name ||
                        (photo.taken_for
                          ? `${names.get(photo.taken_for) ?? "Room"}, type not chosen`
                          : "Room not chosen")
                      }
                      onOpen={() => setOpenPhoto(photo.asset)}
                    />
                    {canPlace ? (
                      <Button
                        className="h-auto min-h-11 w-full px-2 py-2"
                        disabled={photo.status !== "ready"}
                        aria-label={`Choose a place for photo ${index + 1}`}
                        onClick={() => place(photo)}
                      >
                        Choose a place
                      </Button>
                    ) : null}
                  </li>
                ))}
                {bareDrafts.map((draft) => (
                  <li key={draft.id} className="min-w-0 space-y-2">
                    <span className="flex aspect-square w-full items-center justify-center rounded-card border border-line bg-surface text-slate">
                      <TypeIcon kind="other" className="h-11 w-11" />
                    </span>
                    <Link
                      href={`/projects/${projectId}/options/${draft.id}`}
                      className="line-clamp-2 break-words text-secondary text-ink underline-offset-4 hover:underline"
                    >
                      {draft.name}
                    </Link>
                    <Button
                      className="h-auto min-h-11 w-full px-2 py-2"
                      aria-label={`Choose a place for ${draft.name}`}
                      onClick={() =>
                        openAdd({
                          photo: {
                            assetId: "",
                            draftId: draft.id,
                            draftName: draft.name,
                          },
                        })
                      }
                    >
                      Choose a place
                    </Button>
                  </li>
                ))}
              </ul>
            </section>
          ) : null}
          {several.length > 0 && canWrite ? (
            <section aria-labelledby="photos-several" className="space-y-3">
              <h2
                id="photos-several"
                className={`flex items-center gap-2 ${headingClass}`}
              >
                <CircleAlert
                  aria-hidden="true"
                  className="h-5 w-5 text-rust"
                  strokeWidth={1.75}
                />
                In more than one room
              </h2>
              <p className="text-secondary text-slate">
                A photo has one place. Choose the room each of these belongs to.
              </p>
              <ul className="grid grid-cols-1 gap-3 md:grid-cols-2">
                {several.map((photo) => (
                  <SeveralRooms
                    key={photo.asset}
                    projectId={projectId}
                    photo={photo}
                    canChange={canPlace}
                  />
                ))}
              </ul>
            </section>
          ) : null}
          {sections.map((section) => (
            <section
              key={section.id}
              aria-labelledby={`photos-${section.id}`}
              className="space-y-3"
            >
              <h2 id={`photos-${section.id}`} className={headingClass}>
                {section.name}{" "}
                <span className="numeric font-normal text-slate">
                  {section.photos.length}
                </span>
              </h2>
              {tiles(section.photos)}
            </section>
          ))}
          {rest.length > 0 ? (
            <section aria-labelledby="photos-archived" className="space-y-3">
              <h2 id="photos-archived" className={headingClass}>
                Archived rooms
              </h2>
              {tiles(rest)}
            </section>
          ) : null}
          {nothing ? (
            <EmptyState
              message={
                roomId
                  ? "No photos of this room yet."
                  : canPlace
                    ? "No photos yet. Press Add to take the first one."
                    : "No photos have been shared with you yet."
              }
            />
          ) : null}
        </>
      )}
      <div className="space-y-4 border-t border-line pt-4">
        <Button
          variant="ghost"
          aria-expanded={showOther}
          onClick={() => setShowOther(!showOther)}
        >
          {showOther ? "Hide" : "Show"} quotes, receipts and other files
        </Button>
        {showOther ? <OtherFiles projectId={projectId} /> : null}
      </div>
      {opened ? (
        <OpenPhoto
          projectId={projectId}
          photo={opened}
          onClose={() => setOpenPhoto(null)}
        />
      ) : null}
    </div>
  );
}
