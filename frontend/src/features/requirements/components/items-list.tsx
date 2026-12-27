"use client";

import Link from "next/link";
import { useState } from "react";

import { Button } from "@/components/ui/button";
import { Field } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { ListRow, RowGroup } from "@/components/ui/list-row";
import { PageHeader } from "@/components/ui/page-header";
import { Select } from "@/components/ui/select";
import { EmptyState, ErrorState, LoadingState } from "@/components/ui/states";
import { StatusChip } from "@/components/ui/status-chip";
import { getMyMembership, hasCapability, useProject } from "@/features/projects";
import { REQUIREMENT_STATUS_TONES } from "@/lib/ui/tone";
import { plainQuantity, unitLabel } from "@/lib/quantity";


import { apiErrorMessage, type RequirementListParams } from "../api";
import { useCategories, useRequirements, useRooms } from "../hooks";
import { priorities, requirementStatuses } from "../schemas";
import { ItemSheet } from "./item-form";

const PAGE_SIZE = 20;
const NO_ROOM = "none";

/** Every item in the project, across rooms; the room screens show one at a time. */
export function ItemsList({ projectId }: { projectId: string }) {
  const { data: project } = useProject(projectId);
  const membership = getMyMembership(project);
  const canWrite = hasCapability(membership, "catalog.write");
  const isExternal =
    membership?.role === "builder" || membership?.role === "viewer";
  const { data: categories } = useCategories(projectId);
  const { data: rooms } = useRooms(projectId);
  const [filters, setFilters] = useState({
    search: "",
    status: "",
    priority: "",
    category: "",
    room: "",
    ordering: "-created_at",
  });
  const [offset, setOffset] = useState(0);
  const [addOpen, setAddOpen] = useState(false);
  const { data, isLoading, error } = useRequirements(projectId, {
    search: filters.search || undefined,
    status: (filters.status || undefined) as RequirementListParams["status"],
    priority: (filters.priority || undefined) as RequirementListParams["priority"],
    category: filters.category || undefined,
    room: filters.room && filters.room !== NO_ROOM ? filters.room : undefined,
    unassigned: filters.room === NO_ROOM || undefined,
    ordering: filters.ordering,
    limit: PAGE_SIZE,
    offset,
  });

  function setFilter(key: keyof typeof filters, value: string) {
    setFilters((current) => ({ ...current, [key]: value }));
    setOffset(0);
  }

  const items = data?.results ?? [];
  const count = data?.count ?? 0;
  const roomNames = new Map(
    (rooms?.results ?? []).map((room) => [room.id, room.name]),
  );
  const activeFilters = [
    filters.status,
    filters.priority,
    filters.category,
    filters.room,
  ].filter(Boolean).length;

  return (
    <div className="space-y-5">
      <PageHeader
        title={isExternal ? "Approved selections" : "Renovation items"}
        subtitle={
          isExternal
            ? "Shared with you: only approved selections are shown."
            : "Everything the project needs, across all rooms."
        }
        actions={
          canWrite ? (
            <Button onClick={() => setAddOpen(true)}>Add item</Button>
          ) : undefined
        }
      />
      <Field id="req-search" label="Search items">
        <Input
          type="search"
          value={filters.search}
          onChange={(event) => setFilter("search", event.target.value)}
        />
      </Field>
      <details>
        <summary className="flex min-h-11 cursor-pointer items-center text-secondary font-medium text-blueprint focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blueprint">
          Filter and sort{activeFilters > 0 ? ` (${activeFilters} active)` : ""}
        </summary>
        <div className="grid grid-cols-1 gap-4 pt-2 sm:grid-cols-2">
          <Field id="req-filter-room" label="Room">
            <Select
              value={filters.room}
              onChange={(event) => setFilter("room", event.target.value)}
            >
              <option value="">Any room</option>
              <option value={NO_ROOM}>No room</option>
              {(rooms?.results ?? []).map((room) => (
                <option key={room.id} value={room.id}>
                  {room.name}
                </option>
              ))}
            </Select>
          </Field>
          <Field id="req-filter-status" label="Status">
            <Select
              value={filters.status}
              onChange={(event) => setFilter("status", event.target.value)}
            >
              <option value="">Any status</option>
              {requirementStatuses.map((status) => (
                <option key={status} value={status}>
                  {REQUIREMENT_STATUS_TONES[status].label}
                </option>
              ))}
            </Select>
          </Field>
          <Field id="req-filter-category" label="Renovation type">
            <Select
              value={filters.category}
              onChange={(event) => setFilter("category", event.target.value)}
            >
              <option value="">Any type</option>
              {(categories?.results ?? []).map((category) => (
                <option key={category.id} value={category.id}>
                  {category.name}
                </option>
              ))}
            </Select>
          </Field>
          <Field id="req-filter-priority" label="Priority">
            <Select
              value={filters.priority}
              onChange={(event) => setFilter("priority", event.target.value)}
            >
              <option value="">Any priority</option>
              {priorities.map((priority) => (
                <option key={priority} value={priority}>
                  {priority}
                </option>
              ))}
            </Select>
          </Field>
          <Field id="req-sort" label="Sort by">
            <Select
              value={filters.ordering}
              onChange={(event) => setFilter("ordering", event.target.value)}
            >
              <option value="-created_at">Newest first</option>
              <option value="created_at">Oldest first</option>
              <option value="name">Name</option>
              <option value="needed_by">Needed by</option>
            </Select>
          </Field>
        </div>
      </details>

      {error ? (
        <ErrorState message={apiErrorMessage(error, "Could not load the items.")} />
      ) : isLoading ? (
        <LoadingState label="Loading items…" />
      ) : items.length === 0 ? (
        <EmptyState
          message={
            activeFilters > 0 || filters.search
              ? "No items match these filters."
              : isExternal
                ? "Nothing has been shared with you yet."
                : "No items yet. Add the first thing you need."
          }
        />
      ) : (
        <RowGroup aria-label="Items">
          {items.map((item) => (
            <ListRow
              key={item.id}
              className="relative hover:bg-plaster"
              title={
                <Link
                  href={`/projects/${projectId}/requirements/${item.id}`}
                  className="break-words after:absolute after:inset-0 focus-visible:outline-none focus-visible:after:ring-2 focus-visible:after:ring-inset focus-visible:after:ring-blueprint"
                >
                  {item.name}
                </Link>
              }
            >
              <div className="mt-1 flex flex-wrap items-center gap-x-3 gap-y-1 text-secondary text-slate">
                <StatusChip status={item.status} />
                <span className="numeric">
                  {plainQuantity(item.quantity ?? "1")} {unitLabel(item.unit)}
                </span>
                <span>{roomNames.get(item.room ?? "") ?? "No room"}</span>
              </div>
            </ListRow>
          ))}
        </RowGroup>
      )}
      {count > PAGE_SIZE ? (
        <div className="flex items-center gap-3 text-secondary text-slate">
          <Button
            variant="secondary"
            disabled={offset === 0}
            onClick={() => setOffset(Math.max(0, offset - PAGE_SIZE))}
          >
            Previous
          </Button>
          <span>
            {offset + 1} to {Math.min(offset + PAGE_SIZE, count)} of {count}
          </span>
          <Button
            variant="secondary"
            disabled={offset + PAGE_SIZE >= count}
            onClick={() => setOffset(offset + PAGE_SIZE)}
          >
            Next
          </Button>
        </div>
      ) : null}
      {canWrite ? (
        <ItemSheet projectId={projectId} open={addOpen} onOpenChange={setAddOpen} />
      ) : null}
    </div>
  );
}
