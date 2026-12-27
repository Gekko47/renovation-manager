"use client";

import { Plus } from "lucide-react";
import Link from "next/link";
import { useEffect, useRef } from "react";

import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";

import type { DashboardRoom, Room } from "../api";
import { roomSwatch } from "../labels";

function RoomLink({
  href,
  label,
  progress,
  count,
  current,
  swatch,
}: {
  href: string;
  label: string;
  /** The colour of the room, behind the chosen one. */
  swatch: string;
  progress?: DashboardRoom;
  count?: number;
  current: boolean;
}) {
  const ref = useRef<HTMLAnchorElement>(null);
  useEffect(() => {
    // Keep the chosen room visible in the sideways-scrolling strip.
    if (current) ref.current?.scrollIntoView?.({ block: "nearest", inline: "nearest" });
  }, [current]);

  return (
    <Link
      ref={ref}
      href={href}
      aria-current={current ? "page" : undefined}
      className={cn(
        "flex min-h-14 flex-col justify-center whitespace-nowrap rounded-t-field px-4 py-1.5 text-secondary focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-blueprint",
        current ? cn(swatch, "font-semibold text-ink") : "text-slate hover:bg-plaster",
      )}
    >
      <span className="max-w-48 truncate">{label}</span>
      <span className="numeric text-caption font-normal">
        {count !== undefined
          ? `${count} ${count === 1 ? "item" : "items"}`
          : progress && progress.total > 0
            ? `${progress.decided} of ${progress.total} chosen`
            : "Nothing yet"}
      </span>
    </Link>
  );
}

/** One tap between rooms. Real links, so refresh, back and sharing all work. */
export function RoomSwitcher({
  projectId,
  rooms,
  progress,
  currentRoomId,
  onAdd,
}: {
  projectId: string;
  rooms: Room[];
  progress: DashboardRoom[];
  /** null marks the "No room" list as current. */
  currentRoomId: string | null;
  onAdd?: () => void;
}) {
  const byRoom = new Map(progress.map((row) => [row.room_id, row]));
  const unassigned = byRoom.get(null)?.total ?? 0;
  const base = `/projects/${projectId}/rooms`;
  return (
    <nav
      aria-label="Choose a room"
      className="-mx-page -mt-6 border-b border-line bg-surface px-2 pt-2 md:-mx-page-md md:px-4"
    >
      <ul className="flex items-end gap-1 overflow-x-auto">
        {rooms.map((room) => (
          <li key={room.id} className="shrink-0">
            <RoomLink
              href={`${base}/${room.id}`}
              label={room.name}
              progress={byRoom.get(room.id)}
              swatch={roomSwatch(room.room_type)}
              current={room.id === currentRoomId}
            />
          </li>
        ))}
        {unassigned > 0 || currentRoomId === null ? (
          <li className="shrink-0">
            <RoomLink
              href={`${base}?unassigned=1`}
              label="No room"
              count={unassigned}
              swatch={roomSwatch("other")}
              current={currentRoomId === null}
            />
          </li>
        ) : null}
        {onAdd ? (
          <li className="shrink-0 self-center">
            <Button variant="ghost" iconOnly aria-label="Add room" onClick={onAdd}>
              <Plus aria-hidden="true" className="h-5 w-5" strokeWidth={1.75} />
            </Button>
          </li>
        ) : null}
      </ul>
    </nav>
  );
}
