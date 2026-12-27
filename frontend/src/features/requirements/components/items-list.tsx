"use client";

import { useRouter, useSearchParams } from "next/navigation";
import { useState } from "react";

import { Field } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { RowGroup } from "@/components/ui/list-row";
import { PageHeader } from "@/components/ui/page-header";
import { Segmented } from "@/components/ui/segmented";
import { Select } from "@/components/ui/select";
import { EmptyState, ErrorState, LoadingState } from "@/components/ui/states";
import { TypeChip } from "@/components/ui/type-icon";
import {
  getMyMembership,
  hasCapability,
  isExternalRole,
  useProject,
} from "@/features/projects";

import { apiErrorMessage, type RoomItem } from "../api";
import { useRoomItems, useRooms } from "../hooks";
import { STATUS_GROUPS } from "../labels";
import { RoomItemRow } from "./room-item-row";

const GROUPS = [
  { value: "room", label: "By room" },
  { value: "type", label: "By type" },
  { value: "status", label: "By status" },
] as const;
type GroupBy = (typeof GROUPS)[number]["value"];

const NO_ROOM = "none";

interface ItemGroup {
  id: string;
  label: string;
  /** Set where the group is a type. */
  kind?: string;
  items: RoomItem[];
}

/** Every item in the project, under one heading per room, type or next step. */
export function ItemsList({ projectId }: { projectId: string }) {
  const router = useRouter();
  const query = useSearchParams();
  const { data: project } = useProject(projectId);
  const membership = getMyMembership(project);
  const canWrite = hasCapability(membership, "catalog.write");
  const isExternal = isExternalRole(membership?.role);
  const { data: rooms } = useRooms(projectId);
  const { data, isLoading, error } = useRoomItems(projectId, { cancelled: true });
  const [search, setSearch] = useState("");

  // In the address, so that Back from an item returns to the same list.
  const asked = query?.get("group");
  const groupBy: GroupBy = GROUPS.find(({ value }) => value === asked)?.value ?? "room";
  const roomFilter = query?.get("room") ?? "";
  const typeFilter = query?.get("type") ?? "";
  function show(update: Record<string, string>) {
    const next = new URLSearchParams(query?.toString());
    for (const [key, value] of Object.entries(update)) {
      if (value) next.set(key, value);
      else next.delete(key);
    }
    const text = next.toString();
    router.replace(`/projects/${projectId}/requirements${text ? `?${text}` : ""}`, {
      scroll: false,
    });
  }

  const roomById = new Map(rooms?.results.map((room) => [room.id, room]));
  const all = data?.results ?? [];
  const inRoom = (item: RoomItem) => !roomFilter || (item.room ?? NO_ROOM) === roomFilter;
  const term = search.trim().toLowerCase();
  const shown = all.filter(
    (item) =>
      inRoom(item) &&
      (!typeFilter || item.category === typeFilter) &&
      // Cancelled items only appear where the heading says so.
      (item.status !== "cancelled" || groupBy === "status") &&
      [
        item.name,
        item.category_name,
        item.room_name,
        ...item.chosen.map((option) => option.name),
      ].some((text) => text?.toLowerCase().includes(term)),
  );
  // Only types that this room has, so that no choice ends in an empty list.
  const types = new Map(
    all.filter(inRoom).map((item) => [item.category, item.category_name] as const),
  );

  function groups(): ItemGroup[] {
    if (groupBy === "status") {
      return [
        ...STATUS_GROUPS.map(({ value, label }) => ({
          id: value as string,
          label,
          items: shown.filter(
            (item) => item.group === value && item.status !== "cancelled",
          ),
        })),
        {
          id: "cancelled",
          label: "Cancelled",
          items: shown.filter((item) => item.status === "cancelled"),
        },
      ];
    }
    if (groupBy === "room") {
      const known = [...roomById.values()].map((room) => ({
        id: room.id,
        label: room.name,
        items: shown.filter((item) => item.room === room.id),
      }));
      const archived = new Map(
        shown
          .filter((item) => item.room && !roomById.has(item.room))
          .map((item) => [item.room as string, item.room_name ?? "Room"]),
      );
      return [
        ...known,
        ...[...archived].map(([id, label]) => ({
          id,
          label,
          items: shown.filter((item) => item.room === id),
        })),
        {
          id: NO_ROOM,
          label: "No room",
          items: shown.filter((item) => !item.room),
        },
      ];
    }
    return [...new Map(shown.map((item) => [item.category, item])).values()]
      .sort((a, b) => a.category_name.localeCompare(b.category_name))
      .map((first) => ({
        id: first.category,
        label: first.category_name,
        kind: first.category_kind,
        items: shown.filter((item) => item.category === first.category),
      }));
  }

  return (
    <div className="space-y-5">
      <PageHeader
        title={isExternal ? "Approved selections" : "All items"}
        subtitle={
          isExternal ? "Shared with you: only what has been chosen is shown." : undefined
        }
      />
      <Segmented
        label="Group by"
        options={GROUPS}
        value={groupBy}
        onChange={(group) => show({ group: group === "room" ? "" : group })}
      />
      <div className="grid grid-cols-2 gap-3 md:grid-cols-3">
        <Field id="items-room" label="Room">
          <Select
            value={roomFilter}
            onChange={(event) => show({ room: event.target.value, type: "" })}
          >
            <option value="">Any room</option>
            {(rooms?.results ?? []).map((room) => (
              <option key={room.id} value={room.id}>
                {room.name}
              </option>
            ))}
            {all.some((item) => !item.room) ? (
              <option value={NO_ROOM}>No room</option>
            ) : null}
          </Select>
        </Field>
        <Field id="items-type" label="Type">
          <Select
            value={typeFilter}
            onChange={(event) => show({ type: event.target.value })}
          >
            <option value="">Any type</option>
            {[...types]
              .sort(([, a], [, b]) => a.localeCompare(b))
              .map(([id, name]) => (
                <option key={id} value={id}>
                  {name}
                </option>
              ))}
          </Select>
        </Field>
        <Field id="items-search" label="Search" className="col-span-2 md:col-span-1">
          <Input
            type="search"
            value={search}
            onChange={(event) => setSearch(event.target.value)}
          />
        </Field>
      </div>

      {error ? (
        <ErrorState message={apiErrorMessage(error, "Could not load the items.")} />
      ) : isLoading ? (
        <LoadingState label="Loading items…" />
      ) : shown.length === 0 ? (
        <EmptyState
          message={
            all.length > 0
              ? "Nothing matches. Choose another room or type."
              : isExternal
                ? "Nothing has been shared with you yet."
                : canWrite
                  ? "No items yet. Press Add to start with a room and a type."
                  : "No items yet."
          }
        />
      ) : (
        groups()
          .filter((group) => group.items.length > 0)
          .map((group) => (
            <section
              key={group.id}
              aria-labelledby={`items-${group.id}`}
              className="space-y-2"
            >
              <h2
                id={`items-${group.id}`}
                className="flex items-center gap-2 text-section-title font-[620] text-ink"
              >
                {group.kind ? <TypeChip kind={group.kind} /> : null}
                {group.label}{" "}
                <span className="numeric font-normal text-slate">
                  {group.items.length}
                </span>
              </h2>
              <RowGroup>
                {group.items.map((item) => (
                  <RoomItemRow
                    key={item.id}
                    projectId={projectId}
                    item={item}
                    currency={project?.currency ?? ""}
                    room={roomById.get(item.room ?? "")}
                    showRoom={groupBy !== "room"}
                  />
                ))}
              </RowGroup>
            </section>
          ))
      )}
    </div>
  );
}
