"use client";

import { useState } from "react";

import { Button } from "@/components/ui/button";
import { ChipGroup, type ChipOption } from "@/components/ui/chip-group";
import { Field } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { EmptyState, LoadingState } from "@/components/ui/states";
import { ItemSheet, useRequirements, useRooms } from "@/features/requirements";

const SEARCH_FROM = 9;

/** Tick renovation items, grouped by room like everywhere else in the app. */
export function ItemPicker({
  projectId,
  selected,
  suggested = [],
  onChange,
}: {
  projectId: string;
  selected: string[];
  /** Items of the last visit to this store, shown first. */
  suggested?: string[];
  onChange: (ids: string[]) => void;
}) {
  const { data: items } = useRequirements(projectId, { ordering: "name", limit: 200 });
  const { data: rooms } = useRooms(projectId);
  const [search, setSearch] = useState("");
  const [adding, setAdding] = useState(false);
  if (!items || !rooms) return <LoadingState label="Loading items…" />;

  const term = search.trim().toLowerCase();
  const open = items.results.filter(
    (item) =>
      // Finished items stay visible when they are already ticked.
      (selected.includes(item.id) ||
        !["installed", "cancelled"].includes(item.status)) &&
      item.name.toLowerCase().includes(term),
  );
  const chip = (item: (typeof open)[number]): ChipOption => ({
    value: item.id,
    label: item.name,
  });
  const isSuggested = (id: string) => suggested.includes(id);
  const roomIds = new Set(rooms.results.map((room) => room.id));
  const groups = [
    {
      label: "From your last visit here",
      items: open.filter((item) => isSuggested(item.id)),
    },
    ...rooms.results.map((room) => ({
      label: room.name,
      items: open.filter((item) => item.room === room.id && !isSuggested(item.id)),
    })),
    {
      label: "No room",
      items: open.filter(
        (item) => !(item.room && roomIds.has(item.room)) && !isSuggested(item.id),
      ),
    },
  ].filter((group) => group.items.length > 0);

  return (
    <div className="space-y-4">
      {items.results.length >= SEARCH_FROM ? (
        <Field id="visit-item-search" label="Search items">
          <Input
            type="search"
            value={search}
            onChange={(event) => setSearch(event.target.value)}
          />
        </Field>
      ) : null}
      {groups.length === 0 ? (
        <EmptyState
          message={term ? "No items match." : "Nothing on the list yet. Add what you are looking for."}
        />
      ) : (
        groups.map((group) => {
          const ids = group.items.map((item) => item.id);
          return (
            <ChipGroup
              key={group.label}
              multiple
              label={group.label}
              options={group.items.map(chip)}
              values={selected.filter((id) => ids.includes(id))}
              onChange={(values) =>
                onChange([...selected.filter((id) => !ids.includes(id)), ...values])
              }
            />
          );
        })
      )}
      <Button variant="ghost" onClick={() => setAdding(true)}>
        Add item
      </Button>
      <ItemSheet
        projectId={projectId}
        open={adding}
        onOpenChange={setAdding}
        onSaved={(item) => onChange([...selected, item.id])}
      />
    </div>
  );
}
