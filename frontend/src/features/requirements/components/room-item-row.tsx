"use client";

import { ChevronRight, ImageOff } from "lucide-react";
import Link from "next/link";

import { Button } from "@/components/ui/button";
import { ListRow } from "@/components/ui/list-row";
import { Menu, MenuContent, MenuItem, MenuTrigger } from "@/components/ui/menu";
import { StatusChip } from "@/components/ui/status-chip";
import { contentUrl } from "@/features/media";
import { formatMoney } from "@/lib/money";
import { plainQuantity, unitLabel } from "@/lib/quantity";

import type { Room, RoomItem } from "../api";

export function RoomItemRow({
  projectId,
  item,
  currency,
  rooms,
  onAssign,
}: {
  projectId: string;
  item: RoomItem;
  currency: string;
  /** Rooms to offer when the item has none. */
  rooms?: Room[];
  onAssign?: (roomId: string) => void;
}) {
  const undecided =
    item.alternatives === 1 ? "1 alternative" : `${item.alternatives} alternatives`;
  return (
    <ListRow
      className="relative hover:bg-plaster"
      leading={
        item.cover_asset_id ? (
          // eslint-disable-next-line @next/next/no-img-element -- authorised private content via proxy
          <img
            src={contentUrl(projectId, item.cover_asset_id, "thumb")}
            alt=""
            className="h-14 w-14 rounded-field object-cover"
            loading="lazy"
          />
        ) : (
          <span className="flex h-14 w-14 items-center justify-center rounded-field bg-plaster text-slate">
            <ImageOff aria-hidden="true" className="h-5 w-5" strokeWidth={1.75} />
          </span>
        )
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
                  aria-label={`Assign room to ${item.name}`}
                >
                  Assign room
                </Button>
              </MenuTrigger>
              <MenuContent align="end" className="max-h-80 overflow-y-auto">
                {rooms.map((room) => (
                  <MenuItem key={room.id} onSelect={() => onAssign(room.id)}>
                    {room.name}
                  </MenuItem>
                ))}
              </MenuContent>
            </Menu>
          ) : null}
          <ChevronRight
            aria-hidden="true"
            className="h-5 w-5 text-slate"
            strokeWidth={1.75}
          />
        </>
      }
    >
      <div className="mt-1 flex flex-wrap items-center gap-x-3 gap-y-1 text-secondary text-slate">
        <StatusChip status={item.status} />
        <span className="numeric">
          {plainQuantity(item.quantity)} {unitLabel(item.unit)}
        </span>
        {item.chosen.length === 0 ? <span>{undecided}</span> : null}
      </div>
      {item.chosen.map((product) => (
        <p
          key={product.id}
          className="mt-1 flex flex-wrap gap-x-3 text-secondary text-ink"
        >
          <span className="break-words">
            {product.name}
            {product.supplier_name ? `, ${product.supplier_name}` : ""}
          </span>
          {product.converted_unit_price ? (
            <span className="numeric font-semibold">
              {formatMoney(product.converted_unit_price)} {currency}
              <span className="font-normal text-slate">
                {" "}
                / {unitLabel(item.unit)}
              </span>
            </span>
          ) : product.unpriced ? (
            <span className="text-slate">No price yet</span>
          ) : null}
        </p>
      ))}
    </ListRow>
  );
}
