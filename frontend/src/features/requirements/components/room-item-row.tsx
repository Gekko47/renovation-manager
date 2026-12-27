"use client";

import Link from "next/link";

import { Button } from "@/components/ui/button";
import { ListRow } from "@/components/ui/list-row";
import { Menu, MenuContent, MenuItem, MenuTrigger } from "@/components/ui/menu";
import { StatusChip } from "@/components/ui/status-chip";
import { TypeChip } from "@/components/ui/type-icon";

import type { Room, RoomItem } from "../api";
import { isOpenGroup, roomSwatch } from "../labels";
import { ItemLine } from "./item-line";
import { ItemPicture } from "./item-picture";

export function RoomItemRow({
  projectId,
  item,
  currency,
  room,
  showRoom = false,
  rooms,
  onAssign,
}: {
  projectId: string;
  item: RoomItem;
  currency: string;
  /** The room of the item, for its colour. */
  room?: Room;
  /** Name the room, where the heading does not. */
  showRoom?: boolean;
  /** Rooms to offer when the item has none. */
  rooms?: Room[];
  onAssign?: (roomId: string) => void;
}) {
  const swatch = roomSwatch(room?.room_type);
  return (
    <ListRow
      className="relative hover:bg-plaster"
      leading={
        <ItemPicture
          projectId={projectId}
          assetId={item.cover_asset_id}
          kind={item.category_kind}
          swatch={swatch}
          badge={false}
          className="h-14 w-14 rounded-field"
        />
      }
      title={
        // The link covers the row; row actions sit above it.
        <Link
          href={`/projects/${projectId}/requirements/${item.id}`}
          className="break-words after:absolute after:inset-0 focus-visible:outline-none focus-visible:after:ring-2 focus-visible:after:ring-inset focus-visible:after:ring-blueprint"
        >
          {item.name}
        </Link>
      }
      trailing={
        <>
          {onAssign && rooms && rooms.length > 0 ? (
            <Menu>
              <MenuTrigger asChild>
                <Button
                  variant="secondary"
                  size="compact"
                  className="relative z-10"
                  aria-label={`Choose a room for ${item.name}`}
                >
                  Choose a room
                </Button>
              </MenuTrigger>
              <MenuContent align="end" className="max-h-80 overflow-y-auto">
                {rooms.map((entry) => (
                  <MenuItem key={entry.id} onSelect={() => onAssign(entry.id)}>
                    {entry.name}
                  </MenuItem>
                ))}
              </MenuContent>
            </Menu>
          ) : item.cover_asset_id ? (
            // Without a photo the picture is this icon already.
            <TypeChip kind={item.category_kind} className={swatch} />
          ) : null}
        </>
      }
    >
      <p className="text-secondary text-slate">
        {[
          showRoom ? (item.room_name ?? "No room") : null,
          item.name === item.category_name ? null : item.category_name,
        ]
          .filter(Boolean)
          .map((part) => `${part}, `)}
        <ItemLine item={item} currency={currency} />
      </p>
      {isOpenGroup(item.group) && item.status !== "on_hold" ? null : (
        <StatusChip status={item.status} className="mt-1" />
      )}
    </ListRow>
  );
}
