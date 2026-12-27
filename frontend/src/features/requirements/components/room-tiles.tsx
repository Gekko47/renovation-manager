"use client";

import { Plus } from "lucide-react";
import Link from "next/link";

import { ErrorState, LoadingState } from "@/components/ui/states";
import { StatusChip } from "@/components/ui/status-chip";
import { useProject } from "@/features/projects";

import { apiErrorMessage, type Room, type RoomItem } from "../api";
import { useRoomItems } from "../hooks";
import { isOpenGroup, roomSwatch } from "../labels";
import { ItemLine } from "./item-line";
import { ItemPicture } from "./item-picture";

/** Steps that the two headings do not tell already. */
const TELLING = new Set([
  "on_hold",
  "ready_to_purchase",
  "ordered",
  "partially_delivered",
  "delivered",
  "installed",
]);

function ItemTile({
  projectId,
  item,
  swatch,
  currency,
}: {
  projectId: string;
  item: RoomItem;
  swatch: string;
  currency: string;
}) {
  return (
    <li className="relative min-w-0">
      <ItemPicture
        projectId={projectId}
        assetId={item.cover_asset_id}
        kind={item.category_kind}
        swatch={swatch}
        chosen={!isOpenGroup(item.group)}
        className="aspect-square w-full"
      />
      <Link
        href={`/projects/${projectId}/requirements/${item.id}`}
        className="mt-2 block break-words text-row-title font-semibold text-ink after:absolute after:inset-0 after:rounded-card focus-visible:outline-none focus-visible:after:ring-2 focus-visible:after:ring-blueprint focus-visible:after:ring-offset-2"
      >
        {item.name}
      </Link>
      {item.name === item.category_name ? null : (
        <p className="text-secondary text-slate">{item.category_name}</p>
      )}
      <p className="text-secondary text-slate">
        <ItemLine item={item} currency={currency} />
      </p>
      {TELLING.has(item.status) ? (
        <StatusChip status={item.status} className="mt-1" />
      ) : null}
    </li>
  );
}

const gridClass =
  "grid grid-cols-2 items-start gap-x-3 gap-y-5 sm:grid-cols-3 lg:grid-cols-4";

/** Everything planned in one room as pictures: first what still has to be chosen. */
export function RoomTiles({
  projectId,
  room,
  onAdd,
}: {
  projectId: string;
  room: Room;
  onAdd?: () => void;
}) {
  const { data: project } = useProject(projectId);
  const { data, isLoading, error } = useRoomItems(projectId, { room: room.id });
  if (error)
    return <ErrorState message={apiErrorMessage(error, "Could not load the items.")} />;
  if (isLoading || !data) return <LoadingState label="Loading items…" />;

  const open = data.results.filter((item) => isOpenGroup(item.group));
  const chosen = data.results.filter((item) => !isOpenGroup(item.group));
  const swatch = roomSwatch(room.room_type);
  const tiles = (items: RoomItem[]) =>
    items.map((item) => (
      <ItemTile
        key={item.id}
        projectId={projectId}
        item={item}
        swatch={swatch}
        currency={project?.currency ?? ""}
      />
    ));
  const heading = (id: string, text: string, count: number) => (
    <h2 id={id} className="text-section-title font-[620] text-ink">
      {text} <span className="numeric font-normal text-slate">{count}</span>
    </h2>
  );

  return (
    <div className="space-y-7">
      {open.length > 0 || onAdd ? (
        <section aria-labelledby="to-choose" className="space-y-3">
          {heading("to-choose", "To choose", open.length)}
          <ul className={gridClass}>
            {tiles(open)}
            {onAdd ? (
              <li className="min-w-0">
                <button
                  type="button"
                  onClick={onAdd}
                  className="group block w-full rounded-card text-left focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blueprint focus-visible:ring-offset-2"
                >
                  <span className="flex aspect-square w-full items-center justify-center rounded-card border-2 border-dashed border-edge text-blueprint group-hover:bg-surface">
                    <Plus aria-hidden="true" className="h-10 w-10" strokeWidth={1.5} />
                  </span>
                  <span className="mt-2 block break-words text-row-title font-semibold text-ink">
                    Add to {room.name}
                  </span>
                </button>
              </li>
            ) : null}
          </ul>
        </section>
      ) : null}
      {chosen.length > 0 ? (
        <section aria-labelledby="chosen" className="space-y-3">
          {heading("chosen", "Chosen", chosen.length)}
          <ul className={gridClass}>{tiles(chosen)}</ul>
        </section>
      ) : null}
      {data.results.length === 0 && !onAdd ? (
        <p className="text-body text-slate">Nothing has been shared for this room yet.</p>
      ) : null}
    </div>
  );
}
