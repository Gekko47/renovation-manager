"use client";

import { X } from "lucide-react";
import { useState } from "react";

import { Button } from "@/components/ui/button";
import { ChipGroup } from "@/components/ui/chip-group";
import { Combobox, type ComboboxOption } from "@/components/ui/combobox";
import { Field } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { contentUrl } from "@/features/media/api";
import { useOptions } from "@/features/products";
import { apiErrorMessage } from "@/features/projects/api";

import type { SortGroup, SortPlace } from "../api";
import { usePlacePhotos } from "../hooks";
import { toPlacement, type Choice } from "../placement";

const placeValue = (place: SortPlace) =>
  `${place.requirement}:${place.option ?? ""}`;

const QUESTIONS: Record<string, string> = {
  several_products:
    "This photo shows several products. Save the ones you want, one by one.",
  same_product: "Are these photos of the same product? Take out any that are not.",
  place: "Where does this belong?",
  name: "Check the name. The label was hard to read.",
};

/** Everything about one product before it is saved. */
export function PlaceForm({
  projectId,
  group,
  start,
  stores,
  items,
  onSaved,
}: {
  projectId: string;
  group: SortGroup;
  start: Choice;
  stores: ComboboxOption[];
  items: ComboboxOption[];
  onSaved: (name: string) => void;
}) {
  const [choice, setChoice] = useState(start);
  const [elsewhere, setElsewhere] = useState(group.places.length === 0);
  const [missingName, setMissingName] = useState(false);
  const save = usePlacePhotos(projectId);
  const { data: options } = useOptions(
    projectId,
    { requirement: choice.requirementId, limit: 200 },
    Boolean(choice.requirementId),
  );
  const change = (update: Partial<Choice>) => setChoice({ ...choice, ...update });
  const chosen = `${choice.requirementId}:${choice.optionId}`;
  const existing = options?.results ?? [];

  async function submit() {
    if (!choice.optionId && !choice.name.trim()) {
      setMissingName(true);
      return;
    }
    try {
      await save.mutateAsync([toPlacement(group, choice)]);
      onSaved(
        existing.find(({ id }) => id === choice.optionId)?.name ?? choice.name.trim(),
      );
    } catch {
      // Shown below; the entries stay as they are.
    }
  }

  return (
    <form
      noValidate
      className="space-y-4"
      onSubmit={(event) => {
        event.preventDefault();
        void submit();
      }}
    >
      {group.question ? (
        <p className="text-secondary font-medium text-ink">{QUESTIONS[group.question]}</p>
      ) : null}
      <ul className="flex gap-2 overflow-x-auto pb-1">
        {choice.photos.map((photo, index) => (
          <li key={photo.photo} className="relative shrink-0">
            <a
              href={contentUrl(projectId, photo.asset, "display")}
              target="_blank"
              rel="noreferrer"
              aria-label={`Open photo ${index + 1} in full`}
            >
              {/* eslint-disable-next-line @next/next/no-img-element -- served by the app itself */}
              <img
                src={contentUrl(projectId, photo.asset, "display")}
                alt={`Photo ${index + 1}`}
                className="h-48 max-w-64 rounded-field bg-plaster object-contain"
              />
            </a>
            {choice.photos.length > 1 ? (
              <Button
                variant="secondary"
                size="compact"
                className="absolute right-1 top-1"
                aria-label={`Take out photo ${index + 1}`}
                onClick={() =>
                  change({ photos: choice.photos.filter((other) => other !== photo) })
                }
              >
                <X aria-hidden="true" className="h-5 w-5" strokeWidth={1.75} />
              </Button>
            ) : null}
          </li>
        ))}
      </ul>
      {elsewhere ? (
        <Combobox
          id="place-item"
          label="Item"
          options={items}
          value={choice.requirementId}
          onValueChange={(requirementId) => change({ requirementId, optionId: "" })}
          searchPlaceholder="Search items"
          hint="Without an item, the product waits on the Add product page."
        />
      ) : (
        <div>
          <ChipGroup
            label="Where does it go?"
            options={group.places.map((place) => ({
              value: placeValue(place),
              label: place.option ? `${place.option_name}` : place.item_name,
              description: [
                place.option ? place.item_name : null,
                place.room_name || "No room",
                place.reason,
              ]
                .filter(Boolean)
                .join(" · "),
            }))}
            value={chosen}
            onChange={(value) => {
              const [requirementId, optionId] = value.split(":");
              change({ requirementId, optionId });
            }}
          />
          <Button variant="ghost" onClick={() => setElsewhere(true)}>
            Another item
          </Button>
        </div>
      )}
      {choice.requirementId && existing.length > 0 ? (
        <Combobox
          id="place-option"
          label="Alternative"
          options={[
            { value: "", label: "New alternative" },
            ...existing.map(({ id, name }) => ({ value: id, label: name })),
          ]}
          value={choice.optionId}
          onValueChange={(optionId) => change({ optionId })}
          searchPlaceholder="Search alternatives"
        />
      ) : null}
      {choice.optionId ? null : (
        <>
          <Field
            id="place-name"
            label="Product name"
            error={missingName && !choice.name.trim() ? "Enter a name." : undefined}
          >
            <Input
              maxLength={200}
              autoComplete="off"
              value={choice.name}
              onChange={(event) => change({ name: event.target.value })}
            />
          </Field>
          {group.names.length > 1 ? (
            <ChipGroup
              label="Names on the label"
              options={group.names.map((name) => ({ value: name, label: name }))}
              value={choice.name}
              onChange={(name) => change({ name })}
            />
          ) : null}
        </>
      )}
      <div className="grid grid-cols-[1fr_6rem] gap-3">
        <Field id="place-price" label="Price (optional)">
          <Input
            inputMode="decimal"
            autoComplete="off"
            value={choice.amount}
            onChange={(event) => change({ amount: event.target.value })}
          />
        </Field>
        <Field id="place-currency" label="Currency">
          <Input
            maxLength={3}
            className="uppercase"
            value={choice.currency}
            onChange={(event) => change({ currency: event.target.value })}
          />
        </Field>
      </div>
      {group.prices.length > 1 ? (
        <ChipGroup
          label="Prices on the label"
          options={group.prices.map((price) => ({ value: price, label: price }))}
          value={choice.amount}
          onChange={(amount) => change({ amount })}
        />
      ) : null}
      <Combobox
        id="place-store"
        label="Store"
        options={stores}
        value={choice.supplierId}
        onValueChange={(supplierId) => change({ supplierId })}
        searchPlaceholder="Search stores"
        hint={
          choice.amount && !choice.supplierId
            ? "Without a store, the price is not saved."
            : undefined
        }
      />
      {save.error ? (
        <p role="alert" className="text-secondary font-medium text-danger">
          {apiErrorMessage(save.error, "Could not save this product.")}
        </p>
      ) : null}
      <Button type="submit" disabled={save.isPending} className="w-full">
        {choice.optionId ? "Add to this alternative" : "Save product"}
      </Button>
    </form>
  );
}
