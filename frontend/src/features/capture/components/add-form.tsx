"use client";

import { useQueryClient } from "@tanstack/react-query";
import { useId, useRef, useState } from "react";

import { Button } from "@/components/ui/button";
import { ChipGroup } from "@/components/ui/chip-group";
import { Combobox } from "@/components/ui/combobox";
import { Field } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { ErrorState, LoadingState } from "@/components/ui/states";
import { Textarea } from "@/components/ui/textarea";
import { contentUrl } from "@/features/media/api";
import { PhotoPicker, type PickedPhoto } from "@/features/media/components/photo-picker";
import { PhotoReader, useCanRead, type OcrSuggestion } from "@/features/ocr";
import {
  BarcodeField,
  captureSchema,
  useOption,
  type ProductOption,
} from "@/features/products";
import {
  getMyMembership,
  hasCapability,
  useProject,
  type ProjectDetail,
} from "@/features/projects";
import { apiErrorMessage } from "@/features/projects/api";
import {
  RoomStarter,
  useCategories,
  useDashboard,
  useRequirement,
  useRoomItems,
  useRooms,
  type Category,
  type Room,
} from "@/features/requirements";
import { StoreSheet, useSuppliers } from "@/features/suppliers";
import { ApiError } from "@/lib/api/client";
import { todayIso } from "@/lib/dates";

import type { AddStart } from "../add-context";
import { NO_ROOM, ROOM_ITSELF, roomOptions, typeOptions } from "../place-options";
import { useCaptureQueue } from "../queue";
import {
  isTemporary,
  newCaptureId,
  newProgress,
  sendCapture,
  type Capture,
  type CapturePlace,
  type SentCapture,
} from "../send";

export interface AddResult {
  /** What happened, in one sentence. */
  message: string;
  /** The item to show next; empty for loose photos or while it waits for a connection. */
  itemId: string;
  /** The photos wait under Photos. */
  photosWaiting: boolean;
}

interface AddFormProps {
  projectId: string;
  start: AddStart;
  onSaved: (result: AddResult) => void;
}

/** What can be typed in; everything here is optional. */
interface Details {
  name: string;
  itemName: string;
  amount: string;
  currency: string;
  supplierId: string;
  barcode: string;
  description: string;
}
type DetailErrors = Partial<Record<keyof Details, string>>;

const SERVER_FIELDS: Record<string, keyof Details> = {
  name: "name",
  description: "description",
  barcode: "barcode",
  supplier: "supplierId",
  amount: "amount",
  currency: "currency",
};
const SCHEMA_FIELDS: Record<string, keyof Details> = {
  price_amount: "amount",
  price_currency: "currency",
  supplier_id: "supplierId",
  barcode: "barcode",
  name: "name",
};

const DIFFERENT = "different";

function AddFields({
  projectId,
  start,
  onSaved,
  project,
  rooms,
  categories,
  hasLooseItems,
  startItemCategory,
  draft,
}: AddFormProps & {
  project: ProjectDetail;
  rooms: Room[];
  categories: Category[];
  hasLooseItems: boolean;
  startItemCategory: string;
  draft?: ProductOption;
}) {
  // Two forms can be on one page, so field ids must differ.
  const uid = `add-${useId().replace(/:/g, "")}`;
  const queryClient = useQueryClient();
  const queue = useCaptureQueue();
  const membership = getMyMembership(project);
  const canUpload = hasCapability(membership, "media.upload");
  const canViewStores = hasCapability(membership, "internal.view");
  const canRead = useCanRead(projectId);

  const placing = start.photo;
  const [photos, setPhotos] = useState<PickedPhoto[]>([]);
  const [show, setShow] = useState("one");
  const [roomId, setRoomId] = useState(
    start.roomId ?? (rooms.length === 1 && !hasLooseItems ? rooms[0].id : ""),
  );
  const [typeId, setTypeId] = useState(startItemCategory);
  const [itemChoice, setItemChoice] = useState<string | null>(start.itemId ?? null);
  const [showAll, setShowAll] = useState(false);
  const [typesOpen, setTypesOpen] = useState(false);
  const [storesOpen, setStoresOpen] = useState(false);
  const [addingStore, setAddingStore] = useState(false);
  const [details, setDetails] = useState<Details>({
    name: draft?.name ?? "",
    itemName: "",
    amount: "",
    currency: project.currency ?? "",
    supplierId: start.supplierId ?? "",
    barcode: draft?.barcode ?? "",
    description: draft?.description ?? "",
  });
  const [errors, setErrors] = useState<DetailErrors>({});
  const [formError, setFormError] = useState<string | null>(null);
  const [saving, setSaving] = useState<string | null>(null);
  // What the server already confirmed when a save was rejected half way.
  const unfinished = useRef<Capture | null>(null);

  const { data: stores } = useSuppliers(
    projectId,
    { ordering: "name", limit: 200 },
    canViewStores && !start.visitId,
  );
  const { data: roomItems } = useRoomItems(
    projectId,
    roomId === NO_ROOM ? { unassigned: true } : { room: roomId },
    Boolean(roomId),
  );

  const hasPhoto = photos.length > 0 || Boolean(placing?.assetId);
  const different = photos.length > 1 && show === DIFFERENT;
  const room = rooms.find((entry) => entry.id === roomId);
  const items = roomItems?.results ?? [];
  const { options: types, hidden } = typeOptions({
    room,
    items,
    categories,
    withPhoto: hasPhoto && !draft,
    showAll,
  });
  const type = types.find((option) => option.value === typeId);
  const forRoom = typeId === ROOM_ITSELF && hasPhoto;
  const sameType = items.filter((item) => item.category === typeId);
  // Without a choice it goes to the item that is still open.
  const item =
    itemChoice === ""
      ? undefined
      : (sameType.find((entry) => entry.id === itemChoice) ??
        sameType.find((entry) => ["needs_decision", "other"].includes(entry.group)) ??
        sameType[0]);
  const isNewItem = Boolean(typeId) && !forRoom && !item;
  const typeName =
    type?.label ?? categories.find((category) => category.id === typeId)?.name ?? "";
  const roomName = room?.name ?? "";
  const placeName = forRoom
    ? roomName
    : [roomName, item?.name || details.itemName.trim() || typeName]
        .filter(Boolean)
        .join(", ");
  const placeKnown =
    Boolean(roomId) && (different || forRoom || Boolean(typeId && roomItems));

  const change = (update: Partial<Details>) => {
    setDetails((current) => ({ ...current, ...update }));
    setErrors((current) => {
      const next = { ...current };
      for (const key of Object.keys(update) as (keyof Details)[]) delete next[key];
      return next;
    });
  };

  function chooseRoom(next: string) {
    if (next !== roomId) {
      setTypeId("");
      setItemChoice(null);
      setShowAll(false);
    }
    setRoomId(next);
    if (!different && (next !== roomId || !typeId)) setTypesOpen(true);
  }

  function capture(
    as: CapturePlace["as"],
    blobs: Blob[],
    extra: Partial<Capture> = {},
  ): Capture {
    const withDetails = as === "alternative";
    const place: CapturePlace = {
      roomId: roomId === NO_ROOM ? "" : roomId,
      categoryId: as === "alternative" || as === "item" ? (item ? "" : typeId) : "",
      itemName: isNewItem ? details.itemName.trim() : "",
      as,
    };
    return {
      // A new id after a rejection: the corrected request is a different one.
      id: newCaptureId(),
      projectId,
      visitId: start.visitId ?? "",
      photo: blobs[0] ?? null,
      morePhotos: blobs.slice(1),
      uploadedPhotoId: draft ? undefined : placing?.assetId,
      place,
      title: placeName || "Photo",
      progress: newProgress(),
      fields: {
        name: withDetails ? details.name.trim() : "",
        description: withDetails ? details.description.trim() : "",
        barcode: withDetails ? details.barcode.trim() : "",
        requirementId: as === "alternative" ? (item?.id ?? "") : "",
        supplierId: withDetails ? details.supplierId : "",
        amount: withDetails ? details.amount.trim() : "",
        currency: (details.currency || project.currency || "").toUpperCase(),
        taxBasis: project.price_basis ?? "inclusive",
        capturedOn: todayIso(),
      },
      ...extra,
    };
  }

  /** Continue a rejected save instead of repeating the part that worked. */
  function resume(next: Capture): Capture {
    const before = unfinished.current;
    if (!before || before.place?.as !== next.place?.as) {
      if (draft) {
        next.progress.optionId = draft.id;
        next.progress.textChanged = true;
      }
      return next;
    }
    const progress = {
      ...before.progress,
      textChanged: Boolean(before.progress.optionId),
    };
    if (JSON.stringify(before.place) !== JSON.stringify(next.place))
      progress.itemId = null;
    if (before.photo !== next.photo) progress.photoSent = false;
    const more = next.morePhotos ?? [];
    if (more.some((photo, index) => photo !== before.morePhotos?.[index])) {
      progress.morePhotosSent = 0;
    }
    if (before.fields.supplierId !== next.fields.supplierId) {
      progress.offerId = null;
      progress.priceSent = false;
    }
    return { ...next, progress };
  }

  /** Sends it now, or keeps it on this device while there is no connection. */
  async function send(first: Capture): Promise<SentCapture | null> {
    let current = first;
    try {
      return await sendCapture(first, {
        onStep: (next) => {
          current = next;
        },
        onPhotoProgress: (percent) => setSaving(`Uploading photo: ${percent}%`),
      });
    } catch (error) {
      const signedOut = error instanceof ApiError && error.status === 401;
      unfinished.current = current;
      if (!isTemporary(error) && !signedOut) throw error;
      try {
        await queue.add(current, signedOut ? "Sign in again to upload this." : null);
      } catch (keepError) {
        throw new Error(
          `Not saved: the upload failed and this device could not keep it. ${
            keepError instanceof Error ? keepError.message : ""
          } Your entries are still here.`,
        );
      }
      return null;
    }
  }

  function showRejection(error: unknown) {
    const other: string[] = [];
    const marked: DetailErrors = {};
    if (error instanceof ApiError) {
      for (const [key, messages] of Object.entries(error.details)) {
        const field = SERVER_FIELDS[key];
        const message = Array.isArray(messages) ? messages.join(" ") : String(messages);
        if (field) marked[field] = message;
        else other.push(message);
      }
    }
    setErrors(marked);
    setFormError(
      other.join(" ") ||
        (Object.keys(marked).length > 0
          ? "Not saved yet. Check the marked field."
          : error instanceof ApiError || !(error instanceof Error)
            ? apiErrorMessage(error, "Could not save this.")
            : error.message),
    );
  }

  function isValid(): boolean {
    const result = captureSchema.safeParse({
      name: details.name,
      description: details.description,
      barcode: details.barcode,
      supplier_id: details.supplierId,
      price_amount: details.amount.trim(),
      price_currency: details.currency,
    });
    if (result.success) return true;
    const found: DetailErrors = {};
    for (const issue of result.error.issues) {
      const field = SCHEMA_FIELDS[String(issue.path[0])];
      if (field) found[field] ??= issue.message;
    }
    setErrors(found);
    return false;
  }

  async function finish(work: () => Promise<AddResult>) {
    setSaving("Saving…");
    setFormError(null);
    try {
      const result = await work();
      void queryClient.invalidateQueries({ queryKey: ["projects", projectId] });
      onSaved(result);
    } catch (error) {
      showRejection(error);
      setSaving(null);
    }
  }

  const kept = (what: string) =>
    `${what} is saved on this device. Uploading when connection returns.`;

  function savePlace() {
    if (!forRoom && !isValid()) return;
    const typed =
      details.name.trim() ||
      details.amount ||
      details.barcode ||
      details.description.trim();
    // Only a room and a type: something to choose later, nothing to compare yet.
    const planned = isNewItem && !hasPhoto && !draft && !typed && !details.supplierId;
    const as = forRoom ? "room" : planned ? "item" : "alternative";
    const blobs = photos.map(({ blob }) => blob);
    return finish(async () => {
      const sent = await send(resume(capture(as, blobs)));
      const what = details.name.trim() || (forRoom ? "Photo" : typeName);
      const where = roomName ? ` in ${roomName}` : "";
      return {
        message: !sent
          ? kept(placeName || what)
          : planned
            ? `${details.itemName.trim() || typeName} added to ${roomName}.`
            : `${what} saved${where}.`,
        itemId: sent?.itemId ?? "",
        photosWaiting: false,
      };
    });
  }

  function saveForLater() {
    return finish(async () => {
      const sent = await send(
        capture(
          "later",
          photos.map(({ blob }) => blob),
          {
            title: roomName ? `Photo for ${roomName}` : "Photo",
          },
        ),
      );
      const what = photos.length === 1 ? "Photo" : `${photos.length} photos`;
      return {
        message: sent ? `${what} saved under Photos, without a place.` : kept(what),
        itemId: "",
        photosWaiting: true,
      };
    });
  }

  /** Every photo becomes its own entry under Photos, for this room only. */
  function saveDifferent() {
    return finish(async () => {
      let waiting = 0;
      for (const [index, photo] of photos.entries()) {
        setSaving(`Uploading ${index + 1} of ${photos.length}…`);
        const sent = await send(
          capture("later", [photo.blob], {
            visitId: "",
            title: `Photo for ${roomName}`,
            ...(canRead
              ? { sort: { takenAt: new Date(photo.takenAt).toISOString() } }
              : {}),
          }),
        );
        if (!sent) waiting += 1;
        // A later refusal must not send the first photos again.
        setPhotos((current) => current.filter((entry) => entry !== photo));
      }
      return {
        message: waiting
          ? kept(`${waiting} of ${photos.length} photos`)
          : `${photos.length} photos saved in ${roomName}. Choose their types under Photos.`,
        itemId: "",
        photosWaiting: true,
      };
    });
  }

  function applySuggestion({ values }: OcrSuggestion) {
    change({
      ...(values.name ? { name: values.name } : {}),
      ...(values.barcode ? { barcode: values.barcode } : {}),
      ...(values.amount ? { amount: values.amount } : {}),
      ...(values.currency ? { currency: values.currency } : {}),
    });
  }

  if (rooms.length === 0 && !hasLooseItems) {
    return (
      <div className="space-y-4">
        <p className="text-body text-ink">
          Everything belongs to a room. Add your rooms first.
        </p>
        <RoomStarter projectId={projectId} framed={false} />
      </div>
    );
  }

  const basis = project.price_basis === "exclusive" ? "without tax" : "with tax";
  const nextNumber = (item?.alternatives ?? 0) + 1;
  const showDetails = Boolean(typeId) && !forRoom && !different;
  return (
    <>
      <form
        className="space-y-5"
        noValidate
        onSubmit={(event) => {
          event.preventDefault();
          if (placeKnown && !saving) void (different ? saveDifferent() : savePlace());
        }}
      >
        {placing?.assetId ? (
          // eslint-disable-next-line @next/next/no-img-element -- served by the app itself
          <img
            src={contentUrl(projectId, placing.assetId, "display")}
            alt="The photo to place"
            className="max-h-56 w-full rounded-field bg-plaster object-contain"
          />
        ) : placing ? null : canUpload ? (
          <PhotoPicker photos={photos} onChange={setPhotos} />
        ) : (
          <p className="text-secondary text-slate">Your role cannot upload photos.</p>
        )}
        {photos.length > 1 ? (
          <ChipGroup
            label="These photos show"
            options={[
              { value: "one", label: "One product" },
              { value: DIFFERENT, label: "Different products" },
            ]}
            value={show}
            onChange={setShow}
          />
        ) : null}
        <Combobox
          id={`${uid}-room`}
          label="Room"
          options={roomOptions(rooms, hasLooseItems)}
          value={roomId}
          onValueChange={chooseRoom}
          placeholder="Choose a room"
          searchPlaceholder="Search rooms"
        />
        {different ? (
          <p className="text-secondary text-slate">
            {canRead
              ? "The app reads the labels and suggests a type for each photo. You confirm them under Photos."
              : "The photos wait under Photos, where you choose a type for each of them."}
          </p>
        ) : (
          <Combobox
            id={`${uid}-type`}
            label="Type"
            options={types}
            value={typeId}
            onValueChange={(next) => {
              setTypeId(next);
              setItemChoice(null);
            }}
            open={typesOpen}
            onOpenChange={setTypesOpen}
            disabled={!roomId}
            placeholder={roomId ? "Choose a type" : "Choose a room first"}
            searchPlaceholder="Search types"
            more={
              hidden > 0
                ? { label: "Show all types", onSelect: () => setShowAll(true) }
                : undefined
            }
          />
        )}
        {showDetails && sameType.length > 0 ? (
          <ChipGroup
            label="Add it as"
            options={[
              ...sameType.map((entry) => ({
                value: entry.id,
                label:
                  sameType.length > 1 || entry.name !== entry.category_name
                    ? `${entry.name}: alternative ${entry.alternatives + 1}`
                    : `Alternative ${entry.alternatives + 1}`,
              })),
              ...(room ? [{ value: "", label: "Separate item" }] : []),
            ]}
            value={item?.id ?? ""}
            onChange={setItemChoice}
          />
        ) : null}
        {showDetails && isNewItem && sameType.length > 0 ? (
          <Field
            id={`${uid}-item-name`}
            label="Name of the item (optional)"
            hint="To tell them apart, such as Ceiling."
          >
            <Input
              maxLength={200}
              autoComplete="off"
              value={details.itemName}
              onChange={(event) => change({ itemName: event.target.value })}
            />
          </Field>
        ) : null}
        {showDetails ? (
          <>
            {photos.length > 0 ? (
              <PhotoReader
                projectId={projectId}
                photo={photos[photos.length - 1].blob}
                target="product"
                kinds={canViewStores ? ["name", "price", "barcode"] : ["name", "barcode"]}
                onUse={applySuggestion}
              />
            ) : null}
            {canViewStores && !draft ? (
              <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
                <Field
                  id={`${uid}-price`}
                  label="Price (optional)"
                  hint={`${details.currency.toUpperCase()} for one unit, ${basis}.`}
                  error={errors.amount}
                >
                  <Input
                    inputMode="decimal"
                    autoComplete="off"
                    value={details.amount}
                    onChange={(event) => change({ amount: event.target.value })}
                  />
                </Field>
                {start.visitId ? null : (
                  <Combobox
                    id={`${uid}-store`}
                    label="Store (optional)"
                    options={[
                      { value: "", label: "No store" },
                      ...(stores?.results ?? []).map((store) => ({
                        value: store.id,
                        label: store.name,
                      })),
                    ]}
                    value={details.supplierId}
                    onValueChange={(supplierId) => change({ supplierId })}
                    open={storesOpen}
                    onOpenChange={setStoresOpen}
                    searchPlaceholder="Search stores"
                    more={{
                      label: "Add a store",
                      onSelect: () => {
                        setStoresOpen(false);
                        setAddingStore(true);
                      },
                    }}
                    error={errors.supplierId}
                  />
                )}
              </div>
            ) : null}
            <Field id={`${uid}-name`} label="Name (optional)" error={errors.name}>
              <Input
                maxLength={200}
                autoComplete="off"
                placeholder={`${item?.name ?? (details.itemName.trim() || typeName)} ${nextNumber}`}
                value={details.name}
                onChange={(event) => change({ name: event.target.value })}
              />
            </Field>
            <details
              open={
                Boolean(errors.barcode || errors.currency || details.barcode) || undefined
              }
            >
              <summary className="flex min-h-11 cursor-pointer items-center text-secondary font-medium text-blueprint focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blueprint">
                Barcode, currency and notes
              </summary>
              <div className="space-y-4 pt-2">
                <BarcodeField
                  id={`${uid}-barcode`}
                  value={details.barcode}
                  onChange={(barcode) => change({ barcode })}
                  error={errors.barcode}
                />
                {canViewStores && !draft ? (
                  <Field id={`${uid}-currency`} label="Currency" error={errors.currency}>
                    <Input
                      maxLength={3}
                      autoCapitalize="characters"
                      className="uppercase"
                      value={details.currency}
                      onChange={(event) => change({ currency: event.target.value })}
                    />
                  </Field>
                ) : null}
                <Field
                  id={`${uid}-notes`}
                  label="Notes (optional)"
                  error={errors.description}
                >
                  <Textarea
                    rows={2}
                    value={details.description}
                    onChange={(event) => change({ description: event.target.value })}
                  />
                </Field>
              </div>
            </details>
          </>
        ) : null}
        {/* In a sheet the actions stay in reach while the fields scroll. */}
        <div className="space-y-2 border-t border-line pt-3 [[role=dialog]_&]:sticky [[role=dialog]_&]:-bottom-5 [[role=dialog]_&]:-mx-5 [[role=dialog]_&]:bg-surface [[role=dialog]_&]:px-5 [[role=dialog]_&]:pb-3">
          {formError ? (
            <p role="alert" className="text-secondary font-medium text-danger">
              {formError}
            </p>
          ) : null}
          <p role="status" className="sr-only">
            {saving ?? ""}
          </p>
          <Button
            type="submit"
            disabled={!placeKnown || saving !== null}
            className="h-auto min-h-12 w-full py-2"
          >
            <span className="break-words">
              {saving ??
                (!placeKnown
                  ? "Save"
                  : different
                    ? `Save ${photos.length} photos to ${roomName}`
                    : `Save to ${placeName}`)}
            </span>
          </Button>
          {photos.length > 0 && !typeId && !different ? (
            <Button
              variant="ghost"
              className="w-full text-blueprint"
              disabled={saving !== null}
              onClick={() => void saveForLater()}
            >
              Choose the place later
            </Button>
          ) : null}
        </div>
      </form>
      {/* Outside the form, or saving the store would save this form too. */}
      <StoreSheet
        projectId={projectId}
        open={addingStore}
        onOpenChange={setAddingStore}
        onSaved={(store) => change({ supplierId: store.id })}
      />
    </>
  );
}

/**
 * The one way to add something: a photo, then a room and a type. Everything
 * else is optional, and names are given by the server when they are left out.
 */
export function AddForm(props: AddFormProps) {
  const { projectId, start } = props;
  const { data: project } = useProject(projectId);
  const rooms = useRooms(projectId);
  const categories = useCategories(projectId);
  const { data: dashboard } = useDashboard(projectId);
  // An item opened by its own link may not have told us its room yet.
  const startItem = useRequirement(projectId, start.itemId ?? "");
  const draft = useOption(projectId, start.photo?.draftId ?? "");
  const error = rooms.error ?? categories.error ?? startItem.error ?? draft.error;
  if (error)
    return <ErrorState message={apiErrorMessage(error, "Could not load the form.")} />;
  if (
    !project ||
    !rooms.data ||
    !categories.data ||
    (start.itemId && !startItem.data) ||
    (start.photo?.draftId && !draft.data)
  )
    return <LoadingState label="Loading form…" />;
  const itemRoom = startItem.data ? (startItem.data.room ?? NO_ROOM) : start.roomId;
  return (
    <AddFields
      {...props}
      start={{ ...start, roomId: itemRoom }}
      project={project}
      rooms={rooms.data.results}
      categories={categories.data.results}
      hasLooseItems={
        itemRoom === NO_ROOM ||
        (dashboard?.by_room ?? []).some((row) => row.room_id === null && row.total > 0)
      }
      startItemCategory={startItem.data?.category ?? ""}
      draft={draft.data}
    />
  );
}
