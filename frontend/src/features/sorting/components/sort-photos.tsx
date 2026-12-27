"use client";

import { useState } from "react";

import { Button } from "@/components/ui/button";
import { Combobox, type ComboboxOption } from "@/components/ui/combobox";
import { ListRow, RowGroup } from "@/components/ui/list-row";
import { Sheet } from "@/components/ui/sheet";
import { ErrorState } from "@/components/ui/states";
import { useToast } from "@/components/ui/toast";
import { contentUrl } from "@/features/media/api";
import { ConfirmDialog, useProject } from "@/features/projects";
import { apiErrorMessage } from "@/features/projects/api";
import { useCategories, useRooms } from "@/features/requirements";
import { useSuppliers } from "@/features/suppliers";

import type { SortGroup } from "../api";
import { useDismissPhotos, usePhotosToSort, usePlacePhotos } from "../hooks";
import { firstChoice, toPlacement } from "../placement";
import { PlaceForm } from "./place-form";

function destination(group: SortGroup): string {
  if (group.question === "several_products") {
    return `One of ${group.photos[0].products_on_photo} things in this photo`;
  }
  const place = group.places[0];
  if (!place) return "Choose a type";
  const item = [place.item_name, place.room_name].filter(Boolean).join(", ");
  if (group.question === "place") return `Perhaps ${item}`;
  return place.option ? `Add to ${place.option_name} in ${item}` : `New for ${item}`;
}

function GroupRow({
  projectId,
  group,
  currency,
  onOpen,
}: {
  projectId: string;
  group: SortGroup;
  currency: string;
  onOpen: () => void;
}) {
  const name = group.values.name || "No name read";
  const { amount } = group.values;
  return (
    <ListRow
      leading={
        // eslint-disable-next-line @next/next/no-img-element -- served by the app itself
        <img
          src={contentUrl(projectId, group.photos[0].asset, "thumb")}
          alt=""
          className="h-14 w-14 rounded-field bg-plaster object-cover"
        />
      }
      title={<span className="break-words">{name}</span>}
      subtitle={
        <>
          {amount ? `${group.values.currency ?? currency} ${amount}, ` : ""}
          {destination(group)}
          {group.photos.length > 1 ? `, ${group.photos.length} photos` : ""}
        </>
      }
      trailing={
        <Button
          variant="secondary"
          size="compact"
          aria-label={`${group.question ? "Choose" : "Change"} ${name}`}
          onClick={onOpen}
        >
          {group.question ? "Choose" : "Change"}
        </Button>
      }
    />
  );
}

/** What the app read from new photos: confirm all at once, or choose one by one. */
export function SortPhotos({
  projectId,
  roomId = "",
}: {
  projectId: string;
  /** Only photos taken for this room. */
  roomId?: string;
}) {
  const { showToast } = useToast();
  const { data: project } = useProject(projectId);
  const { data, error } = usePhotosToSort(projectId);
  const { data: rooms } = useRooms(projectId);
  const { data: categories } = useCategories(projectId);
  const { data: suppliers } = useSuppliers(projectId, { ordering: "name", limit: 200 });
  const [supplierId, setSupplierId] = useState("");
  const [openId, setOpenId] = useState<string | null>(null);
  const [removing, setRemoving] = useState<SortGroup | null>(null);
  const saveAll = usePlacePhotos(projectId);
  const dismiss = useDismissPhotos(projectId);

  const currency = project?.currency ?? "";
  const stores: ComboboxOption[] = [
    { value: "", label: "No store" },
    ...(suppliers?.results ?? []).map(({ id, name }) => ({ value: id, label: name })),
  ];
  const groups = (data?.groups ?? []).filter(({ room }) => !roomId || room === roomId);
  const ready = groups.filter(({ question }) => question === "");
  const unsure = groups.filter(({ question }) => question !== "");
  const open = groups.find(({ id }) => id === openId);
  const choiceFor = (group: SortGroup) =>
    firstChoice(group, currency, supplierId, categories?.results);
  const losesPrice = ready
    .map(choiceFor)
    .some(({ amount, supplierId: store }) => amount && !store);

  async function confirmAll() {
    try {
      await saveAll.mutateAsync(
        ready.map((group) => toPlacement(group, choiceFor(group))),
      );
      showToast({
        message:
          ready.length === 1
            ? "Saved 1 alternative."
            : `Saved ${ready.length} alternatives.`,
      });
    } catch {
      // Shown beside the button; nothing was saved.
    }
  }

  const rows = (list: SortGroup[]) => (
    <RowGroup>
      {list.map((group) => (
        <GroupRow
          key={group.id}
          projectId={projectId}
          group={group}
          currency={currency}
          onOpen={() => setOpenId(group.id)}
        />
      ))}
    </RowGroup>
  );

  return (
    <div className="space-y-6 empty:hidden">
      {error ? (
        <ErrorState message={apiErrorMessage(error, "Could not load the photos.")} />
      ) : null}
      <p role="status" className="text-secondary text-slate">
        {data?.waiting
          ? `Reading ${data.waiting === 1 ? "1 photo" : `${data.waiting} photos`}. You can leave this page.`
          : ""}
      </p>
      {ready.length > 0 ? (
        <section aria-labelledby="sort-ready" className="space-y-3">
          <h2 id="sort-ready" className="text-section-title font-[620] text-ink">
            Ready to save
          </h2>
          <p className="text-secondary text-slate">
            Read by the computer and sometimes wrong. Check the names and prices.
          </p>
          {rows(ready)}
          {losesPrice || supplierId ? (
            <Combobox
              id="sort-store"
              label="Store"
              options={stores}
              value={supplierId}
              onValueChange={setSupplierId}
              searchPlaceholder="Search stores"
              hint={losesPrice ? "Without a store, the prices are not saved." : undefined}
            />
          ) : null}
          {saveAll.error ? (
            <p role="alert" className="text-secondary font-medium text-danger">
              Nothing was saved. {apiErrorMessage(saveAll.error, "Try again.")}
            </p>
          ) : null}
          <Button disabled={saveAll.isPending} onClick={() => void confirmAll()}>
            {ready.length === 1 ? "Save 1 alternative" : `Save all ${ready.length}`}
          </Button>
        </section>
      ) : null}
      {unsure.length > 0 ? (
        <section aria-labelledby="sort-unsure" className="space-y-3">
          <h2 id="sort-unsure" className="text-section-title font-[620] text-ink">
            Needs your choice
          </h2>
          {rows(unsure)}
        </section>
      ) : null}
      <Sheet
        open={open !== undefined}
        onOpenChange={(isOpen) => {
          if (!isOpen) setOpenId(null);
        }}
        title={open?.values.name || "No name read"}
      >
        {open ? (
          <>
            <PlaceForm
              key={open.id}
              projectId={projectId}
              group={open}
              start={choiceFor(open)}
              stores={stores}
              rooms={rooms?.results ?? []}
              categories={categories?.results ?? []}
              onSaved={(name) => {
                setOpenId(null);
                showToast({ message: `Saved ${name}.` });
              }}
            />
            <Button
              variant="ghost"
              className="mt-2 w-full"
              onClick={() => {
                setOpenId(null);
                setRemoving(open);
              }}
            >
              {open.photos.length > 1 ? "Remove these photos" : "Remove this photo"} from
              the list
            </Button>
          </>
        ) : null}
      </Sheet>
      <ConfirmDialog
        open={removing !== null}
        title="Remove from the list?"
        description={
          removing?.question === "several_products"
            ? "The other things in this photo leave the list too. The photo stays here, without a place."
            : "Nothing is saved from it. The photo stays here, without a place."
        }
        confirmLabel="Remove"
        onCancel={() => setRemoving(null)}
        onConfirm={() => {
          if (removing) dismiss.mutate(removing.photos.map(({ photo }) => photo));
          setRemoving(null);
        }}
      />
      {dismiss.error ? (
        <p role="alert" className="text-secondary font-medium text-danger">
          {apiErrorMessage(dismiss.error, "Could not remove the photo.")}
        </p>
      ) : null}
    </div>
  );
}
